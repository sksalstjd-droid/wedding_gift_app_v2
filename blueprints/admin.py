from datetime import datetime, timezone

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from extensions import db
from models import AdminUser, AuditLog, Event, Gift, RelationshipCategory, log_action, utc_now
from services.event_codes import generate_event_code
from services.security import hash_secret, is_safe_next_url, require_system_admin

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def build_event_name(groom_name: str, bride_name: str) -> str:
    return f"{groom_name}♡{bride_name} 결혼식"


def side_labels_from_order(side_order: str) -> tuple[str, str]:
    if side_order == "groom_first":
        return "신랑측", "신부측"
    return "신부측", "신랑측"


def current_side_order(event: Event) -> str:
    return "groom_first" if event.side_a_label == "신랑측" and event.side_b_label == "신부측" else "bride_first"


def event_stats(event: Event) -> dict:
    active_gifts = Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None)).all()
    side_stats = []
    for side in ("a", "b"):
        side_gifts = [gift for gift in active_gifts if gift.side == side]
        side_stats.append(
            {
                "label": event.side_label(side),
                "count": len(side_gifts),
                "amount": sum(gift.amount for gift in side_gifts),
                "tickets": sum(gift.meal_ticket_count for gift in side_gifts),
            }
        )
    return {
        "count": len(active_gifts),
        "amount": sum(gift.amount for gift in active_gifts),
        "tickets": sum(gift.meal_ticket_count for gift in active_gifts),
        "side_stats": side_stats,
    }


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
        groom_name = request.form.get("groom_name", "").strip()
        bride_name = request.form.get("bride_name", "").strip()
        event_name = build_event_name(groom_name, bride_name) if groom_name and bride_name else ""
        side_a_label, side_b_label = side_labels_from_order(request.form.get("side_order", "bride_first"))
        input_pin = request.form.get("input_pin", "").strip()
        input_pin_confirm = request.form.get("input_pin_confirm", "").strip()

        if not groom_name or not bride_name or not input_pin:
            flash("신랑 이름, 신부 이름, 입력 PIN은 필수입니다.", "error")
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
            side_a_label=side_a_label,
            side_b_label=side_b_label,
            input_pin_hash=hash_secret(input_pin),
        )
        db.session.add(event)
        db.session.flush()
        log_action(
            event_id=event.id,
            actor_type="system_admin",
            actor_name="system_admin",
            action="event_create",
            detail=f"event_code={event.event_code}",
        )
        db.session.commit()
        flash("이벤트가 생성되었습니다.", "success")
        return redirect(url_for("admin.event_detail", event_id=event.id))

    return render_template("admin/event_form.html", event=None)


@admin_bp.route("/events/<int:event_id>")
@require_system_admin
def event_detail(event_id: int):
    event = Event.query.get_or_404(event_id)
    tab = request.args.get("tab", "overview")
    valid_tabs = {"overview", "records", "stats", "settings", "logs"}
    if tab not in valid_tabs:
        tab = "overview"
    stats = event_stats(event)
    recent_gifts = (
        Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None))
        .order_by(Gift.created_at.desc(), Gift.id.desc())
        .limit(10)
        .all()
    )
    recent_logs = (
        AuditLog.query.filter(AuditLog.event_id == event.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(50 if tab == "logs" else 10)
        .all()
    )
    return render_template(
        "admin/event_detail.html",
        event=event,
        tab=tab,
        stats=stats,
        recent_gifts=recent_gifts,
        recent_logs=recent_logs,
        side_order=current_side_order(event),
    )


@admin_bp.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@require_system_admin
def edit_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    if request.method == "POST":
        groom_name = request.form.get("groom_name", "").strip()
        bride_name = request.form.get("bride_name", "").strip()
        input_pin = request.form.get("input_pin", "").strip()
        input_pin_confirm = request.form.get("input_pin_confirm", "").strip()
        if not groom_name or not bride_name:
            flash("신랑 이름과 신부 이름은 필수입니다.", "error")
            return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))
        if input_pin and input_pin != input_pin_confirm:
            flash("새 입력 PIN 확인이 일치하지 않습니다.", "error")
            return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))

        event.groom_name = groom_name
        event.bride_name = bride_name
        event.event_name = build_event_name(groom_name, bride_name)
        event.side_a_label, event.side_b_label = side_labels_from_order(request.form.get("side_order", "bride_first"))
        if input_pin:
            event.input_pin_hash = hash_secret(input_pin)
            log_action(
                event_id=event.id,
                actor_type="system_admin",
                actor_name="system_admin",
                action="event_pin_update",
            )
        event.updated_at = utc_now()
        log_action(
            event_id=event.id,
            actor_type="system_admin",
            actor_name="system_admin",
            action="event_update",
        )
        db.session.commit()
        flash("이벤트 설정을 저장했습니다.", "success")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))
    return render_template("admin/event_form.html", event=event)


@admin_bp.route("/events/<int:event_id>/archive", methods=["POST"])
@require_system_admin
def archive_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    confirm_name = request.form.get("confirm_event_name", "").strip()
    if confirm_name != event.event_name:
        flash("이벤트명이 일치하지 않아 보관 처리하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id))
    event.status = "archived"
    event.archived_at = utc_now()
    log_action(
        event_id=event.id,
        actor_type="system_admin",
        actor_name="system_admin",
        action="event_archive",
    )
    db.session.commit()
    flash("이벤트를 보관 처리했습니다.", "success")
    return redirect(url_for("admin.events", status="archived"))


@admin_bp.route("/events/<int:event_id>/unarchive", methods=["POST"])
@require_system_admin
def unarchive_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    event.status = "active"
    event.archived_at = None
    event.updated_at = utc_now()
    log_action(
        event_id=event.id,
        actor_type="system_admin",
        actor_name="system_admin",
        action="event_unarchive",
    )
    db.session.commit()
    flash("입력 마감을 해제했습니다.", "success")
    return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))


@admin_bp.route("/events/<int:event_id>/delete", methods=["POST"])
@require_system_admin
def hard_delete_event(event_id: int):
    event = Event.query.get_or_404(event_id)
    confirm_name = request.form.get("confirm_event_name", "").strip()
    password = request.form.get("admin_password", "")
    admin = AdminUser.query.get(session.get("system_admin_id"))

    if not admin or not check_password_hash(admin.password_hash, password):
        flash("관리자 비밀번호가 올바르지 않아 삭제하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))
    if confirm_name != event.event_name:
        flash("이벤트명이 일치하지 않아 삭제하지 않았습니다.", "error")
        return redirect(url_for("admin.event_detail", event_id=event.id, tab="settings"))

    AuditLog.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    Gift.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    RelationshipCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
    db.session.delete(event)
    db.session.commit()
    flash("이벤트를 완전히 삭제했습니다.", "success")
    return redirect(url_for("admin.events", status="all"))
