from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Iterable, Mapping


ACTIVITY_TYPES = ("searches", "saves", "discussions", "views", "clicks")
MINIMUM_TOPIC_ACTIVITY = 10
MINIMUM_BASELINE_ACTIVITY = 10
SPIKE_GROWTH_THRESHOLD_PERCENT = 100.0
MINIMUM_REPEATED_SEARCHES = 20
MINIMUM_REPEATED_POSTS = 3


def calculate_topic_trends(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    topics: dict[str, dict[str, Any]] = {}
    for row in rows:
        topic_id = str(row["topic_id"])
        topic = topics.setdefault(
            topic_id,
            {
                "topic_id": topic_id,
                "topic_name": str(row["topic_name"]),
                "current": defaultdict(int),
                "previous": defaultdict(int),
            },
        )
        period = str(row["period"])
        activity_type = str(row["activity_type"])
        if period not in ("current", "previous") or activity_type not in ACTIVITY_TYPES:
            continue
        topic[period][activity_type] += int(row["activity_count"])

    results = []
    for topic in topics.values():
        current_counts = {kind: topic["current"][kind] for kind in ACTIVITY_TYPES}
        previous_counts = {kind: topic["previous"][kind] for kind in ACTIVITY_TYPES}
        current_total = sum(current_counts.values())
        previous_total = sum(previous_counts.values())
        if current_total == 0:
            continue

        growth_percent = None
        if (
            current_total >= MINIMUM_TOPIC_ACTIVITY
            and previous_total >= MINIMUM_BASELINE_ACTIVITY
        ):
            growth_percent = round(
                ((current_total - previous_total) / previous_total) * 100,
                1,
            )

        results.append(
            {
                "topic_id": topic["topic_id"],
                "topic_name": topic["topic_name"],
                "activity_count": current_total,
                "previous_activity_count": previous_total,
                "activity_counts": current_counts,
                "previous_activity_counts": previous_counts,
                "growth_percent": growth_percent,
                "is_sudden_increase": (
                    growth_percent is not None
                    and growth_percent >= SPIKE_GROWTH_THRESHOLD_PERCENT
                ),
            }
        )

    return sorted(results, key=lambda topic: (-topic["activity_count"], topic["topic_name"].casefold()))


def calculate_activity_series(
    rows: Iterable[Mapping[str, Any]],
    period_days: int,
    today: date,
) -> list[dict[str, Any]]:
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        day = row["activity_date"]
        if isinstance(day, date):
            day_key = day.isoformat()
        else:
            day_key = date.fromisoformat(str(day)).isoformat()
        activity_type = str(row["activity_type"])
        if activity_type in ACTIVITY_TYPES:
            by_day[day_key][activity_type] += int(row["activity_count"])

    if not any(sum(counts.values()) for counts in by_day.values()):
        return []

    first_day = today - timedelta(days=period_days - 1)
    series = []
    for offset in range(period_days):
        day = (first_day + timedelta(days=offset)).isoformat()
        counts = {kind: by_day[day][kind] for kind in ACTIVITY_TYPES}
        series.append(
            {
                "date": day,
                **counts,
                "total": sum(counts.values()),
            }
        )
    return series


def detect_abnormal_activity(
    rows: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    thresholds = {
        "repeated_search": MINIMUM_REPEATED_SEARCHES,
        "repetitive_post": MINIMUM_REPEATED_POSTS,
    }
    explanations = {
        "repeated_search": (
            "The same search text was submitted at least "
            f"{MINIMUM_REPEATED_SEARCHES} times by one account in a UTC day."
        ),
        "repetitive_post": (
            "Identical non-deleted post text was published at least "
            f"{MINIMUM_REPEATED_POSTS} times by one account in a UTC day."
        ),
    }
    flags = []
    for row in rows:
        detector_name = str(row["detector_name"])
        threshold = thresholds.get(detector_name)
        if threshold is None:
            continue
        event_count = int(row["event_count"])
        if event_count < threshold:
            continue
        flags.append(
            {
                "account_ref": str(row["account_ref"]),
                "detector_name": detector_name,
                "event_count": event_count,
                "observed_date": str(row["observed_date"]),
                "reason": explanations[detector_name],
                "automatic_action": "none",
            }
        )

    return sorted(
        flags,
        key=lambda flag: (flag["observed_date"], flag["detector_name"], flag["account_ref"]),
        reverse=True,
    )
