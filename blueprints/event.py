from io import BytesIO
from types import SimpleNamespace

from flask import Blueprint, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from extensions import db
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

DEFAULT_RELATIONS = ["가족", "친척", "친구", "직장", "지인", "기타"]

event_bp = Blueprint("event", __name__, url_prefix="/e/<event_code>")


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


def relation_options(event: Event) -> list[str]:
    custom = [
        row.name
        for row in RelationshipCategory.query.filter_by(event_id=event.id)
        .order_by(RelationshipCategory.sort_order.asc(), RelationshipCategory.created_at.asc(), RelationshipCategory.id.asc())
        .all()
    ]
    return DEFAULT_RELATIONS + [name for name in custom if name not in DEFAULT_RELATIONS]


def save_custom_relation(event: Event, relation: str | None) -> None:
    relation_name = (relation or "").strip()
    if not relation_name or relation_name in DEFAULT_RELATIONS:
        return
    exists = RelationshipCategory.query.filter_by(event_id=event.id, name=relation_name).first()
    if exists:
        return
    max_sort_order = (
        db.session.query(db.func.max(RelationshipCategory.sort_order))
        .filter(RelationshipCategory.event_id == event.id)
        .scalar()
    )
    db.session.add(
        RelationshipCategory(
            event_id=event.id,
            name=relation_name,
            sort_order=(max_sort_order or 0) + 1,
        )
    )


def next_envelope_no(event: Event, side: str) -> int:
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


