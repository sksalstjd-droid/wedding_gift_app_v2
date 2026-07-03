from models import Event, Gift


UNCLASSIFIED_RELATION = "미분류"


def _amount_buckets() -> list[dict]:
    return [
        {"label": "10만원 미만", "count": 0},
        {"label": "10만원대", "count": 0},
        {"label": "20만원대", "count": 0},
        {"label": "30만원대", "count": 0},
        {"label": "40만원대", "count": 0},
        {"label": "50만원 이상", "count": 0},
    ]


def _add_percent(rows: list[dict]) -> None:
    max_count = max([row["count"] for row in rows] or [0])
    for row in rows:
        row["percent"] = round(row["count"] / max_count * 100) if max_count else 0


def _relation_sort_key(relation_order: list[str] | None):
    if relation_order is None:
        return lambda row: (row["name"] == UNCLASSIFIED_RELATION, row["name"])

    relation_sort_order = {name: index for index, name in enumerate(relation_order)}
    return lambda row: (
        9999 if row["name"] == UNCLASSIFIED_RELATION else relation_sort_order.get(row["name"], 5000),
        row["name"],
    )


def build_event_stats(event: Event, *, relation_order: list[str] | None = None) -> dict:
    # Shared by input-mode summary and admin stats so both screens use the same calculation rules.
    active_gifts = Gift.query.filter(Gift.event_id == event.id, Gift.deleted_at.is_(None)).all()
    total_count = len(active_gifts)
    total_amount = sum(gift.amount for gift in active_gifts)
    total_tickets = sum(gift.meal_ticket_count for gift in active_gifts)
    average = total_amount // total_count if total_count else 0

    side_stats = []
    for side in event.ordered_sides():
        side_gifts = [gift for gift in active_gifts if gift.side == side]
        side_label = event.side_label(side)
        side_stats.append(
            {
                "label": side_label,
                "side": side_label,
                "count": len(side_gifts),
                "amount": sum(gift.amount for gift in side_gifts),
                "tickets": sum(gift.meal_ticket_count for gift in side_gifts),
            }
        )

    relation_stats_by_name = {}
    for gift in active_gifts:
        relation_name = (gift.relation or "").strip() or UNCLASSIFIED_RELATION
        relation_stats_by_name.setdefault(
            relation_name,
            {"name": relation_name, "count": 0, "amount": 0, "tickets": 0},
        )
        relation_stats_by_name[relation_name]["count"] += 1
        relation_stats_by_name[relation_name]["amount"] += gift.amount
        relation_stats_by_name[relation_name]["tickets"] += gift.meal_ticket_count
    relation_stats = sorted(relation_stats_by_name.values(), key=_relation_sort_key(relation_order))

    amount_buckets = _amount_buckets()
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
    _add_percent(amount_buckets)

    ticket_stats_by_count = {}
    for gift in active_gifts:
        ticket_stats_by_count[gift.meal_ticket_count] = ticket_stats_by_count.get(gift.meal_ticket_count, 0) + 1
    ticket_stats = [
        {"label": f"{ticket_count}장", "count": count}
        for ticket_count, count in sorted(ticket_stats_by_count.items())
    ]
    _add_percent(ticket_stats)

    return {
        "count": total_count,
        "amount": total_amount,
        "tickets": total_tickets,
        "average": average,
        "total_count": total_count,
        "total_amount": total_amount,
        "total_tickets": total_tickets,
        "average_amount": average,
        "side_stats": side_stats,
        "relation_stats": relation_stats,
        "amount_buckets": amount_buckets,
        "ticket_stats": ticket_stats,
    }
