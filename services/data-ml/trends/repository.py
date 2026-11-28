from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Literal

from psycopg.rows import dict_row

from search.database import connect_postgres
from .calculations import (
    MINIMUM_BASELINE_ACTIVITY,
    MINIMUM_TOPIC_ACTIVITY,
    SPIKE_GROWTH_THRESHOLD_PERCENT,
    calculate_activity_series,
    calculate_topic_trends,
    detect_abnormal_activity,
)


TrendPeriod = Literal["7d", "30d", "90d"]
_PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}

_TOPIC_ACTIVITY_SQL = """
WITH bounds AS (
    SELECT %s::timestamptz AS previous_start,
           %s::timestamptz AS current_start,
           %s::timestamptz AS window_end
),
activity_rows AS (
    SELECT e.occurred_at AS activity_at,
           t.topic_id,
           t.name AS topic_name,
           CASE e.event_type
               WHEN 'search' THEN 'searches'
               WHEN 'view' THEN 'views'
               ELSE 'clicks'
           END AS activity_type
    FROM activity_events e
    LEFT JOIN users u ON u.user_id = e.user_id
    JOIN topics t ON (
        (
            e.event_type = 'search'
            AND (' ' || regexp_replace(lower(coalesce(e.search_query, '')), '[^[:alnum:]]+', ' ', 'g') || ' ')
                LIKE ('%% ' || regexp_replace(lower(t.normalized_name), '[^[:alnum:]]+', ' ', 'g') || ' %%')
        )
        OR (
            e.event_type IN ('view', 'click')
            AND EXISTS (
                SELECT 1
                FROM item_topics it
                WHERE it.item_id = e.target_item_id
                  AND it.topic_id = t.topic_id
            )
        )
    )
    CROSS JOIN bounds b
    WHERE e.event_type IN ('search', 'view', 'click')
      AND e.occurred_at >= b.previous_start
      AND e.occurred_at < b.window_end
      AND NOT coalesce(u.is_synthetic, false)
      AND coalesce(e.metadata->>'fixture', '') <> 'synthetic-v1'

    UNION ALL

    SELECT s.saved_at, t.topic_id, t.name, 'saves'
    FROM saved_items s
    JOIN users u ON u.user_id = s.user_id AND NOT u.is_synthetic
    JOIN item_topics it ON it.item_id = s.item_id
    JOIN topics t ON t.topic_id = it.topic_id
    CROSS JOIN bounds b
    WHERE s.saved_at >= b.previous_start AND s.saved_at < b.window_end

    UNION ALL

    SELECT p.created_at, t.topic_id, t.name, 'discussions'
    FROM posts p
    JOIN users u ON u.user_id = p.author_id AND NOT u.is_synthetic
    JOIN post_topics pt ON pt.post_id = p.post_id
    JOIN topics t ON t.topic_id = pt.topic_id
    CROSS JOIN bounds b
    WHERE NOT p.is_deleted
      AND p.created_at >= b.previous_start
      AND p.created_at < b.window_end

    UNION ALL

    SELECT c.created_at, t.topic_id, t.name, 'discussions'
    FROM comments c
    JOIN users u ON u.user_id = c.author_id AND NOT u.is_synthetic
    JOIN posts p ON p.post_id = c.post_id AND NOT p.is_deleted
    JOIN post_topics pt ON pt.post_id = p.post_id
    JOIN topics t ON t.topic_id = pt.topic_id
    CROSS JOIN bounds b
    WHERE NOT c.is_deleted
      AND c.created_at >= b.previous_start
      AND c.created_at < b.window_end
)
SELECT topic_id::text AS topic_id,
       topic_name,
       CASE WHEN activity_at >= b.current_start THEN 'current' ELSE 'previous' END AS period,
       activity_type,
       count(*)::int AS activity_count
FROM activity_rows
CROSS JOIN bounds b
GROUP BY topic_id, topic_name, period, activity_type
"""

