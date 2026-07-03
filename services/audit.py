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
    parts = [
        f"{snapshot['side_short_label']} #{snapshot['envelope_no']}",
        snapshot["name"],
    ]
    relationship = (snapshot.get("relationship") or "").strip()
    if relationship:
        parts.append(relationship)
    parts.extend([snapshot["amount_display"], f"식권{snapshot['meal_ticket_count']}"])
    if snapshot.get("memo_present"):
        parts.append("메모")
    return " · ".join(parts)


def gift_delete_summary(snapshot: dict) -> str:
    parts = [
        f"{snapshot['side_short_label']} #{snapshot['envelope_no']}",
        snapshot["name"],
    ]
    relationship = (snapshot.get("relationship") or "").strip()
    if relationship:
        parts.append(relationship)
    parts.append(snapshot["amount_display"])
    if snapshot.get("memo_present"):
        parts.append("메모")
    return " · ".join(parts)


def format_envelope_for_audit(envelope_no: int | None) -> str:
    return f"#{envelope_no}" if envelope_no is not None else "#-"


def format_envelope_change_value(envelope_no: int | None) -> str:
    return str(envelope_no) if envelope_no is not None else "-"


def format_relationship_for_audit(value: str | None) -> str:
    return (value or "").strip() or "미분류"


def memo_state(value: str | None) -> str:
    return "있음" if (value or "").strip() else "없음"


def side_change_value(side: str | None, event) -> str:
    return short_side_label(event.side_label(side or "a"))


def gift_update_values(gift) -> dict:
    return {
        "side": gift.side,
        "envelope_no": gift.envelope_no,
        "name": gift.name,
        "amount": gift.amount,
        "meal_ticket_count": gift.meal_ticket_count,
        "relationship": gift.relation,
        "memo": gift.memo,
    }


def build_gift_update_changes(before: dict, after: dict, event) -> list[dict]:
    field_specs = [
        ("side", "측", lambda value: side_change_value(value, event)),
        ("envelope_no", "봉투", format_envelope_change_value),
        ("name", "이름", lambda value: value or "-"),
        ("amount", "금액", format_amount_for_audit),
        ("meal_ticket_count", "식권", lambda value: str(value if value is not None else 0)),
        ("relationship", "관계", format_relationship_for_audit),
    ]
    changes = []
    for key, label, formatter in field_specs:
        if before.get(key) != after.get(key):
            changes.append(
                {
                    "field": label,
                    "from": formatter(before.get(key)),
                    "to": formatter(after.get(key)),
                }
            )

    before_memo = before.get("memo") or ""
    after_memo = after.get("memo") or ""
    if before_memo != after_memo:
        before_state = memo_state(before_memo)
        after_state = memo_state(after_memo)
        if before_state == "있음" and after_state == "있음":
            before_state = "변경 전"
            after_state = "변경 후"
        changes.append({"field": "메모", "from": before_state, "to": after_state})

    return changes


def build_gift_update_target(values: dict, event) -> str:
    side_short = side_change_value(values.get("side"), event)
    envelope = format_envelope_for_audit(values.get("envelope_no"))
    name = values.get("name") or "-"
    return f"{side_short} {envelope} · {name}"


def gift_update_summary(target: str, changes: list[dict]) -> str:
    changed_fields = "/".join(change["field"] for change in changes)
    return f"{target} · {changed_fields}"


def format_blank_for_audit(value: str | None) -> str:
    return (value or "").strip() or "-"


def format_side_order_for_audit(value: str | None) -> str:
    return "신랑 먼저" if value == "groom_first" else "신부 먼저"


def event_update_values(event) -> dict:
    return {
        "event_name": event.event_name,
        "groom_name": event.groom_name,
        "bride_name": event.bride_name,
        "side_order": event.side_order,
    }


def build_event_update_changes(before: dict, after: dict) -> list[dict]:
    field_specs = [
        ("event_name", "이벤트명", format_blank_for_audit),
        ("groom_name", "신랑", format_blank_for_audit),
        ("bride_name", "신부", format_blank_for_audit),
        ("side_order", "순서", format_side_order_for_audit),
    ]
    changes = []
    for key, label, formatter in field_specs:
        if before.get(key) != after.get(key):
            changes.append(
                {
                    "field": label,
                    "from": formatter(before.get(key)),
                    "to": formatter(after.get(key)),
                }
            )
    return changes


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


