from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from extensions import db
from models import AdminUser, AuditLog, Event, Gift, RelationshipCategory, utc_now
from services.audit import (
    build_event_update_changes,
    event_update_values,
    record_event_archived,
    record_event_created,
    record_event_pin_changed,
    record_event_unarchived,
    record_event_updated,
)
from services.event_codes import generate_event_code
from services.security import hash_secret, is_safe_next_url, require_system_admin

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

KST = ZoneInfo("Asia/Seoul")

def current_side_order(event: Event) -> str:
    return event.side_order if event.side_order in {"bride_first", "groom_first"} else "bride_first"


def normalize_side_order(side_order: str | None) -> str:
    return "groom_first" if side_order == "groom_first" else "bride_first"


def event_stats(event: Event) -> dict:
    active_gifts = Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None)).all()
    total_count = len(active_gifts)
    total_amount = sum(gift.amount for gift in active_gifts)
    total_tickets = sum(gift.meal_ticket_count for gift in active_gifts)
    side_stats = []
    for side in event.ordered_sides():
        side_gifts = [gift for gift in active_gifts if gift.side == side]
        side_stats.append(
            {
                "label": event.side_label(side),
                "count": len(side_gifts),
                "amount": sum(gift.amount for gift in side_gifts),
                "tickets": sum(gift.meal_ticket_count for gift in side_gifts),
            }
        )

    relation_stats_by_name = {}
    for gift in active_gifts:
        relation_name = (gift.relation or "").strip() or "미분류"
        relation_stats_by_name.setdefault(relation_name, {"name": relation_name, "count": 0, "amount": 0, "tickets": 0})
        relation_stats_by_name[relation_name]["count"] += 1
        relation_stats_by_name[relation_name]["amount"] += gift.amount
        relation_stats_by_name[relation_name]["tickets"] += gift.meal_ticket_count
    relation_stats = sorted(relation_stats_by_name.values(), key=lambda row: (row["name"] == "미분류", row["name"]))

    amount_buckets = [
        {"label": "10만원 미만", "count": 0},
        {"label": "10만원대", "count": 0},
        {"label": "20만원대", "count": 0},
        {"label": "30만원대", "count": 0},
        {"label": "40만원대", "count": 0},
        {"label": "50만원 이상", "count": 0},
    ]
    for gift in active_gifts:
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
    for gift in active_gifts:
        ticket_stats_by_count[gift.meal_ticket_count] = ticket_stats_by_count.get(gift.meal_ticket_count, 0) + 1
    ticket_stats = [
        {"label": f"{ticket_count}장", "count": count}
        for ticket_count, count in sorted(ticket_stats_by_count.items())
    ]
    max_ticket_count = max([row["count"] for row in ticket_stats] or [0])
    for row in ticket_stats:
        row["percent"] = round(row["count"] / max_ticket_count * 100) if max_ticket_count else 0

    return {
        "count": total_count,
        "amount": total_amount,
        "tickets": total_tickets,
        "average": total_amount // total_count if total_count else 0,
        "side_stats": side_stats,
        "relation_stats": relation_stats,
        "amount_buckets": amount_buckets,
        "ticket_stats": ticket_stats,
    }


LOG_ACTION_LABELS = {
    "gift_create": "축의금 입력",
    "gift_update": "축의금 수정",
    "gift_delete": "축의금 삭제",
    "event_archive": "입력 마감",
    "event_unarchive": "입력 마감 해제",
    "event_pin_update": "입력 PIN 변경",
    "event_update": "이벤트 정보 수정",
    "event_hard_delete": "이벤트 완전 삭제",
    "event_create": "이벤트 생성",
    "event_reset": "전체 초기화",
    "relationship_category_delete": "관계 삭제",
}


LOG_ACTION_SHORT_LABELS = {
    "gift_create": "입력",
    "gift_update": "수정",
    "gift_delete": "삭제",
    "event_reset": "초기화",
    "event_archive": "마감",
    "event_unarchive": "해제",
    "event_pin_update": "PIN",
    "event_update": "설정",
    "event_create": "생성",
    "relationship_category_delete": "관계",
}


LOG_FILTER_GROUPS = {
    "gift_create": ("create", "입력"),
    "relationship_category_create": ("create", "입력"),
    "gift_update": ("update", "수정"),
    "relationship_category_update": ("update", "수정"),
    "gift_delete": ("delete", "삭제"),
    "relationship_category_delete": ("delete", "삭제"),
    "event_create": ("manage", "관리"),
    "event_update": ("manage", "관리"),
    "event_pin_update": ("manage", "관리"),
    "event_archive": ("manage", "관리"),
    "event_unarchive": ("manage", "관리"),
    "event_reset": ("manage", "관리"),
}