_DAILY_ACTIVITY_SQL = """
WITH bounds AS (
    SELECT %s::timestamptz AS current_start,
           %s::timestamptz AS window_end
),
activity_rows AS (
    SELECT e.occurred_at AS activity_at,
           CASE e.event_type
               WHEN 'search' THEN 'searches'
               WHEN 'view' THEN 'views'
               ELSE 'clicks'
           END AS activity_type
    FROM activity_events e
    LEFT JOIN users u ON u.user_id = e.user_id
    CROSS JOIN bounds b
    WHERE e.event_type IN ('search', 'view', 'click')
      AND e.occurred_at >= b.current_start
      AND e.occurred_at < b.window_end
      AND NOT coalesce(u.is_synthetic, false)
      AND coalesce(e.metadata->>'fixture', '') <> 'synthetic-v1'

    UNION ALL

    SELECT s.saved_at, 'saves'
    FROM saved_items s
    JOIN users u ON u.user_id = s.user_id AND NOT u.is_synthetic
    CROSS JOIN bounds b
    WHERE s.saved_at >= b.current_start AND s.saved_at < b.window_end

    UNION ALL

    SELECT p.created_at, 'discussions'
    FROM posts p
    JOIN users u ON u.user_id = p.author_id AND NOT u.is_synthetic
    CROSS JOIN bounds b
    WHERE NOT p.is_deleted
      AND p.created_at >= b.current_start
      AND p.created_at < b.window_end

    UNION ALL

    SELECT c.created_at, 'discussions'
    FROM comments c
    JOIN users u ON u.user_id = c.author_id AND NOT u.is_synthetic
    JOIN posts p ON p.post_id = c.post_id AND NOT p.is_deleted
    CROSS JOIN bounds b
    WHERE NOT c.is_deleted
      AND c.created_at >= b.current_start
      AND c.created_at < b.window_end
)
SELECT (activity_at AT TIME ZONE 'UTC')::date AS activity_date,
       activity_type,
       count(*)::int AS activity_count
FROM activity_rows
GROUP BY activity_date, activity_type
ORDER BY activity_date
"""

_DETECTED_FLAGS_SQL = """
WITH bounds AS (
    SELECT %s::timestamptz AS current_start,
           %s::timestamptz AS window_end
),
repeated_searches AS (
    SELECT 'acct-' || left(md5(e.user_id::text), 16) AS account_ref,
           'repeated_search' AS detector_name,
           (e.occurred_at AT TIME ZONE 'UTC')::date::text AS observed_date,
           count(*)::int AS event_count
    FROM activity_events e
    JOIN users u ON u.user_id = e.user_id AND NOT u.is_synthetic
    CROSS JOIN bounds b
    WHERE e.event_type = 'search'
      AND nullif(trim(e.search_query), '') IS NOT NULL
      AND coalesce(e.metadata->>'fixture', '') <> 'synthetic-v1'
      AND e.occurred_at >= b.current_start
      AND e.occurred_at < b.window_end
    GROUP BY e.user_id,
             (e.occurred_at AT TIME ZONE 'UTC')::date,
             lower(regexp_replace(trim(e.search_query), '\\s+', ' ', 'g'))
    HAVING count(*) >= 2
),
repeated_posts AS (
    SELECT 'acct-' || left(md5(p.author_id::text), 16) AS account_ref,
           'repetitive_post' AS detector_name,
           (p.created_at AT TIME ZONE 'UTC')::date::text AS observed_date,
           count(*)::int AS event_count
    FROM posts p
    JOIN users u ON u.user_id = p.author_id AND NOT u.is_synthetic
    CROSS JOIN bounds b
    WHERE NOT p.is_deleted
      AND length(trim(p.content)) >= 20
      AND p.created_at >= b.current_start
      AND p.created_at < b.window_end
    GROUP BY p.author_id,
             (p.created_at AT TIME ZONE 'UTC')::date,
             lower(regexp_replace(trim(p.content), '\\s+', ' ', 'g'))
    HAVING count(*) >= 2
)
SELECT * FROM repeated_searches
UNION ALL
SELECT * FROM repeated_posts
ORDER BY observed_date DESC, detector_name
"""

_STORED_FLAGS_SQL = """
SELECT f.flag_id::text AS flag_id,
       'acct-' || left(md5(f.user_id::text), 16) AS account_ref,
       f.detector_name,
       f.anomaly_score::float8 AS anomaly_score,
       f.reason,
       f.status,
       f.created_at::text AS created_at
FROM activity_flags f
JOIN users u ON u.user_id = f.user_id AND NOT u.is_synthetic
WHERE f.detector_name <> 'synthetic_ground_truth_v1'
  AND f.created_at >= %s
  AND f.created_at < %s
ORDER BY f.created_at DESC
LIMIT 100
"""


