"""Create a development-only audit log demo event.

Usage:
    python scripts/seed_audit_log_demo.py
    python scripts/seed_audit_log_demo.py --reset-demo
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import AuditLog, Event, Gift, RelationshipCategory, utc_now  # noqa: E402
from services.audit import (  # noqa: E402
    build_event_update_changes,
    build_gift_update_changes,
    event_update_values,
    gift_update_values,
    record_event_archived,
    record_event_created,
    record_event_pin_changed,
    record_event_reset,
    record_event_unarchived,
    record_event_updated,
    record_gift_created,
    record_gift_deleted,
    record_gift_updated,
    record_relationship_category_deleted,
)
from services.security import hash_secret  # noqa: E402


DEMO_EVENT_NAME = "로그테스트_활동기록"
DEMO_EVENT_NAME_UPDATED = f"{DEMO_EVENT_NAME}_수정"
DEMO_CODE_BASE = "audit-log-demo"
INPUTTER_NAME = "민성"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed audit log demo data for local development.")
    parser.add_argument(
        "--reset-demo",
        action="store_true",
        help="Delete only audit-log demo events before recreating demo data.",
    )
    return parser.parse_args()


def demo_events_query():
    return Event.query.filter(
        (Event.event_name.like(f"{DEMO_EVENT_NAME}%"))
        | (Event.event_code.like(f"{DEMO_CODE_BASE}%"))
        | (Event.event_code.like("auditdemo%"))
    )


def delete_demo_events() -> int:
    events = demo_events_query().all()
    for event in events:
        AuditLog.query.filter_by(event_id=event.id).delete(synchronize_session=False)
        Gift.query.filter_by(event_id=event.id).delete(synchronize_session=False)
        RelationshipCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
        db.session.delete(event)
    return len(events)


def next_demo_event_code() -> str:
    if not Event.query.filter_by(event_code=DEMO_CODE_BASE).first():
        return DEMO_CODE_BASE

    for index in range(1, 10):
        candidate = f"{DEMO_CODE_BASE}-{index}"
        if not Event.query.filter_by(event_code=candidate).first():
            return candidate

    while True:
        candidate = f"auditdemo{uuid4().hex[:7]}"
        if not Event.query.filter_by(event_code=candidate).first():
            return candidate


def latest_log(event: Event, action: str) -> AuditLog:
    db.session.flush()
    log = (
        AuditLog.query.filter_by(event_id=event.id, action=action)
        .order_by(AuditLog.id.desc())
        .first()
    )
    if log is None:
        raise RuntimeError(f"Could not find generated audit log: {action}")
    return log


def set_latest_log_time(event: Event, action: str, created_at) -> None:
    latest_log(event, action).created_at = created_at


def add_legacy_log(*, event: Event, action: str, detail: str, created_at) -> None:
    db.session.add(
        AuditLog(
            event_id=event.id,
            actor_type="inputter",
            actor_name=INPUTTER_NAME,
            action=action,
            detail=detail,
            summary=None,
            details_json=None,
            created_at=created_at,
        )
    )


def create_demo_event() -> Event:
    event = Event(
        event_code=next_demo_event_code(),
        event_name=DEMO_EVENT_NAME,
        groom_name="민수",
        bride_name="지은",
        side_a_label="신부측",
        side_b_label="신랑측",
        side_order="bride_first",
        input_pin_hash=hash_secret("1111"),
    )
    db.session.add(event)
    db.session.flush()
    return event


def seed_demo_data() -> Event:
    base_time = utc_now() - timedelta(minutes=20)
    step = 0

    def stamp():
        nonlocal step
        value = base_time + timedelta(minutes=step)
        step += 1
        return value

    event = create_demo_event()

    record_event_created(event=event)
    set_latest_log_time(event, "event_create", stamp())

    before_event = event_update_values(event)
    event.event_name = DEMO_EVENT_NAME_UPDATED
    event.groom_name = "민성"
    event.side_order = "groom_first"
    event.updated_at = utc_now()
    event_changes = build_event_update_changes(before_event, event_update_values(event))
    record_event_updated(event=event, changes=event_changes)
    set_latest_log_time(event, "event_update", stamp())

    record_event_pin_changed(event_id=event.id)
    set_latest_log_time(event, "event_pin_update", stamp())

    record_event_archived(event_id=event.id, source="admin")
    set_latest_log_time(event, "event_archive", stamp())

    record_event_unarchived(event_id=event.id)
    set_latest_log_time(event, "event_unarchive", stamp())

    gift_bride = Gift(
        event_id=event.id,
        side="a",
        envelope_no=1,
        name="김입력",
        amount=100000,
        meal_ticket_count=1,
        relation="가족",
        created_by_name=INPUTTER_NAME,
    )
    gift_groom = Gift(
        event_id=event.id,
        side="b",
        envelope_no=1,
        name="박입력",
        amount=200000,
        meal_ticket_count=2,
        relation="친구",
        created_by_name=INPUTTER_NAME,
    )
    db.session.add_all([gift_bride, gift_groom])
    db.session.flush()

    record_gift_created(event=event, gift=gift_bride, actor_name=INPUTTER_NAME)
    set_latest_log_time(event, "gift_create", stamp())

    record_gift_created(event=event, gift=gift_groom, actor_name=INPUTTER_NAME)
    set_latest_log_time(event, "gift_create", stamp())

    gift_update = Gift(
        event_id=event.id,
        side="a",
        envelope_no=2,
        name="이수정",
        amount=100000,
        meal_ticket_count=1,
        relation=None,
        memo=None,
        created_by_name=INPUTTER_NAME,
    )
    db.session.add(gift_update)
    db.session.flush()
    before_gift = gift_update_values(gift_update)
    gift_update.amount = 200000
    gift_update.meal_ticket_count = 2
    gift_update.relation = "친구"
    gift_update.memo = "메모 있음"
    gift_update.updated_by_name = INPUTTER_NAME
    gift_update.updated_at = utc_now()
    gift_changes = build_gift_update_changes(before_gift, gift_update_values(gift_update), event)
    record_gift_updated(event=event, gift=gift_update, actor_name=INPUTTER_NAME, changes=gift_changes)
    set_latest_log_time(event, "gift_update", stamp())

    gift_delete = Gift(
        event_id=event.id,
        side="b",
        envelope_no=2,
        name="최삭제",
        amount=50000,
        meal_ticket_count=1,
        relation="직장",
        created_by_name=INPUTTER_NAME,
    )
    db.session.add(gift_delete)
    db.session.flush()
    record_gift_deleted(event=event, gift=gift_delete, actor_name=INPUTTER_NAME)
    gift_delete.deleted_at = utc_now()
    gift_delete.deleted_by_name = INPUTTER_NAME
    set_latest_log_time(event, "gift_delete", stamp())

    category_family = RelationshipCategory(event_id=event.id, name="가족", sort_order=1)
    category_club = RelationshipCategory(event_id=event.id, name="동호회", sort_order=2)
    db.session.add_all([category_family, category_club])
    db.session.flush()

    record_event_reset(
        event_id=event.id,
        actor_name=INPUTTER_NAME,
        deleted_gifts_count=3,
        cleared_relationship_categories=True,
        relationship_category_count=2,
        detail="soft_deleted_gifts=3; cleared_relationship_categories=true",
    )
    set_latest_log_time(event, "event_reset", stamp())

    club_name = category_club.name
    club_id = category_club.id
    db.session.delete(category_club)
    record_relationship_category_deleted(
        event_id=event.id,
        actor_name=INPUTTER_NAME,
        name=club_name,
        category_id=club_id,
        detail=club_name,
    )
    set_latest_log_time(event, "relationship_category_delete", stamp())

    add_legacy_log(
        event=event,
        action="gift_create",
        detail="a #99 과거로그",
        created_at=stamp(),
    )
    add_legacy_log(
        event=event,
        action="event_update",
        detail="이벤트 설정 수정(과거 형식)",
        created_at=stamp(),
    )

    return event


def print_summary(event: Event, deleted_demo_count: int) -> None:
    logs = AuditLog.query.filter_by(event_id=event.id).all()
    action_counts = Counter(log.action for log in logs)
    print("Created audit log demo event:")
    if deleted_demo_count:
        print(f"- reset_demo_deleted_events: {deleted_demo_count}")
    print(f"- event_name: {event.event_name}")
    print(f"- event_code: {event.event_code}")
    print(f"- admin_url: /admin/events/{event.id}?tab=logs")
    print(f"- logs: {len(logs)}")
    print(
        "- actions: "
        + ", ".join(f"{action}={count}" for action, count in sorted(action_counts.items()))
    )


def main() -> None:
    args = parse_args()
    with app.app_context():
        try:
            deleted_demo_count = 0
            if args.reset_demo:
                deleted_demo_count = delete_demo_events()
                db.session.flush()
            event = seed_demo_data()
            db.session.commit()
            print_summary(event, deleted_demo_count)
        except Exception:
            db.session.rollback()
            raise


if __name__ == "__main__":
    main()