def to_kst(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(KST)


def audit_actor_label(log: AuditLog) -> str:
    if log.actor_type == "system_admin" or log.actor_name == "system_admin":
        return "관리자"
    return log.actor_name or "관리자"


def audit_filter_info(action: str) -> tuple[str, str]:
    return LOG_FILTER_GROUPS.get(action, ("manage", "관리"))


def audit_search_text(
    *,
    log: AuditLog,
    actor: str,
    action_label: str,
    action_short: str,
    filter_label: str,
    summary: str,
    changes: list,
) -> str:
    parts = [
        log.actor_name,
        actor,
        log.action,
        action_label,
        action_short,
        filter_label,
        summary,
        log.detail,
    ]
    details = log.details_json if isinstance(log.details_json, dict) else {}
    for key in ("target", "target_name", "name"):
        value = details.get(key)
        if value not in (None, ""):
            parts.append(value)

    envelope_no = details.get("target_envelope_no")
    if envelope_no not in (None, ""):
        parts.extend([f"#{envelope_no}", f"봉투{envelope_no}", f"봉투 {envelope_no}"])

    for change in changes:
        if not isinstance(change, dict):
            continue
        parts.extend([change.get("field"), change.get("from"), change.get("to")])

    return " ".join(str(part) for part in parts if part not in (None, ""))


def log_view_rows(logs: list[AuditLog]) -> list[dict]:
    rows = []
    for log in logs:
        log_time = to_kst(log.created_at)
        action_label = LOG_ACTION_LABELS.get(log.action, log.action)
        action_short = LOG_ACTION_SHORT_LABELS.get(log.action, action_label)
        filter_group, filter_label = audit_filter_info(log.action)
        actor = audit_actor_label(log)
        summary = log.summary or log.detail or ""
        details = log.details_json or {}
        changes = details.get("changes") if isinstance(details, dict) else []
        if not isinstance(changes, list):
            changes = []
        search_text = audit_search_text(
            log=log,
            actor=actor,
            action_label=action_label,
            action_short=action_short,
            filter_label=filter_label,
            summary=summary,
            changes=changes,
        )
        rows.append(
            {
                "date_label": log_time.strftime("%Y.%m.%d") if log_time else "",
                "time_label": log_time.strftime("%H:%M") if log_time else "",
                "actor": actor,
                "action": log.action,
                "action_label": action_label,
                "action_short": action_short,
                "action_class": log.action.replace("_", "-"),
                "category": log.category or "",
                "summary": summary,
                "changes": changes,
                "has_changes": bool(changes),
                "filter_group": filter_group,
                "filter_label": filter_label,
                "search_text": search_text,
            }
        )
    return rows


def log_view_groups(logs: list[AuditLog]) -> list[dict]:
    groups: list[dict] = []
    for row in log_view_rows(logs):
        if not groups or groups[-1]["date_label"] != row["date_label"]:
            groups.append({"date_label": row["date_label"], "rows": []})
        groups[-1]["rows"].append(row)
    return groups


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = AdminUser.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session["system_admin_id"] = user.id
            user.last_login_at = datetime.now(timezone.utc)
            db.session.commit()
            next_url = request.args.get("next")
            return redirect(next_url if is_safe_next_url(next_url) else url_for("admin.events"))
        flash("아이디 또는 비밀번호가 올바르지 않습니다.", "error")
    return render_template("admin/login.html")


@admin_bp.route("/logout", methods=["POST"])
def logout():
    session.pop("system_admin_id", None)
    return redirect(url_for("admin.login"))


@admin_bp.route("/events")
@require_system_admin
def events():
    status = request.args.get("status", "active")
    query = Event.query
    if status != "all":
        query = query.filter(Event.status == status)
    event_list = query.order_by(Event.created_at.desc()).all()
    return render_template("admin/events.html", events=event_list, status=status)


@admin_bp.route("/events/new", methods=["GET", "POST"])
@require_system_admin
def new_event():
    if request.method == "POST":
        event_name = request.form.get("event_name", "").strip()
        groom_name = request.form.get("groom_name", "").strip()
        bride_name = request.form.get("bride_name", "").strip()
        side_order = normalize_side_order(request.form.get("side_order"))
        input_pin = request.form.get("input_pin", "").strip()
        input_pin_confirm = request.form.get("input_pin_confirm", "").strip()

        if not event_name or not input_pin:
            flash("이벤트명과 입력 PIN은 필수입니다.", "error")
            return render_template("admin/event_form.html", event=None)
        if input_pin != input_pin_confirm:
            flash("입력 PIN 확인이 일치하지 않습니다.", "error")
            return render_template("admin/event_form.html", event=None)

        event_code = generate_event_code()
        while Event.query.filter_by(event_code=event_code).first():
            event_code = generate_event_code()

        event = Event(
            event_code=event_code,
            event_name=event_name,
            groom_name=groom_name or None,
            bride_name=bride_name or None,
            side_a_label="신부측",
            side_b_label="신랑측",
            side_order=side_order,
            input_pin_hash=hash_secret(input_pin),
        )
        db.session.add(event)
        db.session.flush()
        record_event_created(event=event)
        db.session.commit()
        flash("이벤트가 생성되었습니다.", "success")
        return redirect(url_for("admin.event_detail", event_id=event.id))

    return render_template("admin/event_form.html", event=None)


@admin_bp.route("/events/<int:event_id>")
@require_system_admin
def event_detail(event_id: int):
    event = Event.query.get_or_404(event_id)
    tab = request.args.get("tab", "overview")
    valid_tabs = {"overview", "settings", "stats", "logs", "status"}
    if tab not in valid_tabs:
        tab = "overview"
    stats = event_stats(event)
    recent_gifts = (
        Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None))
        .order_by(Gift.created_at.desc(), Gift.id.desc())
        .limit(10)
        .all()
    )
    recent_logs_query = (
        AuditLog.query.filter(AuditLog.event_id == event.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    if tab != "logs":
        recent_logs_query = recent_logs_query.limit(10)
    recent_logs = recent_logs_query.all()
    return render_template(
        "admin/event_detail.html",
        event=event,
        tab=tab,
        stats=stats,
        recent_gifts=recent_gifts,
        recent_logs=recent_logs,
        log_rows=log_view_rows(recent_logs),
        log_groups=log_view_groups(recent_logs),
        side_order=current_side_order(event),
    )


@admin_bp.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@require_system_admin
def edit_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    if request.method == "POST":
        event_name = request.form.get("event_name", "").strip()
        groom_name = request.form.get("groom_name", "").strip()
        bride_name = request.form.get("bride_name", "").strip()
        if not event_name:
            flash("이벤트명은 필수입니다.", "error")
            return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))

        before_values = event_update_values(event)
        event.event_name = event_name
        event.groom_name = groom_name or None
        event.bride_name = bride_name or None
        event.side_order = normalize_side_order(request.form.get("side_order"))
        event.updated_at = utc_now()
        changes = build_event_update_changes(before_values, event_update_values(event))
        if changes:
            record_event_updated(event=event, changes=changes)
        db.session.commit()
        flash("이벤트 설정을 저장했습니다.", "success")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))
    return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))