def record_event_created(*, event) -> None:
    event_name = format_blank_for_audit(event.event_name)
    record_audit(
        event_id=event.id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_create",
        detail=f"event_code={event.event_code}",
        category="event",
        summary=f"이벤트 생성 · {event_name}" if event_name != "-" else "이벤트 생성",
        details_json={
            "event_id": event.id,
            "event_name": event.event_name,
            "event_code": event.event_code,
            "side_order": event.side_order,
            "groom_name": event.groom_name,
            "bride_name": event.bride_name,
        },
    )


def record_event_updated(*, event, changes: list[dict]) -> None:
    changed_fields = "/".join(change["field"] for change in changes)
    record_audit(
        event_id=event.id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_update",
        category="event",
        summary=f"설정 변경 · {changed_fields}",
        details_json={
            "target": event.event_name or "이벤트",
            "changes": changes,
        },
    )


def record_event_pin_changed(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_pin_update",
        detail="입력 PIN 변경",
        category="pin",
        summary="PIN 변경",
        details_json={"changed": True},
    )


def record_event_archived(
    *,
    event_id: int,
    actor_name: str = SYSTEM_ADMIN,
    actor_type: str = SYSTEM_ADMIN,
    detail: str | None = None,
    source: str = "admin",
) -> None:
    record_audit(
        event_id=event_id,
        actor_type=actor_type,
        actor_name=actor_name,
        action="event_archive",
        detail=detail,
        category="status",
        summary="입력 마감",
        details_json={"from": "진행중", "to": "마감", "source": source},
    )


def record_event_unarchived(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_unarchive",
        category="status",
        summary="마감 해제",
        details_json={"from": "마감", "to": "진행중", "source": "admin"},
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
    event,
    gift,
    actor_name: str | None,
    changes: list[dict],
) -> None:
    after = gift_update_values(gift)
    target = build_gift_update_target(after, event)
    record_audit(
        event_id=event.id,
        gift_id=gift.id,
        actor_name=actor_name,
        action="gift_update",
        detail=f"{gift.side} #{gift.envelope_no} {gift.name}",
        category="gift",
        summary=gift_update_summary(target, changes),
        details_json={
            "target": target,
            "target_side": side_key_for_audit(gift.side),
            "target_envelope_no": gift.envelope_no,
            "target_name": gift.name,
            "changes": changes,
        },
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


def record_event_reset(
    *,
    event_id: int,
    actor_name: str | None,
    deleted_gifts_count: int,
    cleared_relationship_categories: bool,
    relationship_category_count: int,
    detail: str,
) -> None:
    record_audit(
        event_id=event_id,
        actor_name=actor_name,
        action="event_reset",
        detail=detail,
        category="gift",
        summary=f"전체 초기화 · {deleted_gifts_count}건 삭제",
        details_json={
            "deleted_gifts": deleted_gifts_count,
            "cleared_relationship_categories": cleared_relationship_categories,
            "relationship_category_count": relationship_category_count,
        },
    )


def record_relationship_category_deleted(
    *,
    event_id: int,
    actor_name: str | None,
    name: str | None,
    category_id: int | None = None,
    affected_gift_count: int = 0,
    detail: str,
) -> None:
    clean_name = (name or "").strip()
    details_json = {
        "name": clean_name,
        "relationship": clean_name,
        "affected_gift_count": affected_gift_count,
        "changed_to": "미분류",
    }
    if category_id is not None:
        details_json["category_id"] = category_id
    summary = f"관계 삭제 · {clean_name}" if clean_name else "관계 삭제"
    if affected_gift_count:
        summary = f"{summary} · {affected_gift_count}건 미분류 처리"
    record_audit(
        event_id=event_id,
        actor_name=actor_name,
        action="relationship_category_delete",
        detail=detail,
        category="relationship",
        summary=summary,
        details_json=details_json,
    )
