"""Create a development-only audit log demo event.

Usage:
    python scripts/seed_audit_log_demo.py
    python scripts/seed_audit_log_demo.py --reset-demo
    python scripts/seed_audit_log_demo.py --reset-demo --large-demo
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
from services.relations import ensure_default_relationship_categories, save_relationship_category  # noqa: E402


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
    parser.add_argument(
        "--large-demo",
        action="store_true",
        help="Add a larger, wedding-like audit log dataset for filter/search testing.",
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
    ensure_default_relationship_categories(event)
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

    save_relationship_category(event, "동호회")
    category_club = save_relationship_category(event, "모임")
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
    category_club.is_active = False
    category_club.deleted_at = utc_now()
    category_club.deleted_by_name = INPUTTER_NAME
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


LARGE_LAST_NAMES = [
    "김",
    "이",
    "박",
    "최",
    "정",
    "한",
    "오",
    "강",
    "윤",
    "임",
    "장",
    "서",
    "신",
    "유",
    "문",
]
LARGE_FIRST_NAMES = [
    "민준",
    "서연",
    "지훈",
    "하윤",
    "도윤",
    "지우",
    "현우",
    "서준",
    "채원",
    "도현",
    "예린",
    "준호",
    "수빈",
    "가온",
    "시우",
]
LARGE_AMOUNTS = [50000, 100000, 150000, 200000, 300000, 500000, 1000000]
LARGE_RELATIONS = ["가족", "친척", "친구", "직장", "지인", "동호회", "기타"]


def large_created_at(day_counters: dict[int, int], days_ago: int):
    index = day_counters.get(days_ago, 0)
    day_counters[days_ago] = index + 1
    return utc_now() - timedelta(days=days_ago, hours=12) + timedelta(minutes=index * 3)


def large_name(index: int) -> str:
    last = LARGE_LAST_NAMES[index % len(LARGE_LAST_NAMES)]
    first = LARGE_FIRST_NAMES[(index * 7) % len(LARGE_FIRST_NAMES)]
    return f"{last}{first}"


def seed_large_demo_data(event: Event) -> None:
    day_counters: dict[int, int] = {}
    gifts: list[Gift] = []
    envelope_counters = {"a": 100, "b": 100}
    create_distribution = [(2, 20), (1, 50), (0, 80)]
    delete_indexes = [5, 32, 73, 118, 141]

    for days_ago, count in create_distribution:
        for _ in range(count):
            index = len(gifts)
            side = "a" if index % 2 == 0 else "b"
            envelope_counters[side] += 1
            gift = Gift(
                event_id=event.id,
                side=side,
                envelope_no=envelope_counters[side],
                name=large_name(index),
                amount=LARGE_AMOUNTS[index % len(LARGE_AMOUNTS)],
                meal_ticket_count=index % 4,
                relation=LARGE_RELATIONS[index % len(LARGE_RELATIONS)],
                memo="대량 테스트 메모" if index % 17 == 0 or index in delete_indexes[:2] else None,
                created_by_name=INPUTTER_NAME,
                created_at=large_created_at(day_counters, days_ago),
            )
            db.session.add(gift)
            db.session.flush()
            gifts.append(gift)
            record_gift_created(event=event, gift=gift, actor_name=INPUTTER_NAME)
            set_latest_log_time(event, "gift_create", large_created_at(day_counters, days_ago))

    update_plan = [(0, 8), (1, 5), (2, 2)]
    update_indexes = [6, 13, 20, 27, 34, 41, 48, 55, 70, 83, 96, 109, 122, 135, 148]
    update_cursor = 0
    for days_ago, count in update_plan:
        for _ in range(count):
            gift = gifts[update_indexes[update_cursor]]
            update_cursor += 1
            before_gift = gift_update_values(gift)
            if update_cursor % 2 == 0:
                gift.amount = LARGE_AMOUNTS[(update_cursor + 2) % len(LARGE_AMOUNTS)]
            if update_cursor % 3 == 0:
                gift.meal_ticket_count = (gift.meal_ticket_count + 1) % 4
            if update_cursor % 4 == 0:
                gift.relation = LARGE_RELATIONS[(update_cursor + 3) % len(LARGE_RELATIONS)]
            if update_cursor % 5 == 0:
                gift.memo = "수정된 메모"
            if update_cursor % 6 == 0:
                gift.name = f"{gift.name}수정"
            if update_cursor % 7 == 0:
                old_side = gift.side
                gift.side = "b" if gift.side == "a" else "a"
                envelope_counters[gift.side] += 1
                gift.envelope_no = envelope_counters[gift.side]
                if old_side == gift.side:
                    gift.envelope_no += 1
            if gift_update_values(gift) == before_gift:
                gift.amount = gift.amount + 50000
            gift.updated_by_name = INPUTTER_NAME
            gift.updated_at = large_created_at(day_counters, days_ago)
            gift_changes = build_gift_update_changes(before_gift, gift_update_values(gift), event)
            record_gift_updated(event=event, gift=gift, actor_name=INPUTTER_NAME, changes=gift_changes)
            set_latest_log_time(event, "gift_update", large_created_at(day_counters, days_ago))

    delete_plan = [(0, 2), (1, 2), (2, 1)]
    delete_cursor = 0
    for days_ago, count in delete_plan:
        for _ in range(count):
            gift = gifts[delete_indexes[delete_cursor]]
            delete_cursor += 1
            record_gift_deleted(event=event, gift=gift, actor_name=INPUTTER_NAME)
            gift.deleted_at = large_created_at(day_counters, days_ago)
            gift.deleted_by_name = INPUTTER_NAME
            set_latest_log_time(event, "gift_delete", large_created_at(day_counters, days_ago))

    category_meeting = save_relationship_category(event, "동아리")
    db.session.flush()
    meeting_name = category_meeting.name
    meeting_id = category_meeting.id
    category_meeting.is_active = False
    category_meeting.deleted_at = utc_now()
    category_meeting.deleted_by_name = INPUTTER_NAME
    record_relationship_category_deleted(
        event_id=event.id,
        actor_name=INPUTTER_NAME,
        name=meeting_name,
        category_id=meeting_id,
        detail=meeting_name,
    )
    set_latest_log_time(event, "relationship_category_delete", large_created_at(day_counters, 1))


def print_summary(event: Event, deleted_demo_count: int, *, large_demo: bool) -> None:
    logs = AuditLog.query.filter_by(event_id=event.id).all()
    action_counts = Counter(log.action for log in logs)
    print("Created audit log demo event:")
    if deleted_demo_count:
        print(f"- reset_demo_deleted_events: {deleted_demo_count}")
    print(f"- event_name: {event.event_name}")
    print(f"- event_code: {event.event_code}")
    print(f"- admin_url: /admin/events/{event.id}?tab=logs")
    print(f"- large_demo: {str(large_demo).lower()}")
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
            if args.large_demo:
                seed_large_demo_data(event)
            db.session.commit()
            print_summary(event, deleted_demo_count, large_demo=args.large_demo)
        except Exception:
            db.session.rollback()
            raise


if __name__ == "__main__":
    main()
