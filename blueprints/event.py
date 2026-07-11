from io import BytesIO
from zoneinfo import ZoneInfo

from flask import Blueprint, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from extensions import db, limiter
from models import Event, Gift, RelationshipCategory, utc_now
from services.audit import (
    build_gift_update_changes,
    gift_update_values,
    record_event_archived,
    record_event_reset,
    record_gift_created,
    record_gift_deleted,
    record_gift_updated,
    record_relationship_category_deleted,
)
from services.security import (
    clear_event_auth,
    get_inputter_name,
    is_safe_next_url,
    require_event_input,
    set_event_auth,
    verify_secret,
)
from services.relations import (
    MAX_RELATION_NAME_LENGTH,
    RELATION_NAME_LENGTH_MESSAGE,
    deactivate_relationship_category,
    find_relationship_category,
    ensure_default_relationship_categories,
    get_active_relationship_categories,
    get_relation_filter_options,
    get_relation_options,
    normalize_relation,
    relation_name_too_long,
    relation_order,
    save_relationship_category,
)
from services.stats import build_event_stats

event_bp = Blueprint("event", __name__, url_prefix="/e/<event_code>")

INVALID_INPUT_PIN_MESSAGE = "입력 PIN이 올바르지 않습니다."


def duplicate_envelope_message(side: str, envelope_no: int, next_no: int | None = None) -> str:
    side_label = "신랑측" if side == "b" else "신부측"
    if next_no:
        return f"{side_label} {envelope_no}번은 이미 입력되어 있습니다. 다음 번호는 {next_no}번입니다."
    return f"{side_label} {envelope_no}번은 이미 입력되어 있습니다."


def gift_number_validation_message(envelope_no: int, amount: int, meal_ticket_count: int) -> str | None:
    if envelope_no <= 0:
        return "봉투번호는 1 이상의 숫자로 입력해 주세요."
    if amount <= 0:
        return "금액은 1만원 이상 입력해 주세요."
    if meal_ticket_count < 0:
        return "식권 수는 0 이상으로 입력해 주세요."
    return None


def get_event_or_404(event_code: str) -> Event:
    return Event.query.filter_by(event_code=event_code).first_or_404()


def is_archived(event: Event) -> bool:
    return event.status == "archived"


def block_archived_write(event: Event, *, json_response: bool = False):
    if not is_archived(event):
        return None
    message = "입력 마감된 이벤트입니다. 내역, 통계, 엑셀 다운로드만 가능합니다."
    if json_response:
        return jsonify({"success": False, "message": message}), 403
    flash(message, "error")
    return redirect(url_for("event.records", event_code=event.event_code))


def active_gifts_query(event: Event):
    return Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None))


def next_envelope_no(event: Event, side: str) -> int:
    # General server recommendation uses the smallest active unused number.
    # Deleted gifts are treated as gaps that can be reused.
    used_rows = (
        active_gifts_query(event)
        .with_entities(Gift.envelope_no)
        .filter(Gift.side == side)
        .all()
    )
    used_numbers = {row.envelope_no for row in used_rows}
    next_no = 1
    while next_no in used_numbers:
        next_no += 1
    return next_no


def next_envelope_by_side(event: Event) -> dict[str, int]:
    return {"a": next_envelope_no(event, "a"), "b": next_envelope_no(event, "b")}


def next_available_envelope_no_from(event: Event, side: str, start_no: int) -> int:
    """Return the first active unused envelope number at or above start_no.

    Duplicate recovery intentionally differs from the general recommendation:
    after a user tried a specific number, suggest the next available number
    from that attempted number upward instead of jumping back to an old gap.
    """
    used_rows = (
        active_gifts_query(event)
        .with_entities(Gift.envelope_no)
        .filter(Gift.side == side)
        .all()
    )
    used_numbers = {row.envelope_no for row in used_rows}
    candidate = max(1, start_no)
    while candidate in used_numbers:
        candidate += 1
    return candidate


def side_options(event: Event) -> list[dict[str, str]]:
    return [
        {
            "value": side,
            "label": event.side_label(side),
            "icon": "bi-heart-fill" if side == "a" else "bi-heart",
        }
        for side in event.ordered_sides()
    ]