@admin_bp.route("/events/<int:event_id>/pin", methods=["POST"])
@require_system_admin
def update_event_pin(event_id: int):
    event = Event.query.get_or_404(event_id)
    input_pin = request.form.get("input_pin", "").strip()
    input_pin_confirm = request.form.get("input_pin_confirm", "").strip()
    if not input_pin:
        flash("새 입력 PIN을 입력해 주세요.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))
    if input_pin != input_pin_confirm:
        flash("새 입력 PIN 확인이 일치하지 않습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))

    event.input_pin_hash = hash_secret(input_pin)
    event.updated_at = utc_now()
    record_event_pin_changed(event_id=event.id)
    db.session.commit()
    flash("입력 PIN을 변경했습니다.", "success")
    return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))


@admin_bp.route("/events/<int:event_id>/archive", methods=["POST"])
@require_system_admin
def archive_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    confirm_name = request.form.get("confirm_event_name", "").strip()
    if confirm_name != event.event_name:
        flash("이벤트명이 일치하지 않아 보관 처리하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="status"))
    event.status = "archived"
    event.archived_at = utc_now()
    record_event_archived(event_id=event.id)
    db.session.commit()
    flash("이벤트를 보관 처리했습니다.", "success")
    return redirect(url_for("admin.event_detail", event_id=event.id, tab="status"))


@admin_bp.route("/events/<int:event_id>/unarchive", methods=["POST"])
@require_system_admin
def unarchive_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    event.status = "active"
    event.archived_at = None
    event.updated_at = utc_now()
    record_event_unarchived(event_id=event.id)
    db.session.commit()
    flash("입력 마감을 해제했습니다.", "success")
    return redirect(url_for("admin.event_detail", event_id=event.id, tab="status"))


@admin_bp.route("/events/<int:event_id>/delete", methods=["POST"])
@require_system_admin
def hard_delete_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    confirm_name = request.form.get("confirm_event_name", "").strip()
    password = request.form.get("admin_password", "")
    admin = AdminUser.query.get(session.get("system_admin_id"))

    if not admin or not check_password_hash(admin.password_hash, password):
        flash("관리자 비밀번호가 올바르지 않아 삭제하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="status"))
    if confirm_name != event.event_name:
        flash("이벤트명이 일치하지 않아 삭제하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="status"))

    AuditLog.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    Gift.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    RelationshipCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    db.session.delete(event)
    db.session.commit()
    flash("이벤트를 완전히 삭제했습니다.", "success")
    return redirect(url_for("admin.events", status="all"))