def _period_bounds(
    period: TrendPeriod,
    now: datetime | None = None,
) -> tuple[int, datetime, datetime, datetime, datetime]:
    if period not in _PERIOD_DAYS:
        raise ValueError(f"Unsupported trend period: {period}")
    days = _PERIOD_DAYS[period]
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    today = current_time.astimezone(timezone.utc).date()
    current_start = datetime.combine(
        today - timedelta(days=days - 1),
        time.min,
        tzinfo=timezone.utc,
    )
    previous_start = current_start - timedelta(days=days)
    window_end = current_time.astimezone(timezone.utc)
    return days, previous_start, current_start, window_end, window_end


def get_trends(period: TrendPeriod) -> dict:
    with connect_postgres() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT now()")
            database_now = cursor.fetchone()[0]
        days, previous_start, current_start, window_end, generated_at = _period_bounds(
            period,
            database_now,
        )
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(_TOPIC_ACTIVITY_SQL, (previous_start, current_start, window_end))
            topic_rows = cursor.fetchall()
            cursor.execute(_DAILY_ACTIVITY_SQL, (current_start, window_end))
            daily_rows = cursor.fetchall()

    topics = calculate_topic_trends(topic_rows)
    series = calculate_activity_series(daily_rows, days, current_start.date() + timedelta(days=days - 1))
    return {
        "period": period,
        "period_days": days,
        "window_start": current_start.isoformat(),
        "window_end": window_end.isoformat(),
        "generated_at": generated_at.isoformat(),
        "minimum_reliable_activity": MINIMUM_TOPIC_ACTIVITY,
        "minimum_baseline_activity": MINIMUM_BASELINE_ACTIVITY,
        "spike_growth_threshold_percent": SPIKE_GROWTH_THRESHOLD_PERCENT,
        "topics": topics,
        "activity_series": series,
        "has_activity": bool(topics or series),
    }


def get_monitoring(period: TrendPeriod) -> dict:
    with connect_postgres() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT now()")
            database_now = cursor.fetchone()[0]
        days, _, current_start, window_end, generated_at = _period_bounds(
            period,
            database_now,
        )
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(_DETECTED_FLAGS_SQL, (current_start, window_end))
            detected_rows = cursor.fetchall()
            cursor.execute(_STORED_FLAGS_SQL, (current_start, window_end))
            stored_flags = cursor.fetchall()
            cursor.execute(
                """
                SELECT a.alert_id::text AS alert_id,
                       a.topic_id::text AS topic_id,
                       t.name AS topic_name,
                       a.alert_type,
                       a.severity,
                       a.title,
                       a.description,
                       a.status,
                       a.created_at::text AS created_at
                FROM monitoring_alerts a
                LEFT JOIN topics t ON t.topic_id = a.topic_id
                ORDER BY a.created_at DESC
                LIMIT 50
                """
            )
            alerts = cursor.fetchall()

    return {
        "period": period,
        "period_days": days,
        "generated_at": generated_at.isoformat(),
        "detector_policy": {
            "repeated_searches_per_utc_day": 20,
            "identical_posts_per_utc_day": 3,
            "automatic_action": "none",
        },
        "detected_flags": detect_abnormal_activity(detected_rows),
        "stored_flags": stored_flags,
        "alerts": alerts,
    }


def resolve_activity_flag(flag_id: str, status: Literal["confirmed", "dismissed", "open"], reviewer_id: str) -> dict | None:
    with connect_postgres() as conn, conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            UPDATE activity_flags
            SET status = %s,
                reviewed_by = %s::uuid,
                reviewed_at = now()
            WHERE flag_id = %s::uuid
            RETURNING flag_id::text AS flag_id, status, reviewed_at::text AS reviewed_at
            """,
            (status, reviewer_id, flag_id),
        )
        row = cursor.fetchone()
        conn.commit()
        return row


def resolve_monitoring_alert(alert_id: str, status: Literal["open", "acknowledged", "resolved"]) -> dict | None:
    with connect_postgres() as conn, conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            UPDATE monitoring_alerts
            SET status = %s,
                resolved_at = CASE WHEN %s = 'resolved' THEN now() ELSE resolved_at END
            WHERE alert_id = %s::uuid
            RETURNING alert_id::text AS alert_id, status, resolved_at::text AS resolved_at
            """,
            (status, status, alert_id),
        )
        row = cursor.fetchone()
        conn.commit()
        return row