@event_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute;50 per hour", methods=["POST"])
def login(event_code: str):
    event = get_event_or_404(event_code)
    if event.status not in {"active", "archived"}:
        flash("현재 사용할 수 없는 이벤트입니다.", "error")
    if request.method == "POST" and event.status in {"active", "archived"}:
        input_pin = request.form.get("input_pin", "").strip()
        inputter_name = request.form.get("inputter_name", "").strip()
        if not inputter_name:
            flash("사용자 이름을 입력해 주세요.", "error")
        elif verify_secret(event.input_pin_hash, input_pin):
            set_event_auth(event.event_code, inputter_name)
            next_url = request.args.get("next")
            return redirect(next_url if is_safe_next_url(next_url) else url_for("event.input_page", event_code=event.event_code))
        else:
            flash(INVALID_INPUT_PIN_MESSAGE, "error")
    return render_template("event/login.html", event=event)


@event_bp.route("/logout", methods=["POST"])
def logout(event_code: str):
    clear_event_auth(event_code)
    return redirect(url_for("event.login", event_code=event_code))


@event_bp.route("/")
@require_event_input
def event_home(event_code: str):
    return redirect(url_for("event.input_page", event_code=event_code))


@event_bp.route("/input", methods=["GET", "POST"])
@require_event_input
def input_page(event_code: str):
    event = get_event_or_404(event_code)
    inputter_name = get_inputter_name(event_code)

    if request.method == "POST":
        archived_response = block_archived_write(event)
        if archived_response:
            return archived_response
        side = request.form.get("side", "a")
        if side not in {"a", "b"}:
            side = "a"
        envelope_raw = request.form.get("envelope_no", "").strip()
        name = request.form.get("name", "").strip()
        amount_manwon_raw = (request.form.get("amount_man") or request.form.get("amount_manwon") or "").strip()
        meal_raw = request.form.get("meal_ticket_count", "1").strip()
        relation_preset = (request.form.get("relation_preset") or request.form.get("relation") or "").strip()
        relation_custom = request.form.get("relation_custom", "").strip()
        relation = normalize_relation(relation_custom or relation_preset)
        memo = request.form.get("memo", "").strip() or None
        if relation_name_too_long(relation):
            flash(RELATION_NAME_LENGTH_MESSAGE, "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_raw or "1"))

        try:
            envelope_no = int(envelope_raw)
            amount = int(amount_manwon_raw) * 10000
            meal_ticket_count = int(meal_raw)
        except ValueError:
            flash("봉투번호, 금액, 식권 수를 숫자로 입력해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code))

        number_error = gift_number_validation_message(envelope_no, amount, meal_ticket_count)
        if number_error:
            flash(number_error, "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_raw or "1"))

        if not name:
            flash("이름을 입력해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_no))

        duplicate = active_gifts_query(event).filter_by(side=side, envelope_no=envelope_no).first()
        if duplicate:
            next_available = next_available_envelope_no_from(event, side, envelope_no)
            flash(duplicate_envelope_message(side, envelope_no, next_available), "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=next_available))

        gift = Gift(
            event_id=event.id,
            side=side,
            envelope_no=envelope_no,
            name=name,
            amount=amount,
            meal_ticket_count=meal_ticket_count,
            relation=relation,
            memo=memo,
            created_by_name=inputter_name,
            updated_by_name=inputter_name,
        )
        db.session.add(gift)
        try:
            category = save_relationship_category(event, relation)
            if category is not None:
                gift.relation = category.name
            db.session.flush()
            record_gift_created(
                event=event,
                gift=gift,
                actor_name=inputter_name,
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            next_available = next_available_envelope_no_from(event, side, envelope_no)
            flash(duplicate_envelope_message(side, envelope_no, next_available), "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=next_available))

        flash("저장되었습니다.", "success")
        return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, saved_no=envelope_no))

    ordered_sides = event.ordered_sides()
    next_side = request.args.get("next_side", ordered_sides[0])
    if next_side not in {"a", "b"}:
        next_side = ordered_sides[0]
    # Server fallback for new devices: smallest active unused number per side.
    # The browser still prefers its device-local last successful number when available.
    next_by_side = next_envelope_by_side(event)
    next_no = request.args.get("next_no") or str(next_by_side.get(next_side, 1))
    recent_gifts = active_gifts_query(event).order_by(Gift.created_at.desc(), Gift.id.desc()).limit(10).all()
    used_envelope_numbers_by_side = {
        side: [
            row.envelope_no
            for row in active_gifts_query(event)
            .filter(Gift.side == side)
            .with_entities(Gift.envelope_no)
            .all()
        ]
        for side in ("a", "b")
    }
    return render_template(
        "event/input.html",
        event=event,
        inputter_name=inputter_name,
        next_side=next_side,
        next_no=next_no,
        next_envelope_by_side=next_by_side,
        relation_categories=get_active_relationship_categories(event),
        max_relation_name_length=MAX_RELATION_NAME_LENGTH,
        relation_name_length_message=RELATION_NAME_LENGTH_MESSAGE,
        side_options=side_options(event),
        recent_gifts=recent_gifts,
        used_envelope_numbers_by_side=used_envelope_numbers_by_side,
    )


@event_bp.route("/records")
@require_event_input
def records(event_code: str):
    event = get_event_or_404(event_code)
    inputter_name = get_inputter_name(event_code)
    gifts = active_gifts_query(event).order_by(Gift.side.asc(), Gift.envelope_no.asc(), Gift.id.asc()).all()

    return render_template(
        "event/records.html",
        event=event,
        inputter_name=inputter_name,
        gifts=gifts,
        relation_filter_options=get_relation_filter_options(event),
        relation_categories=get_active_relationship_categories(event),
        side_options=side_options(event),
        side_order=event.ordered_sides(),
    )


@event_bp.route("/gifts/<int:gift_id>/edit", methods=["GET", "POST"])
@require_event_input
def edit_gift(event_code: str, gift_id: int):
    event = get_event_or_404(event_code)
    gift = Gift.query.filter_by(id=gift_id, event_id=event.id).filter(Gift.deleted_at.is_(None)).first_or_404()
    inputter_name = get_inputter_name(event_code)

    if request.method == "GET" and is_archived(event):
        flash("입력 마감된 이벤트입니다. 내역 확인만 가능합니다.", "error")
        return redirect(url_for("event.records", event_code=event.event_code))

    if request.method == "POST":
        is_ajax_edit = request.headers.get("X-Requested-With") == "XMLHttpRequest"

        def edit_error(message: str, status: int = 400):
            if is_ajax_edit:
                return jsonify({"ok": False, "message": message}), status
            flash(message, "error")
            return redirect(request.url)

        def edit_success(redirect_url: str):
            flash("내역이 수정되었습니다.", "success")
            if is_ajax_edit:
                return jsonify({"ok": True, "redirect_url": redirect_url})
            return redirect(redirect_url)

        archived_response = block_archived_write(event, json_response=is_ajax_edit)
        if archived_response:
            return archived_response
        side = request.form.get("side", gift.side)
        if side not in {"a", "b"}:
            side = gift.side
        try:
            envelope_no = int(request.form.get("envelope_no", gift.envelope_no))
            amount_raw = request.form.get("amount") or request.form.get("amount_manwon") or str(gift.amount // 10000)
            amount = int(amount_raw) * 10000
            meal_ticket_count = int(request.form.get("meal_ticket_count", gift.meal_ticket_count))
        except ValueError:
            return edit_error("봉투번호, 금액, 식권 수를 숫자로 입력해 주세요.")
        number_error = gift_number_validation_message(envelope_no, amount, meal_ticket_count)
        if number_error:
            return edit_error(number_error)
        name = request.form.get("name", "").strip()
        if not name:
            return edit_error("이름을 입력해 주세요.")

        duplicate = (
            active_gifts_query(event)
            .filter(Gift.id != gift.id, Gift.side == side, Gift.envelope_no == envelope_no)
            .first()
        )
        if duplicate:
            return edit_error(duplicate_envelope_message(side, envelope_no))

        before_values = gift_update_values(gift)
        gift.side = side
        gift.envelope_no = envelope_no
        gift.name = name
        gift.amount = amount
        gift.meal_ticket_count = meal_ticket_count
        relation_preset = (request.form.get("relation_preset") or request.form.get("relation") or "").strip()
        relation_custom = request.form.get("relation_custom", "").strip()
        relation = normalize_relation(relation_custom or relation_preset)
        if relation_name_too_long(relation):
            return edit_error(RELATION_NAME_LENGTH_MESSAGE)
        gift.relation = relation
        gift.memo = request.form.get("memo", "").strip() or None
        gift.updated_by_name = inputter_name
        gift.updated_at = utc_now()
        category = save_relationship_category(event, gift.relation)
        if category is not None:
            gift.relation = category.name
        changes = build_gift_update_changes(before_values, gift_update_values(gift), event)
        if changes:
            record_gift_updated(
                event=event,
                gift=gift,
                actor_name=inputter_name,
                changes=changes,
            )
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return edit_error(duplicate_envelope_message(side, envelope_no))

        return_url = request.form.get("return_url")
        redirect_url = return_url if is_safe_next_url(return_url) else url_for("event.records", event_code=event.event_code)
        return edit_success(redirect_url)

    return_url = request.args.get("return_url") or url_for("event.records", event_code=event.event_code)
    return render_template(
        "event/edit_gift.html",
        event=event,
        gift=gift,
        inputter_name=inputter_name,
        relation_options=get_relation_options(event),
        side_options=side_options(event),
        relation_categories=get_active_relationship_categories(event),
        return_url=return_url if is_safe_next_url(return_url) else url_for("event.records", event_code=event.event_code),
    )


@event_bp.route("/reset-all", methods=["POST"])
@require_event_input
def reset_event_data(event_code: str):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event)
    if archived_response:
        return archived_response
    input_pin = request.form.get("input_pin", "").strip()
    inputter_name = get_inputter_name(event_code)
    if not verify_secret(event.input_pin_hash, input_pin):
        flash(f"{INVALID_INPUT_PIN_MESSAGE} 초기화하지 않았습니다.", "error")
        return redirect(url_for("event.input_page", event_code=event.event_code))

    now = utc_now()
    active_gifts = active_gifts_query(event).all()
    deleted_gifts_count = len(active_gifts)
    relationship_category_count = RelationshipCategory.query.filter_by(event_id=event.id, is_active=True).count()
    for gift in active_gifts:
        gift.deleted_at = now
        gift.deleted_by_name = inputter_name
        gift.updated_at = now

    RelationshipCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    ensure_default_relationship_categories(event)
    record_event_reset(
        event_id=event.id,
        actor_name=inputter_name,
        deleted_gifts_count=deleted_gifts_count,
        cleared_relationship_categories=True,
        relationship_category_count=relationship_category_count,
        detail=f"soft_deleted_gifts={deleted_gifts_count}; cleared_relationship_categories=true",
    )
    db.session.commit()
    flash("전체 내역이 초기화되었습니다.", "success")
    return redirect(url_for("event.input_page", event_code=event.event_code, reset=1))


@event_bp.route("/archive", methods=["POST"])
@require_event_input
def archive_event(event_code: str):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event)
    if archived_response:
        return archived_response

    input_pin = request.form.get("input_pin", "").strip()
    inputter_name = get_inputter_name(event_code)
    if not verify_secret(event.input_pin_hash, input_pin):
        flash(f"{INVALID_INPUT_PIN_MESSAGE} 마감하지 않았습니다.", "error")
        return redirect(url_for("event.input_page", event_code=event.event_code))

    now = utc_now()
    event.status = "archived"
    event.archived_at = now
    event.updated_at = now
    record_event_archived(
        event_id=event.id,
        actor_name=inputter_name,
        actor_type="inputter",
        detail="archived_by_inputter",
        source="inputter",
    )
    db.session.commit()
    flash("입력이 마감되었습니다. 내역, 통계, 엑셀 다운로드만 가능합니다.", "success")
    return redirect(url_for("event.records", event_code=event.event_code))


@event_bp.route("/gifts/<int:gift_id>/delete", methods=["POST"])
@require_event_input
def delete_gift(event_code: str, gift_id: int):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event)
    if archived_response:
        return archived_response
    gift = Gift.query.filter_by(id=gift_id, event_id=event.id).filter(Gift.deleted_at.is_(None)).first_or_404()
    inputter_name = get_inputter_name(event_code)
    record_gift_deleted(
        event=event,
        gift=gift,
        actor_name=inputter_name,
    )
    gift.deleted_at = utc_now()
    gift.deleted_by_name = inputter_name
    db.session.commit()
    flash("내역이 삭제되었습니다.", "success")
    return_url = request.form.get("return_url")
    return redirect(return_url if is_safe_next_url(return_url) else url_for("event.records", event_code=event.event_code))


def get_relationship_category_or_404(category_id: int, event_id: int):
    return RelationshipCategory.query.filter(
        RelationshipCategory.id == category_id,
        RelationshipCategory.event_id == event_id,
        RelationshipCategory.is_active.is_(True),
    ).first()


@event_bp.route("/relationship-categories", methods=["POST"])
@require_event_input
def add_relationship_category(event_code: str):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event, json_response=True)
    if archived_response:
        return archived_response

    payload = request.get_json(silent=True) or request.form
    relation_name = normalize_relation(payload.get("name") if payload else None)
    if relation_name is None:
        return jsonify({"success": False, "message": ""}), 400
    if relation_name_too_long(relation_name):
        return jsonify({"success": False, "message": RELATION_NAME_LENGTH_MESSAGE}), 400

    existing = find_relationship_category(event, relation_name)
    was_active = bool(existing and existing.is_active)
    try:
        category = save_relationship_category(event, relation_name)
        db.session.flush()
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"success": False, "message": "관계를 추가하지 못했습니다. 다시 확인해 주세요."}), 409

    if category is None:
        return jsonify({"success": False, "message": ""}), 400

    return jsonify(
        {
            "success": True,
            "id": category.id,
            "name": category.name,
            "created": existing is None,
            "reactivated": existing is not None and not was_active,
            "existing": was_active,
            "already_exists": was_active,
            "check_url": url_for(
                "event.relationship_category_delete_status",
                event_code=event.event_code,
                category_id=category.id,
            ),
            "delete_url": url_for(
                "event.delete_relationship_category",
                event_code=event.event_code,
                category_id=category.id,
            ),
            "message": "이미 있는 관계입니다." if was_active else "관계가 추가되었습니다.",
        }
    )


