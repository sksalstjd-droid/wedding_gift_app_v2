from models import Event, Gift


UNCLASSIFIED_RELATION = "미분류"


def _amount_buckets() -> list[dict]:
    return [
        {"key": "under_99k", "label": "10만원 미만", "count": 0},
        {"key": "100k_199k", "label": "10만원대", "count": 0},
        {"key": "200k_299k", "label": "20만원대", "count": 0},
        {"key": "300k_399k", "label": "30만원대", "count": 0},
        {"key": "400k_499k", "label": "40만원대", "count": 0},
        {"key": "500k_plus", "label": "50만원 이상", "count": 0},
    ]


def _amount_bucket_index(amount: int) -> int:
    if amount < 100000:
        return 0
    if amount < 200000:
        return 1
    if amount < 300000:
        return 2
    if amount < 400000:
        return 3
    if amount < 500000:
        return 4
    return 5


def _ticket_count_detail_buckets() -> list[dict]:
    return [
        {"key": "ticket_0", "label": "0장", "ticket_count": 0},
        {"key": "ticket_1", "label": "1장", "ticket_count": 1},
        {"key": "ticket_2", "label": "2장", "ticket_count": 2},
        {"key": "ticket_3_plus", "label": "3장 이상", "ticket_count": 3},
    ]


def _ticket_count_detail_index(ticket_count: int) -> int:
    if ticket_count <= 0:
        return 0
    if ticket_count == 1:
        return 1
    if ticket_count == 2:
        return 2
    return 3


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
    amount_band_details_by_key = {
        bucket["key"]: {
            "key": bucket["key"],
            "label": bucket["label"],
            "count": 0,
            "total_amount": 0,
            "percent_of_total_count": 0,
            "percent_of_total_amount": 0,
            "tickets": 0,
            "average_tickets": 0,
            "relationships": [],
            "_relationships_by_name": {},
        }
        for bucket in amount_buckets
    }
    for gift in active_gifts:
        bucket = amount_buckets[_amount_bucket_index(gift.amount)]
        bucket["count"] += 1

        detail = amount_band_details_by_key[bucket["key"]]
        detail["count"] += 1
        detail["total_amount"] += gift.amount
        detail["tickets"] += gift.meal_ticket_count
        relation_name = (gift.relation or "").strip() or UNCLASSIFIED_RELATION
        detail["_relationships_by_name"][relation_name] = detail["_relationships_by_name"].get(relation_name, 0) + 1
    _add_percent(amount_buckets)

    amount_band_details = []
    for bucket in amount_buckets:
        detail = amount_band_details_by_key[bucket["key"]]
        detail["percent_of_total_count"] = round(detail["count"] / total_count * 100, 1) if total_count else 0
        detail["percent_of_total_amount"] = round(detail["total_amount"] / total_amount * 100, 1) if total_amount else 0
        detail["average_tickets"] = round(detail["tickets"] / detail["count"], 1) if detail["count"] else 0
        detail["relationships"] = [
            {
                "label": name,
                "count": count,
                "percent": round(count / detail["count"] * 100, 1) if detail["count"] else 0,
            }
            for name, count in sorted(detail["_relationships_by_name"].items(), key=lambda item: (-item[1], item[0]))
        ]
        detail.pop("_relationships_by_name")
        amount_band_details.append(detail)

    ticket_stats_by_count = {}
    for gift in active_gifts:
        ticket_stats_by_count[gift.meal_ticket_count] = ticket_stats_by_count.get(gift.meal_ticket_count, 0) + 1
    ticket_stats = [
        {"label": f"{ticket_count}장", "count": count}
        for ticket_count, count in sorted(ticket_stats_by_count.items())
    ]
    _add_percent(ticket_stats)

    ticket_count_detail_buckets = _ticket_count_detail_buckets()
    ticket_count_details_by_key = {
        bucket["key"]: {
            **bucket,
            "count": 0,
            "total_amount": 0,
            "percent_of_total_count": 0,
            "tickets": 0,
            "relationships": [],
            "amount_bands": [],
            "_relationships_by_name": {},
            "_amount_bands_by_key": {},
        }
        for bucket in ticket_count_detail_buckets
    }
    for gift in active_gifts:
        detail_bucket = ticket_count_detail_buckets[_ticket_count_detail_index(gift.meal_ticket_count)]
        detail = ticket_count_details_by_key[detail_bucket["key"]]
        detail["count"] += 1
        detail["total_amount"] += gift.amount
        detail["tickets"] += gift.meal_ticket_count

        relation_name = (gift.relation or "").strip() or UNCLASSIFIED_RELATION
        detail["_relationships_by_name"][relation_name] = detail["_relationships_by_name"].get(relation_name, 0) + 1

        amount_bucket = amount_buckets[_amount_bucket_index(gift.amount)]
        amount_key = amount_bucket["key"]
        detail["_amount_bands_by_key"][amount_key] = detail["_amount_bands_by_key"].get(amount_key, 0) + 1

    ticket_count_details = []
    for detail_bucket in ticket_count_detail_buckets:
        detail = ticket_count_details_by_key[detail_bucket["key"]]
        detail["percent_of_total_count"] = round(detail["count"] / total_count * 100, 1) if total_count else 0
        if detail["count"]:
            detail["relationships"] = [
                {
                    "label": name,
                    "count": count,
                    "percent": round(count / detail["count"] * 100, 1),
                }
                for name, count in sorted(detail["_relationships_by_name"].items(), key=lambda item: (-item[1], item[0]))
            ]
            detail["amount_bands"] = [
                {
                    "key": bucket["key"],
                    "label": bucket["label"],
                    "count": detail["_amount_bands_by_key"].get(bucket["key"], 0),
                    "percent": round(detail["_amount_bands_by_key"].get(bucket["key"], 0) / detail["count"] * 100, 1),
                }
                for bucket in amount_buckets
                if detail["_amount_bands_by_key"].get(bucket["key"], 0)
            ]
        detail.pop("_relationships_by_name")
        detail.pop("_amount_bands_by_key")
        ticket_count_details.append(detail)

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
        "amount_band_details": amount_band_details,
        "ticket_stats": ticket_stats,
        "ticket_count_details": ticket_count_details,
    }
