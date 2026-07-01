"""Audit log helpers.

Future structured audit fields such as category, summary, or details_json should
be assembled in this service layer while preserving blueprint call sites.
"""

from models import log_action


SYSTEM_ADMIN = "system_admin"


def format_amount_for_audit(amount: int | None) -> str:
    value = int(amount or 0)
    sign = "-" if value < 0 else ""
    value = abs(value)
    manwon = value // 10000
    remainder = value % 10000
    if remainder == 0:
        amount_text = str(manwon)
    else:
        decimal = f"{remainder:04d}".rstrip("0")
        amount_text = f"{manwon}.{decimal}"
    return f"{sign}{amount_text}만원"


def short_side_label(label: str | None) -> str:
    text = (label or "").strip()
    if text == "신랑측":
        return "신랑"
    if text == "신부측":
        return "신부"
    return text[:-1] if text.endswith("측") else text


def side_key_for_audit(side: str | None) -> str:
    return "side_b" if side == "b" else "side_a"


def gift_snapshot(gift, event, *, inputter_name: str | None = None) -> dict:
    side_label = event.side_label(gift.side)
    amount_display = format_amount_for_audit(gift.amount)
    return {
        "side_key": side_key_for_audit(gift.side),
        "side_label_at_time": side_label,
        "side_short_label": short_side_label(side_label),
        "envelope_no": gift.envelope_no,
        "name": gift.name,
        "amount": gift.amount,
        "amount_display": amount_display,
        "meal_ticket_count": gift.meal_ticket_count,
        "relationship": gift.relation,
        "memo_present": bool(gift.memo),
        "inputter_name": inputter_name,
    }


def gift_create_summary(snapshot: dict) -> str:
    return (
        f"{snapshot['side_short_label']} #{snapshot['envelope_no']} · "
        f"{snapshot['name']} · {snapshot['amount_display']} · "
        f"식권{snapshot['meal_ticket_count']}"
    )


def gift_delete_summary(snapshot: dict) -> str:
    return (
        f"{snapshot['side_short_label']} #{snapshot['envelope_no']} · "
        f"{snapshot['name']} 삭제 · {snapshot['amount_display']}"
    )


def record_audit(
    *,
    event_id: int | None,
    action: str,
    actor_type: str = "inputter",
    actor_name: str | None = None,
    gift_id: int | None = None,
    detail: str | None = None,
    category: str | None = None,
    summary: str | None = None,
    details_json: dict | None = None,
) -> None:
    log_action(
        event_id=event_id,
        gift_id=gift_id,
        actor_type=actor_type,
        actor_name=actor_name,
        action=action,
        detail=detail,
        category=category,
        summary=summary,
        details_json=details_json,
    )


def record_event_created(*, event_id: int, event_code: str) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_create",
        detail=f"event_code={event_code}",
        category="event",
    )


def record_event_updated(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_update",
        category="event",
    )


def record_event_pin_changed(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_pin_update",
        detail="입력 PIN 변경",
        category="pin",
    )


def record_event_archived(
    *,
    event_id: int,
    actor_name: str = SYSTEM_ADMIN,
    actor_type: str = SYSTEM_ADMIN,
    detail: str | None = None,
) -> None:
    record_audit(
        event_id=event_id,
        actor_type=actor_type,
        actor_name=actor_name,
        action="event_archive",
        detail=detail,
        category="status",
    )


def record_event_unarchived(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_unarchive",
        category="status",
    )


def record_gift_created(
    *,
    event,
    gift,
    actor_name: str | None,
) -> None:
    snapshot = gift_snapshot(gift, event, inputter_name=actor_name)
    record_audit(
        event_id=event.id,
        gift_id=gift.id,
        actor_name=actor_name,
        action="gift_create",
        detail=f"{gift.side} #{gift.envelope_no} {gift.name}",
        category="gift",
        summary=gift_create_summary(snapshot),
        details_json={"snapshot": snapshot},
    )


def record_gift_updated(
    *,
    event_id: int,
    gift_id: int,
    actor_name: str | None,
    detail: str,
) -> None:
    record_audit(
        event_id=event_id,
        gift_id=gift_id,
        actor_name=actor_name,
        action="gift_update",
        detail=detail,
        category="gift",
    )


def record_gift_deleted(
    *,
    event,
    gift,
    actor_name: str | None,
) -> None:
    snapshot = gift_snapshot(gift, event, inputter_name=actor_name)
    record_audit(
        event_id=event.id,
        gift_id=gift.id,
        actor_name=actor_name,
        action="gift_delete",
        detail=f"{gift.side} #{gift.envelope_no} {gift.name}",
        category="gift",
        summary=gift_delete_summary(snapshot),
        details_json={"deleted_snapshot": snapshot},
    )


def record_event_reset(*, event_id: int, actor_name: str | None, detail: str) -> None:
    record_audit(
        event_id=event_id,
        actor_name=actor_name,
        action="event_reset",
        detail=detail,
        category="gift",
    )


def record_relationship_category_deleted(
    *,
    event_id: int,
    actor_name: str | None,
    detail: str,
) -> None:
    record_audit(
        event_id=event_id,
        actor_name=actor_name,
        action="relationship_category_delete",
        detail=detail,
        category="relationship",
    )