@event_bp.route("/relationship-categories/<int:category_id>/delete-status")
@require_event_input
def relationship_category_delete_status(event_code: str, category_id: int):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event, json_response=True)
    if archived_response:
        return archived_response
    category = get_relationship_category_or_404(category_id, event.id)
    if category is None:
        return jsonify({"success": False, "message": "이미 삭제된 관계이거나 찾을 수 없습니다."}), 404

    usage_count = active_gifts_query(event).filter(Gift.relation == category.name).count()
    message = (
        f'"{category.name}" 관계가 적용된 기존 내역 {usage_count}건이 미분류로 변경됩니다. 계속할까요?'
        if usage_count
        else f'"{category.name}" 관계를 목록에서 삭제합니다. 계속할까요?'
    )
    return jsonify({"success": True, "message": message, "usage_count": usage_count})


@event_bp.route("/relationship-categories/<int:category_id>/delete", methods=["POST"])
@require_event_input
def delete_relationship_category(event_code: str, category_id: int):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event, json_response=True)
    if archived_response:
        return archived_response
    category = get_relationship_category_or_404(category_id, event.id)
    if category is None:
        return jsonify({"success": False, "message": "이미 삭제된 관계이거나 찾을 수 없습니다."}), 404

    category_name = category.name
    category_id_value = category.id
    category, affected_count = deactivate_relationship_category(
        event,
        category_name,
        actor_name=get_inputter_name(event_code),
    )
    if category is None:
        return jsonify({"success": False, "message": "이미 삭제된 관계이거나 찾을 수 없습니다."}), 404
    record_relationship_category_deleted(
        event_id=event.id,
        actor_name=get_inputter_name(event_code),
        name=category_name,
        category_id=category_id_value,
        affected_gift_count=affected_count,
        detail=category_name,
    )
    db.session.commit()
    return jsonify({"success": True, "message": f'"{category_name}" 관계가 삭제되었습니다.'})


