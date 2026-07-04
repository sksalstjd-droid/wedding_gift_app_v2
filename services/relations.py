import re

from extensions import db
from models import Event, Gift, RelationshipCategory, utc_now


DEFAULT_RELATIONS = ["가족", "친척", "친구", "직장", "지인", "기타"]
UNCLASSIFIED_LABEL = "미분류"
MAX_RELATION_NAME_LENGTH = 7
RELATION_NAME_LENGTH_MESSAGE = f"관계명은 {MAX_RELATION_NAME_LENGTH}자 이내로 입력해 주세요."


def normalize_relation(value: str | None) -> str | None:
    # Relationship names are stored without whitespace; "미분류" is display-only, never a Gift.relation value.
    text = re.sub(r"\s+", "", (value or "").strip())
    if text == UNCLASSIFIED_LABEL:
        return None
    return text or None


def relation_compare_key(value: str | None) -> str:
    return normalize_relation(value) or ""


def relation_name_too_long(value: str | None) -> bool:
    return len(relation_compare_key(value)) > MAX_RELATION_NAME_LENGTH


def relation_display(value: str | None) -> str:
    return normalize_relation(value) or UNCLASSIFIED_LABEL


def find_relationship_category(event: Event, name: str | None) -> RelationshipCategory | None:
    compare_key = relation_compare_key(name)
    if not compare_key:
        return None
    categories = (
        RelationshipCategory.query.filter_by(event_id=event.id)
        .order_by(
            RelationshipCategory.is_active.desc(),
            RelationshipCategory.sort_order.asc(),
            RelationshipCategory.created_at.asc(),
            RelationshipCategory.id.asc(),
        )
        .all()
    )
    for category in categories:
        if relation_compare_key(category.name) == compare_key:
            return category
    return None


def _next_sort_order(event: Event) -> int:
    max_sort_order = (
        db.session.query(db.func.max(RelationshipCategory.sort_order))
        .filter(RelationshipCategory.event_id == event.id)
        .scalar()
    )
    return (max_sort_order if max_sort_order is not None else -1) + 1


def ensure_default_relationship_categories(event: Event) -> None:
    existing_names = {
        relation_compare_key(row.name)
        for row in RelationshipCategory.query.filter_by(event_id=event.id).all()
    }
    for sort_order, name in enumerate(DEFAULT_RELATIONS):
        if relation_compare_key(name) in existing_names:
            continue
        db.session.add(
            RelationshipCategory(
                event_id=event.id,
                name=name,
                sort_order=sort_order,
                is_active=True,
                is_default=True,
            )
        )


def get_active_relationship_categories(event: Event) -> list[RelationshipCategory]:
    return (
        RelationshipCategory.query.filter_by(event_id=event.id, is_active=True)
        .order_by(
            RelationshipCategory.sort_order.asc(),
            RelationshipCategory.created_at.asc(),
            RelationshipCategory.id.asc(),
        )
        .all()
    )


def get_relation_options(event: Event) -> list[str]:
    return [category.name for category in get_active_relationship_categories(event)]


def get_relation_filter_options(event: Event) -> list[dict[str, str]]:
    options = [
        {"value": "all", "label": "전체", "kind": "all"},
        {"value": "__unclassified__", "label": UNCLASSIFIED_LABEL, "kind": "unclassified"},
    ]
    options.extend(
        {"value": category.name, "label": category.name, "kind": "relation"}
        for category in get_active_relationship_categories(event)
    )
    return options


def save_relationship_category(event: Event, name: str | None, *, is_default: bool = False) -> RelationshipCategory | None:
    relation_name = normalize_relation(name)
    # "미분류" is display-only, so empty or unclassified values are not saved as relationship buttons.
    if relation_name is None:
        return None

    existing = find_relationship_category(event, relation_name)
    if existing:
        if existing.name != relation_name:
            existing.name = relation_name
        if not existing.is_active:
            existing.is_active = True
            existing.deleted_at = None
            existing.deleted_by_name = None
        if is_default:
            existing.is_default = True
        return existing

    category = RelationshipCategory(
        event_id=event.id,
        name=relation_name,
        sort_order=_next_sort_order(event),
        is_active=True,
        is_default=is_default,
    )
    db.session.add(category)
    return category


def deactivate_relationship_category(
    event: Event,
    name: str | None,
    *,
    actor_name: str | None = None,
) -> tuple[RelationshipCategory | None, int]:
    # Deleting a relationship removes the button and returns existing active gifts to the unclassified state.
    relation_name = normalize_relation(name)
    if relation_name is None:
        return None, 0

    category = RelationshipCategory.query.filter_by(
        event_id=event.id,
        name=relation_name,
        is_active=True,
    ).first()
    if category is None:
        return None, 0

    now = utc_now()
    affected_gifts = Gift.query.filter(
        Gift.event_id == event.id,
        Gift.deleted_at.is_(None),
        Gift.relation == relation_name,
    ).all()
    for gift in affected_gifts:
        gift.relation = None
        gift.updated_at = now

    category.is_active = False
    category.deleted_at = now
    category.deleted_by_name = actor_name
    return category, len(affected_gifts)


def relation_order(event: Event) -> list[str]:
    return get_relation_options(event)