def relation_filter_options(event: Event) -> list[dict[str, str]]:
    options = [
        {"value": "all", "label": "전체", "kind": "all"},
        {"value": "__unclassified__", "label": "미분류", "kind": "unclassified"},
    ]
    options.extend({"value": relation, "label": relation, "kind": "default"} for relation in DEFAULT_RELATIONS)
    options.extend(
        {"value": relation, "label": relation, "kind": "custom"}
        for relation in relation_options(event)
        if relation not in DEFAULT_RELATIONS
    )
    return options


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
def login(event_code: str):
    event = get_event_or_404(event_code)
    if event.status not in {"active", "archived"}:
        flash("현재 사용할 수 없는 이벤트입니다.", "error")
    if request.method == "POST" and event.status in {"active", "archived"}:
        input_pin = request.form.get("input_pin", "").strip()
        inputter_name = request.form.get("inputter_name", "").strip()
        if not inputter_name:
            flash("입력자 이름을 입력해 주세요.", "error")
        elif verify_secret(event.input_pin_hash, input_pin):
            set_event_auth(event.event_code, inputter_name)
            next_url = request.args.get("next")
            return redirect(next_url if is_safe_next_url(next_url) else url_for("event.input_page", event_code=event.event_code))
        else:
            flash("입력 PIN이 올바르지 않습니다.", "error")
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
        relation = relation_custom or relation_preset or None
        memo = request.form.get("memo", "").strip() or None

        try:
            envelope_no = int(envelope_raw)
            amount = int(amount_manwon_raw) * 10000
            meal_ticket_count = int(meal_raw)
        except ValueError:
            flash("봉투번호, 금액, 식권 수를 숫자로 입력해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code))

        if not name:
            flash("이름을 입력해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_no))

        duplicate = active_gifts_query(event).filter_by(side=side, envelope_no=envelope_no).first()
        if duplicate:
            flash(f"이미 입력된 봉투번호입니다. {event.side_label(side)} #{envelope_no}은 이미 등록되어 있어요. 번호를 확인해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_no))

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
            save_custom_relation(event, relation)
            db.session.flush()
            record_gift_created(
                event=event,
                gift=gift,
                actor_name=inputter_name,
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash(f"이미 입력된 봉투번호입니다. {event.side_label(side)} #{envelope_no}은 이미 등록되어 있어요. 번호를 확인해 주세요.", "error")
            return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side, next_no=envelope_no))

        flash(f"{event.side_label(side)} #{envelope_no} 저장 완료", "success")
        return redirect(url_for("event.input_page", event_code=event.event_code, next_side=side))

    ordered_sides = event.ordered_sides()
    next_side = request.args.get("next_side", ordered_sides[0])
    if next_side not in {"a", "b"}:
        next_side = ordered_sides[0]
    next_by_side = {"a": 1, "b": 1}
    next_no = request.args.get("next_no") or "1"
    recent_gifts = active_gifts_query(event).order_by(Gift.created_at.desc(), Gift.id.desc()).limit(5).all()
    return render_template(
        "event/input.html",
        event=event,
        inputter_name=inputter_name,
        next_side=next_side,
        next_no=next_no,
        next_envelope_by_side=next_by_side,
        relation_options=relation_options(event),
        side_options=side_options(event),
        recent_gifts=recent_gifts,
    )


@event_bp.route("/records")
@require_event_input
def records(event_code: str):
    event = get_event_or_404(event_code)
    gifts = active_gifts_query(event).order_by(Gift.side.asc(), Gift.envelope_no.asc(), Gift.id.asc()).all()

    return render_template(
        "event/records.html",
        event=event,
        gifts=gifts,
        relation_filter_options=relation_filter_options(event),
        relation_options=relation_options(event),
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
        archived_response = block_archived_write(event)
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
            flash("봉투번호, 금액, 식권 수를 숫자로 입력해 주세요.", "error")
            return redirect(request.url)
        name = request.form.get("name", "").strip()
        if not name:
            flash("이름을 입력해 주세요.", "error")
            return redirect(request.url)

        duplicate = (
            active_gifts_query(event)
            .filter(Gift.id != gift.id, Gift.side == side, Gift.envelope_no == envelope_no)
            .first()
        )
        if duplicate:
            flash(f"이미 입력된 봉투번호입니다. {event.side_label(side)} #{envelope_no}은 이미 등록되어 있어요. 번호를 확인해 주세요.", "error")
            return redirect(request.url)

        before_values = gift_update_values(gift)
        gift.side = side
        gift.envelope_no = envelope_no
        gift.name = name
        gift.amount = amount
        gift.meal_ticket_count = meal_ticket_count
        relation_preset = (request.form.get("relation_preset") or request.form.get("relation") or "").strip()
        relation_custom = request.form.get("relation_custom", "").strip()
        gift.relation = relation_custom or relation_preset or None
        gift.memo = request.form.get("memo", "").strip() or None
        gift.updated_by_name = inputter_name
        gift.updated_at = utc_now()
        save_custom_relation(event, gift.relation)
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
            flash(f"이미 입력된 봉투번호입니다. {event.side_label(side)} #{envelope_no}은 이미 등록되어 있어요. 번호를 확인해 주세요.", "error")
            return redirect(request.url)

        flash("수정했습니다.", "success")
        return_url = request.form.get("return_url")
        return redirect(return_url if is_safe_next_url(return_url) else url_for("event.records", event_code=event.event_code))

    return_url = request.args.get("return_url") or url_for("event.records", event_code=event.event_code)
    return render_template(
        "event/edit_gift.html",
        event=event,
        gift=gift,
        relation_options=relation_options(event),
        side_options=side_options(event),
        default_relation_options=DEFAULT_RELATIONS,
        custom_relation_categories=RelationshipCategory.query.filter_by(event_id=event.id)
        .order_by(RelationshipCategory.sort_order.asc(), RelationshipCategory.created_at.asc(), RelationshipCategory.id.asc())
        .all(),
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
        flash("입력 PIN이 올바르지 않아 초기화하지 않았습니다.", "error")
        return redirect(url_for("event.input_page", event_code=event.event_code))

    now = utc_now()
    active_gifts = active_gifts_query(event).all()
    deleted_gifts_count = len(active_gifts)
    relationship_category_count = RelationshipCategory.query.filter_by(event_id=event.id).count()
    for gift in active_gifts:
        gift.deleted_at = now
        gift.deleted_by_name = inputter_name
        gift.updated_at = now

    RelationshipCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    record_event_reset(
        event_id=event.id,
        actor_name=inputter_name,
        deleted_gifts_count=deleted_gifts_count,
        cleared_relationship_categories=True,
        relationship_category_count=relationship_category_count,
        detail=f"soft_deleted_gifts={deleted_gifts_count}; cleared_relationship_categories=true",
    )
    db.session.commit()
    flash("현재 이벤트의 입력 데이터가 초기화되었습니다.", "success")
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
        flash("입력 PIN이 올바르지 않아 입력 마감을 실행하지 않았습니다.", "error")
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
    flash("삭제했습니다.", "success")
    return_url = request.form.get("return_url")
    return redirect(return_url if is_safe_next_url(return_url) else url_for("event.records", event_code=event.event_code))


def get_relationship_category_or_404(category_id: int, event_id: int):
    return RelationshipCategory.query.filter(
        RelationshipCategory.id == category_id,
        RelationshipCategory.event_id == event_id,
    ).first()


@event_bp.route("/relationship-categories/<int:category_id>/delete-status")
@require_event_input
def relationship_category_delete_status(event_code: str, category_id: int):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event, json_response=True)
    if archived_response:
        return archived_response
    category = get_relationship_category_or_404(category_id, event.id)
    if category is None:
        return jsonify({"success": False, "message": "이미 삭제되었거나 찾을 수 없는 관계입니다."}), 404

    usage_count = active_gifts_query(event).filter(Gift.relation == category.name).count()
    if usage_count > 0:
        return jsonify(
            {
                "success": False,
                "message": f'"{category.name}" 관계는 현재 {usage_count}건의 내역에서 사용 중입니다.',
                "usage_count": usage_count,
            }
        ), 409

    return jsonify({"success": True, "message": "삭제할 수 있는 관계입니다.", "usage_count": 0})


@event_bp.route("/relationship-categories/<int:category_id>/delete", methods=["POST"])
@require_event_input
def delete_relationship_category(event_code: str, category_id: int):
    event = get_event_or_404(event_code)
    archived_response = block_archived_write(event, json_response=True)
    if archived_response:
        return archived_response
    category = get_relationship_category_or_404(category_id, event.id)
    if category is None:
        return jsonify({"success": False, "message": "이미 삭제되었거나 찾을 수 없는 관계입니다."}), 404

    usage_count = active_gifts_query(event).filter(Gift.relation == category.name).count()
    if usage_count > 0:
        return jsonify(
            {
                "success": False,
                "message": f'"{category.name}" 관계는 현재 {usage_count}건의 내역에서 사용 중입니다.',
                "usage_count": usage_count,
            }
        ), 409

    category_name = category.name
    category_id_value = category.id
    db.session.delete(category)
    record_relationship_category_deleted(
        event_id=event.id,
        actor_name=get_inputter_name(event_code),
        name=category_name,
        category_id=category_id_value,
        detail=category_name,
    )
    db.session.commit()
    return jsonify({"success": True, "message": f'"{category_name}" 관계를 삭제했습니다.'})


@event_bp.route("/summary")
@require_event_input
def summary(event_code: str):
    event = get_event_or_404(event_code)
    gifts = active_gifts_query(event).all()
    total_amount = sum(g.amount for g in gifts)
    total_count = len(gifts)
    total_tickets = sum(g.meal_ticket_count for g in gifts)
    average = total_amount // total_count if total_count else 0

    side_stats = []
    for side in event.ordered_sides():
        side_gifts = [gift for gift in gifts if gift.side == side]
        side_stats.append(
            {
                "side": event.side_label(side),
                "count": len(side_gifts),
                "amount": sum(gift.amount for gift in side_gifts),
                "tickets": sum(gift.meal_ticket_count for gift in side_gifts),
            }
        )

    relation_sort_order = {name: index for index, name in enumerate(relation_options(event))}
    relation_stats_by_name = {}
    for gift in gifts:
        name = (gift.relation or "").strip() or "미분류"
        relation_stats_by_name.setdefault(name, {"name": name, "count": 0, "amount": 0, "tickets": 0})
        relation_stats_by_name[name]["count"] += 1
        relation_stats_by_name[name]["amount"] += gift.amount
        relation_stats_by_name[name]["tickets"] += gift.meal_ticket_count
    relation_stats = sorted(
        relation_stats_by_name.values(),
        key=lambda row: (9999 if row["name"] == "미분류" else relation_sort_order.get(row["name"], 5000), row["name"]),
    )

    amount_buckets = [
        {"label": "10만원 미만", "count": 0},
        {"label": "10만원대", "count": 0},
        {"label": "20만원대", "count": 0},
        {"label": "30만원대", "count": 0},
        {"label": "40만원대", "count": 0},
        {"label": "50만원 이상", "count": 0},
    ]
    for gift in gifts:
        if gift.amount < 100000:
            amount_buckets[0]["count"] += 1
        elif gift.amount < 200000:
            amount_buckets[1]["count"] += 1
        elif gift.amount < 300000:
            amount_buckets[2]["count"] += 1
        elif gift.amount < 400000:
            amount_buckets[3]["count"] += 1
        elif gift.amount < 500000:
            amount_buckets[4]["count"] += 1
        else:
            amount_buckets[5]["count"] += 1
    max_amount_bucket_count = max([bucket["count"] for bucket in amount_buckets] or [0])
    for bucket in amount_buckets:
        bucket["percent"] = round(bucket["count"] / max_amount_bucket_count * 100) if max_amount_bucket_count else 0

    ticket_stats_by_count = {}
    for gift in gifts:
        ticket_stats_by_count[gift.meal_ticket_count] = ticket_stats_by_count.get(gift.meal_ticket_count, 0) + 1
    ticket_stats = [
        {"label": f"{ticket_count}장", "count": count}
        for ticket_count, count in sorted(ticket_stats_by_count.items())
    ]
    max_ticket_count = max([row["count"] for row in ticket_stats] or [0])
    for row in ticket_stats:
        row["percent"] = round(row["count"] / max_ticket_count * 100) if max_ticket_count else 0

    return render_template(
        "event/summary.html",
        event=event,
        summary=SimpleNamespace(
            total_amount=total_amount,
            total_count=total_count,
            total_tickets=total_tickets,
            average_amount=average,
        ),
        relation_stats=relation_stats,
        amount_buckets=amount_buckets,
        ticket_stats=ticket_stats,
        side_stats=side_stats,
    )


@event_bp.route("/export")
@require_event_input
def export(event_code: str):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    except ImportError:
        flash("openpyxl이 설치되어 있지 않습니다.", "error")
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
    ws.title = "축의금 내역"

    header_row = 6
    data_start_row = header_row + 1
    data_end_row = header_row + len(gifts)
    formula_end_row = max(data_start_row, data_end_row)
    headers = ["구분", "봉투번호", "이름", "금액", "식권", "관계", "메모", "입력시간", "수정시간"]

    ws["A1"] = event.event_name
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
    filename = f"축의금_내역_{event.event_name}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