@event_bp.route("/summary")
@require_event_input
def summary(event_code: str):
    event = get_event_or_404(event_code)
    inputter_name = get_inputter_name(event_code)
    stats = build_event_stats(event, relation_order=relation_order(event))

    return render_template(
        "event/summary.html",
        event=event,
        inputter_name=inputter_name,
        summary=stats,
        relation_stats=stats["relation_stats"],
        amount_buckets=stats["amount_buckets"],
        ticket_stats=stats["ticket_stats"],
        side_stats=stats["side_stats"],
    )


@event_bp.route("/export")
@require_event_input
def export(event_code: str):
    # Filename and A1 title intentionally avoid the admin-only event name; the workbook layout is user-confirmed.
    EXCEL_TITLE = "축의금 내역"
    EXCEL_FILENAME_PREFIX = "축의금_내역"

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    except ImportError:
        flash("엑셀 파일을 만들 수 없습니다. 관리자에게 문의해 주세요.", "error")
        return redirect(url_for("event.records", event_code=event_code))

    event = get_event_or_404(event_code)
    side_rank = {side: index for index, side in enumerate(event.ordered_sides())}
    gifts = sorted(
        active_gifts_query(event).all(),
        key=lambda gift: (side_rank.get(gift.side, 99), gift.envelope_no, gift.id),
    )

    wb = Workbook()
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    ws = wb.active
    ws.title = EXCEL_TITLE

    header_row = 6
    data_start_row = header_row + 1
    data_end_row = header_row + len(gifts)
    formula_end_row = max(data_start_row, data_end_row)
    headers = ["구분", "봉투번호", "이름", "금액", "식권", "관계", "메모", "입력시간", "수정시간"]

    ws["A1"] = EXCEL_TITLE
    ws.merge_cells("A1:I1")
    ws["A1"].font = Font(bold=True, size=15, color="222222")
    ws["A1"].alignment = Alignment(vertical="center")

    for column_index, value in enumerate(["구분", "건수", "금액", "식권"], start=1):
        ws.cell(row=3, column=column_index, value=value)
    for column_index, value in enumerate(
        [
            "현재 표시",
            f"=SUBTOTAL(103,C{data_start_row}:C{formula_end_row})",
            f"=SUBTOTAL(109,D{data_start_row}:D{formula_end_row})",
            f"=SUBTOTAL(109,E{data_start_row}:E{formula_end_row})",
        ],
        start=1,
    ):
        ws.cell(row=4, column=column_index, value=value)

    for column_index, header in enumerate(headers, start=1):
        ws.cell(row=header_row, column=column_index, value=header)

    neutral_fill = PatternFill("solid", fgColor="EDEDED")
    summary_value_fill = PatternFill("solid", fgColor="F7F7F7")
    header_font = Font(bold=True, color="333333")
    thin_side = Side(style="thin", color="D9D9D9")
    table_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    for row_no in (3, 4, header_row):
        max_col = 4 if row_no in (3, 4) else len(headers)
        for column_index in range(1, max_col + 1):
            cell = ws.cell(row=row_no, column=column_index)
            cell.border = table_border
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if row_no in (3, header_row):
                cell.fill = neutral_fill
                cell.font = header_font
            else:
                cell.fill = summary_value_fill

    ws["B4"].number_format = '0"건"'
    ws["C4"].number_format = '#,##0"원"'
    ws["D4"].number_format = '0"장"'

    for row_index, gift in enumerate(gifts, start=data_start_row):
        row_values = [
            event.side_label(gift.side),
            gift.envelope_no,
            gift.name,
            gift.amount,
            gift.meal_ticket_count,
            gift.relation or "",
            gift.memo or "",
            gift.created_at.strftime("%Y-%m-%d %H:%M") if gift.created_at else "",
            gift.updated_at.strftime("%Y-%m-%d %H:%M") if gift.updated_at else "",
        ]
        for column_index, value in enumerate(row_values, start=1):
            cell = ws.cell(row=row_index, column=column_index, value=value)
            cell.border = table_border
            cell.alignment = Alignment(vertical="center")

    column_widths = {"A": 12, "B": 9, "C": 14, "D": 13, "E": 7, "F": 12, "G": 24, "H": 18, "I": 18}
    for column_letter, width in column_widths.items():
        ws.column_dimensions[column_letter].width = width
    for row in ws.iter_rows(min_row=data_start_row, max_row=data_end_row):
        row[0].alignment = Alignment(horizontal="center", vertical="center")
        row[1].alignment = Alignment(horizontal="center", vertical="center")
        row[3].alignment = Alignment(horizontal="right", vertical="center")
        row[3].number_format = "#,##0"
        row[4].alignment = Alignment(horizontal="center", vertical="center")

    ws.auto_filter.ref = f"A{header_row}:I{max(header_row, data_end_row)}"
    ws.freeze_panes = f"A{data_start_row}"
    ws.column_dimensions["H"].hidden = True
    ws.column_dimensions["I"].hidden = True

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    timestamp = utc_now().astimezone(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d_%H%M")
    filename = f"{EXCEL_FILENAME_PREFIX}_{timestamp}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
