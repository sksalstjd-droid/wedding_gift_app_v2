"""Audit log helpers.

Future structured audit fields such as category, summary, or details_json should
be assembled in this service layer while preserving blueprint call sites.
"""

from models import log_action


SYSTEM_ADMIN = "system_admin"


def record_audit(
    *,
    event_id: int | None,
    action: str,
    actor_type: str = "inputter",
    actor_name: str | None = None,
    gift_id: int | None = None,
    detail: str | None = None,
) -> None:
    log_action(
        event_id=event_id,
        gift_id=gift_id,
        actor_type=actor_type,
        actor_name=actor_name,
        action=action,
        detail=detail,
    )


def record_event_created(*, event_id: int, event_code: str) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_create",
        detail=f"event_code={event_code}",
    )


def record_event_updated(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_update",
    )


def record_event_pin_changed(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_pin_update",
        detail="입력 PIN 변경",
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
    )


def record_event_unarchived(*, event_id: int) -> None:
    record_audit(
        event_id=event_id,
        actor_type=SYSTEM_ADMIN,
        actor_name=SYSTEM_ADMIN,
        action="event_unarchive",
    )


def record_gift_created(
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
        action="gift_create",
        detail=detail,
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
    )


def record_gift_deleted(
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
        action="gift_delete",
        detail=detail,
    )


def record_event_reset(*, event_id: int, actor_name: str | None, detail: str) -> None:
    record_audit(
        event_id=event_id,
        actor_name=actor_name,
        action="event_reset",
        detail=detail,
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
    )
