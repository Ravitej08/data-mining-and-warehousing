from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

import duckdb
import re

from search.database import connect_postgres
from warehouse.etl import WAREHOUSE_DIR, export_star_schema


DrillLevel = Literal["university", "department", "topic", "member"]


def _sql_literal(value: Any) -> str:
    """Render a value as a safe SQL literal for DuckDB DDL statements."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _execute_parameterized_view(
    duck: duckdb.DuckDBPyConnection,
    statement: str,
    parameters: list[Any],
) -> None:
    """Execute CREATE VIEW SQL after safely inlining literals.

    DuckDB does not support prepared parameters in CREATE VIEW statements.
    This helper substitutes only SQL value placeholders, escaping strings.
    """
    parameter_iter = iter(parameters)

    def replace_placeholder(_: re.Match[str]) -> str:
        try:
            value = next(parameter_iter)
        except StopIteration as exc:
            raise ValueError("Not enough SQL parameters for view statement") from exc
        return _sql_literal(value)

    rendered = re.sub(r"\?", replace_placeholder, statement)
    try:
        next(parameter_iter)
    except StopIteration:
        duck.execute(rendered)
        return
    raise ValueError("Too many SQL parameters for view statement")


def _ensure_warehouse(warehouse_dir: Path | None = None) -> Path:
    target = warehouse_dir or WAREHOUSE_DIR
    required = target / "fact_activity.parquet"
    if not required.is_file():
        export_star_schema(output_dir=target)
    return target


def _register_views(duck: duckdb.DuckDBPyConnection, warehouse_dir: Path) -> None:
    tables = (
        "dim_departments",
        "dim_programmes",
        "dim_users",
        "dim_topics",
        "dim_research_items",
        "dim_date",
        "fact_activity",
        "fact_saves",
        "fact_posts",
        "fact_comments",
        "bridge_item_topics",
        "bridge_post_topics",
        "bridge_post_items",
        "bridge_user_interests",
        "fact_collaborations",
    )
    for table in tables:
        path = str((warehouse_dir / f"{table}.parquet").resolve()).replace("'", "''")
        duck.execute(f"CREATE OR REPLACE VIEW {table} AS SELECT * FROM read_parquet('{path}')")


def _filter_clauses(
    start_date: date | None,
    end_date: date | None,
    department_id: str | None,
    topic_id: str | None,
    user_id: str | None,
    source: str | None,
) -> dict[str, Any]:
    return {
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "department_id": department_id or None,
        "topic_id": topic_id or None,
        "user_id": user_id or None,
        "source": source or None,
    }


def _to_records(cursor: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        record: dict[str, Any] = {}
        for col, val in zip(columns, row, strict=True):
            if isinstance(val, (datetime, date)):
                record[col] = val.isoformat()
            else:
                record[col] = val
        result.append(record)
    return result


def get_institutional_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    department_id: str | None = None,
    topic_id: str | None = None,
    user_id: str | None = None,
    source: str | None = None,
    warehouse_dir: Path | None = None,
) -> dict[str, Any]:
    wdir = _ensure_warehouse(warehouse_dir)
    s_date = start_date.isoformat() if start_date else None
    e_date = end_date.isoformat() if end_date else None
    dept = department_id or None
    topic = topic_id or None
    member = user_id or None
    src = source or None

    with duckdb.connect(database=":memory:") as duck:
        _register_views(duck, wdir)

        # Filtered users set
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_users AS
            SELECT u.*
            FROM dim_users u
            WHERE u.is_active = true
              AND (? IS NULL OR u.department_id = ?)
              AND (? IS NULL OR u.user_id = ?)
              AND (? IS NULL OR EXISTS (
                  SELECT 1 FROM bridge_user_interests bui
                  WHERE bui.user_id = u.user_id AND bui.topic_id = ?
              ))
            """, [dept, dept, member, member, topic, topic])

        # Filtered items set
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_items AS
            SELECT ri.*
            FROM dim_research_items ri
            WHERE (? IS NULL OR ri.primary_source = ? OR strpos(ri.sources_csv, ?) > 0)
              AND (? IS NULL OR EXISTS (
                  SELECT 1 FROM bridge_item_topics bit
                  WHERE bit.item_id = ri.item_id AND bit.topic_id = ?
              ))
            """, [src, src, src or "", topic, topic])

        # Filtered activity events
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_activity AS
            SELECT fa.*
            FROM fact_activity fa
            WHERE (? IS NULL OR fa.activity_date >= CAST(? AS DATE))
              AND (? IS NULL OR fa.activity_date <= CAST(? AS DATE))
              AND (? IS NULL OR fa.department_id = ?)
              AND (? IS NULL OR fa.user_id = ?)
              AND (? IS NULL OR (
                  EXISTS (SELECT 1 FROM bridge_item_topics bit WHERE bit.item_id = fa.item_id AND bit.topic_id = ?)
                  OR EXISTS (SELECT 1 FROM bridge_post_topics bpt WHERE bpt.post_id = fa.post_id AND bpt.topic_id = ?)
                  OR EXISTS (SELECT 1 FROM bridge_user_interests bui WHERE bui.user_id = fa.user_id AND bui.topic_id = ?)
              ))
              AND (? IS NULL OR fa.item_id IS NULL OR EXISTS (
                  SELECT 1 FROM filtered_items fi WHERE fi.item_id = fa.item_id
              ))
            """, [
                s_date, s_date, e_date, e_date, dept, dept, member, member,
                topic, topic, topic, topic, src,
            ])

        # Filtered saves
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_saves AS
            SELECT fs.*
            FROM fact_saves fs
            JOIN filtered_items fi ON fi.item_id = fs.item_id
            WHERE (? IS NULL OR fs.saved_date >= CAST(? AS DATE))
              AND (? IS NULL OR fs.saved_date <= CAST(? AS DATE))
              AND (? IS NULL OR fs.department_id = ?)
              AND (? IS NULL OR fs.user_id = ?)
            """, [s_date, s_date, e_date, e_date, dept, dept, member, member])

        # Filtered posts
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_posts AS
            SELECT fp.*
            FROM fact_posts fp
            WHERE (? IS NULL OR fp.post_date >= CAST(? AS DATE))
              AND (? IS NULL OR fp.post_date <= CAST(? AS DATE))
              AND (? IS NULL OR fp.department_id = ?)
              AND (? IS NULL OR fp.author_id = ?)
              AND (? IS NULL OR EXISTS (
                  SELECT 1 FROM bridge_post_topics bpt WHERE bpt.post_id = fp.post_id AND bpt.topic_id = ?
              ))
              AND (? IS NULL OR EXISTS (
                  SELECT 1
                  FROM bridge_post_items bpi
                  JOIN filtered_items fi ON fi.item_id = bpi.item_id
                  WHERE bpi.post_id = fp.post_id
              ))
            """, [s_date, s_date, e_date, e_date, dept, dept, member, member, topic, topic, src])

        # Filtered comments
        _execute_parameterized_view(duck, """
            CREATE OR REPLACE TEMP VIEW filtered_comments AS
            SELECT fc.*
            FROM fact_comments fc
            JOIN filtered_posts fp ON fp.post_id = fc.post_id
            WHERE (? IS NULL OR fc.comment_date >= CAST(? AS DATE))
              AND (? IS NULL OR fc.comment_date <= CAST(? AS DATE))
            """, [s_date, s_date, e_date, e_date])

        overview_row = duck.execute(
            """
            SELECT
                (SELECT count(*)::int FROM filtered_users) AS total_members,
                (SELECT count(*)::int FROM filtered_items) AS total_papers,
                (SELECT count(*)::int FROM filtered_items WHERE NOT is_synthetic) AS real_papers,
                (SELECT count(*)::int FROM filtered_saves) AS total_saved_papers,
                (SELECT count(*)::int FROM filtered_posts) AS total_posts,
                (SELECT count(*)::int FROM filtered_comments) AS total_comments,
                (SELECT count(*)::int FROM filtered_activity WHERE event_type = 'search') AS total_searches,
                (SELECT count(*)::int FROM filtered_activity WHERE event_type = 'view') AS total_views
            """
        ).fetchone()

        overview = {
            "total_members": overview_row[0],
            "total_papers": overview_row[1],
            "real_papers": overview_row[2],
            "total_saved_papers": overview_row[3],
            "total_posts": overview_row[4],
            "total_comments": overview_row[5],
            "total_discussions": overview_row[4] + overview_row[5],
            "total_searches": overview_row[6],
            "total_views": overview_row[7],
        }

        members_by_department = _to_records(
            duck.execute(
                """
                SELECT d.department_id,
                       d.department_name,
                       d.code,
                       d.is_active,
                       count(u.user_id)::int AS member_count,
                       count(u.user_id) FILTER (WHERE u.role = 'faculty')::int AS faculty_count,
                       count(u.user_id) FILTER (WHERE u.role = 'researcher')::int AS researcher_count,
                       count(u.user_id) FILTER (WHERE u.role = 'student')::int AS student_count
                FROM dim_departments d
                LEFT JOIN filtered_users u ON u.department_id = d.department_id
                GROUP BY d.department_id, d.department_name, d.code, d.is_active
                ORDER BY member_count DESC, d.department_name
                """
            )
        )

        engagement_over_time = _to_records(
            duck.execute(
                """
                WITH monthly AS (
                    SELECT strftime(activity_date, '%Y-%m') AS month,
                           count(*) FILTER (WHERE event_type = 'search')::int AS searches,
                           count(*) FILTER (WHERE event_type = 'view')::int AS views,
                           count(*) FILTER (WHERE event_type = 'save')::int AS saves,
                           0::int AS posts,
                           0::int AS comments
                    FROM filtered_activity
                    GROUP BY 1
                    UNION ALL
                    SELECT strftime(post_date, '%Y-%m') AS month,
                           0, 0, 0, count(*)::int AS posts, 0
                    FROM filtered_posts
                    GROUP BY 1
                    UNION ALL
                    SELECT strftime(comment_date, '%Y-%m') AS month,
                           0, 0, 0, 0, count(*)::int AS comments
                    FROM filtered_comments
                    GROUP BY 1
                )
                SELECT month,
                       sum(searches)::int AS searches,
                       sum(views)::int AS views,
                       sum(saves)::int AS saves,
                       sum(posts)::int AS posts,
                       sum(comments)::int AS comments,
                       sum(searches + views + saves + posts + comments)::int AS total
                FROM monthly
                GROUP BY month
                ORDER BY month
                """
            )
        )

        activity_by_department = _to_records(
            duck.execute(
                """
                SELECT d.department_id,
                       d.department_name,
                       d.code,
                       coalesce(u.members, 0)::int AS members,
                       coalesce(s.saves, 0)::int AS saves,
                       coalesce(p.posts, 0)::int AS posts,
                       coalesce(c.comments, 0)::int AS comments,
                       coalesce(a.searches, 0)::int AS searches,
                       coalesce(a.views, 0)::int AS views,
                       (coalesce(s.saves, 0) + coalesce(p.posts, 0) + coalesce(c.comments, 0)
                        + coalesce(a.searches, 0) + coalesce(a.views, 0))::int AS total_activity
                FROM dim_departments d
                LEFT JOIN (SELECT department_id, count(*)::int AS members FROM filtered_users GROUP BY 1) u
                  ON u.department_id = d.department_id
                LEFT JOIN (SELECT department_id, count(*)::int AS saves FROM filtered_saves GROUP BY 1) s
                  ON s.department_id = d.department_id
                LEFT JOIN (SELECT department_id, count(*)::int AS posts FROM filtered_posts GROUP BY 1) p
                  ON p.department_id = d.department_id
                LEFT JOIN (SELECT department_id, count(*)::int AS comments FROM filtered_comments GROUP BY 1) c
                  ON c.department_id = d.department_id
                LEFT JOIN (
                    SELECT department_id,
                           count(*) FILTER (WHERE event_type = 'search')::int AS searches,
                           count(*) FILTER (WHERE event_type = 'view')::int AS views
                    FROM filtered_activity
                    GROUP BY 1
                ) a ON a.department_id = d.department_id
                WHERE d.is_active OR coalesce(u.members, 0) > 0
                ORDER BY total_activity DESC, d.department_name
                """
            )
        )

        topics_by_department_over_time = _to_records(
            duck.execute(
                """
                WITH dept_topic_month AS (
                    SELECT d.department_name,
                           t.topic_name,
                           strftime(fp.post_date, '%Y-%m') AS month,
                           count(*)::int AS actions
                    FROM filtered_posts fp
                    JOIN dim_departments d ON d.department_id = fp.department_id
                    JOIN bridge_post_topics bpt ON bpt.post_id = fp.post_id
                    JOIN dim_topics t ON t.topic_id = bpt.topic_id
                    GROUP BY 1, 2, 3
                    UNION ALL
                    SELECT d.department_name,
                           t.topic_name,
                           strftime(fs.saved_date, '%Y-%m') AS month,
                           count(*)::int AS actions
                    FROM filtered_saves fs
                    JOIN dim_departments d ON d.department_id = fs.department_id
                    JOIN bridge_item_topics bit ON bit.item_id = fs.item_id
                    JOIN dim_topics t ON t.topic_id = bit.topic_id
                    GROUP BY 1, 2, 3
                )
                SELECT department_name,
                       topic_name,
                       month,
                       sum(actions)::int AS activity_count
                FROM dept_topic_month
                GROUP BY 1, 2, 3
                ORDER BY month DESC, activity_count DESC
                LIMIT 40
                """
            )
        )

        cross_department_collaboration = _to_records(
            duck.execute(
                """
                SELECT d1.department_name AS source_department,
                       d2.department_name AS target_department,
                       count(*)::int AS edge_count,
                       round(sum(fc.weight), 3) AS total_weight
                FROM fact_collaborations fc
                JOIN dim_departments d1 ON d1.department_id = fc.source_department_id
                JOIN dim_departments d2 ON d2.department_id = fc.target_department_id
                WHERE fc.source_department_id IS NOT NULL
                  AND fc.target_department_id IS NOT NULL
                  AND fc.source_department_id <> fc.target_department_id
                  AND (? IS NULL OR fc.source_department_id = ? OR fc.target_department_id = ?)
                  AND (? IS NULL OR fc.source_user_id = ? OR fc.target_user_id = ?)
                  AND (? IS NULL OR EXISTS (
                      SELECT 1 FROM bridge_user_interests bui
                      WHERE bui.topic_id = ?
                        AND bui.user_id IN (fc.source_user_id, fc.target_user_id)
                  ))
                GROUP BY 1, 2
                ORDER BY total_weight DESC, edge_count DESC
                LIMIT 20
                """,
                [dept, dept, dept, member, member, member, topic, topic],
            )
        )

        most_saved_papers = _to_records(
            duck.execute(
                """
                SELECT fi.item_id,
                       fi.title,
                       fi.primary_source,
                       fi.publication_year,
                       fi.citation_count,
                       fi.is_synthetic,
                       count(fs.saved_item_id)::int AS filtered_save_count,
                       fi.save_count AS total_save_count
                FROM filtered_items fi
                JOIN filtered_saves fs ON fs.item_id = fi.item_id
                GROUP BY fi.item_id, fi.title, fi.primary_source, fi.publication_year,
                         fi.citation_count, fi.is_synthetic, fi.save_count
                ORDER BY filtered_save_count DESC, fi.citation_count DESC, fi.title
                LIMIT 10
                """
            )
        )

        most_discussed_papers = _to_records(
            duck.execute(
                """
                SELECT fi.item_id,
                       fi.title,
                       fi.primary_source,
                       fi.publication_year,
                       fi.is_synthetic,
                       count(DISTINCT fp.post_id)::int AS post_count,
                       coalesce(sum(fp.comment_count), 0)::int AS comment_count,
                       coalesce(sum(fp.upvote_count), 0)::int AS upvote_count
                FROM filtered_items fi
                JOIN bridge_post_items bpi ON bpi.item_id = fi.item_id
                JOIN filtered_posts fp ON fp.post_id = bpi.post_id
                GROUP BY fi.item_id, fi.title, fi.primary_source, fi.publication_year, fi.is_synthetic
                ORDER BY post_count DESC, comment_count DESC, fi.title
                LIMIT 10
                """
            )
        )

        most_popular_topics = _to_records(
            duck.execute(
                """
                WITH topic_counts AS (
                    SELECT bit.topic_id, count(*)::int AS papers, 0::int AS saves, 0::int AS posts
                    FROM bridge_item_topics bit
                    JOIN filtered_items fi ON fi.item_id = bit.item_id
                    GROUP BY 1
                    UNION ALL
                    SELECT bit.topic_id, 0, count(*)::int AS saves, 0
                    FROM filtered_saves fs
                    JOIN bridge_item_topics bit ON bit.item_id = fs.item_id
                    GROUP BY 1
                    UNION ALL
                    SELECT bpt.topic_id, 0, 0, count(*)::int AS posts
                    FROM filtered_posts fp
                    JOIN bridge_post_topics bpt ON bpt.post_id = fp.post_id
                    GROUP BY 1
                )
                SELECT t.topic_id,
                       t.topic_name,
                       sum(tc.papers)::int AS paper_count,
                       sum(tc.saves)::int AS save_count,
                       sum(tc.posts)::int AS post_count,
                       sum(tc.saves + tc.posts)::int AS engagement_count
                FROM topic_counts tc
                JOIN dim_topics t ON t.topic_id = tc.topic_id
                GROUP BY t.topic_id, t.topic_name
                ORDER BY engagement_count DESC, paper_count DESC, t.topic_name
                LIMIT 15
                """
            )
        )

        publication_trends = _to_records(
            duck.execute(
                """
                SELECT publication_year AS year,
                       primary_source AS source,
                       count(*)::int AS paper_count
                FROM filtered_items
                WHERE publication_year IS NOT NULL AND publication_year >= 2015
                GROUP BY 1, 2
                ORDER BY year, source
                """
            )
        )

        filter_options = {
            "departments": _to_records(
                duck.execute(
                    "SELECT department_id, department_name, code, is_active FROM dim_departments ORDER BY department_name"
                )
            ),
            "topics": _to_records(
                duck.execute(
                    """
                    SELECT t.topic_id, t.topic_name
                    FROM dim_topics t
                    WHERE EXISTS (SELECT 1 FROM bridge_item_topics bit WHERE bit.topic_id = t.topic_id)
                       OR EXISTS (SELECT 1 FROM bridge_user_interests bui WHERE bui.topic_id = t.topic_id)
                       OR EXISTS (SELECT 1 FROM bridge_post_topics bpt WHERE bpt.topic_id = t.topic_id)
                    ORDER BY t.topic_name
                    LIMIT 100
                    """
                )
            ),
            "members": _to_records(
                duck.execute(
                    "SELECT user_id, full_name, role, department_id FROM dim_users WHERE is_active = true ORDER BY full_name"
                )
            ),
            "sources": _to_records(
                duck.execute(
                    "SELECT DISTINCT primary_source AS source FROM dim_research_items ORDER BY source"
                )
            ),
        }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "engine": "DuckDB over Parquet (star schema)",
        "filters": _filter_clauses(start_date, end_date, department_id, topic_id, user_id, source),
        "overview": overview,
        "members_by_department": members_by_department,
        "engagement_over_time": engagement_over_time,
        "activity_by_department": activity_by_department,
        "topics_by_department_over_time": topics_by_department_over_time,
        "cross_department_collaboration": cross_department_collaboration,
        "most_saved_papers": most_saved_papers,
        "most_discussed_papers": most_discussed_papers,
        "most_popular_topics": most_popular_topics,
        "publication_trends": publication_trends,
        "filter_options": filter_options,
    }


def get_analytics_drilldown(
    level: DrillLevel = "university",
    department_id: str | None = None,
    topic_id: str | None = None,
    user_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    source: str | None = None,
    warehouse_dir: Path | None = None,
) -> dict[str, Any]:
    wdir = _ensure_warehouse(warehouse_dir)
    s_date = start_date.isoformat() if start_date else None
    e_date = end_date.isoformat() if end_date else None
    src = source or None

    with duckdb.connect(database=":memory:") as duck:
        _register_views(duck, wdir)

        if level == "university":
            rows = _to_records(
                duck.execute(
                    """
                    SELECT d.department_id,
                           d.department_name,
                           d.code,
                           d.is_active,
                           (SELECT count(*)::int FROM dim_users u WHERE u.department_id = d.department_id AND u.is_active) AS members,
                           (SELECT count(*)::int FROM fact_saves fs
                            WHERE fs.department_id = d.department_id
                              AND (? IS NULL OR fs.saved_date >= CAST(? AS DATE))
                              AND (? IS NULL OR fs.saved_date <= CAST(? AS DATE))) AS saves,
                           (SELECT count(*)::int FROM fact_posts fp
                            WHERE fp.department_id = d.department_id
                              AND (? IS NULL OR fp.post_date >= CAST(? AS DATE))
                              AND (? IS NULL OR fp.post_date <= CAST(? AS DATE))) AS posts,
                           (SELECT count(*)::int FROM fact_activity fa
                            WHERE fa.department_id = d.department_id
                              AND (? IS NULL OR fa.activity_date >= CAST(? AS DATE))
                              AND (? IS NULL OR fa.activity_date <= CAST(? AS DATE))) AS events
                    FROM dim_departments d
                    ORDER BY events DESC, members DESC, d.department_name
                    """,
                    [s_date, s_date, e_date, e_date, s_date, s_date, e_date, e_date, s_date, s_date, e_date, e_date],
                )
            )
            return {"level": "university", "items": rows}

        if level == "department":
            if not department_id:
                return {"level": "department", "department": None, "items": []}
            dept_info = _to_records(
                duck.execute(
                    "SELECT department_id, department_name, code FROM dim_departments WHERE department_id = ?",
                    [department_id],
                )
            )
            rows = _to_records(
                duck.execute(
                    """
                    WITH topic_stats AS (
                        SELECT bui.topic_id, count(DISTINCT bui.user_id)::int AS interested_members, 0::int AS saves, 0::int AS posts
                        FROM bridge_user_interests bui
                        JOIN dim_users u ON u.user_id = bui.user_id AND u.department_id = ?
                        GROUP BY 1
                        UNION ALL
                        SELECT bit.topic_id, 0, count(*)::int AS saves, 0
                        FROM fact_saves fs
                        JOIN bridge_item_topics bit ON bit.item_id = fs.item_id
                        WHERE fs.department_id = ?
                          AND (? IS NULL OR fs.saved_date >= CAST(? AS DATE))
                          AND (? IS NULL OR fs.saved_date <= CAST(? AS DATE))
                        GROUP BY 1
                        UNION ALL
                        SELECT bpt.topic_id, 0, 0, count(*)::int AS posts
                        FROM fact_posts fp
                        JOIN bridge_post_topics bpt ON bpt.post_id = fp.post_id
                        WHERE fp.department_id = ?
                          AND (? IS NULL OR fp.post_date >= CAST(? AS DATE))
                          AND (? IS NULL OR fp.post_date <= CAST(? AS DATE))
                        GROUP BY 1
                    )
                    SELECT t.topic_id,
                           t.topic_name,
                           t.parent_topic_name,
                           sum(ts.interested_members)::int AS interested_members,
                           sum(ts.saves)::int AS saves,
                           sum(ts.posts)::int AS posts,
                           sum(ts.saves + ts.posts + ts.interested_members)::int AS engagement_score
                    FROM topic_stats ts
                    JOIN dim_topics t ON t.topic_id = ts.topic_id
                    GROUP BY t.topic_id, t.topic_name, t.parent_topic_name
                    ORDER BY engagement_score DESC, t.topic_name
                    LIMIT 30
                    """,
                    [department_id, department_id, s_date, s_date, e_date, e_date, department_id, s_date, s_date, e_date, e_date],
                )
            )
            return {
                "level": "department",
                "department": dept_info[0] if dept_info else None,
                "items": rows,
            }

        if level == "topic":
            if not topic_id:
                return {"level": "topic", "topic": None, "members": [], "papers": []}
            topic_info = _to_records(
                duck.execute(
                    "SELECT topic_id, topic_name, parent_topic_name FROM dim_topics WHERE topic_id = ?",
                    [topic_id],
                )
            )
            members = _to_records(
                duck.execute(
                    """
                    SELECT u.user_id,
                           u.full_name,
                           u.role,
                           d.department_name,
                           (SELECT count(*)::int FROM fact_saves fs
                            WHERE fs.user_id = u.user_id
                              AND EXISTS (SELECT 1 FROM bridge_item_topics bit WHERE bit.item_id = fs.item_id AND bit.topic_id = ?)
                           ) AS topic_saves,
                           (SELECT count(*)::int FROM fact_posts fp
                            WHERE fp.author_id = u.user_id
                              AND EXISTS (SELECT 1 FROM bridge_post_topics bpt WHERE bpt.post_id = fp.post_id AND bpt.topic_id = ?)
                           ) AS topic_posts
                    FROM dim_users u
                    LEFT JOIN dim_departments d ON d.department_id = u.department_id
                    WHERE u.is_active
                      AND (? IS NULL OR u.department_id = ?)
                      AND (
                          EXISTS (SELECT 1 FROM bridge_user_interests bui WHERE bui.user_id = u.user_id AND bui.topic_id = ?)
                          OR EXISTS (SELECT 1 FROM fact_saves fs JOIN bridge_item_topics bit ON bit.item_id = fs.item_id
                                     WHERE fs.user_id = u.user_id AND bit.topic_id = ?)
                          OR EXISTS (SELECT 1 FROM fact_posts fp JOIN bridge_post_topics bpt ON bpt.post_id = fp.post_id
                                     WHERE fp.author_id = u.user_id AND bpt.topic_id = ?)
                      )
                    ORDER BY (topic_saves + topic_posts) DESC, u.full_name
                    LIMIT 30
                    """,
                    [topic_id, topic_id, department_id, department_id, topic_id, topic_id, topic_id],
                )
            )
            papers = _to_records(
                duck.execute(
                    """
                    SELECT ri.item_id, ri.title, ri.primary_source, ri.publication_year, ri.save_count, ri.discussion_count
                    FROM dim_research_items ri
                    JOIN bridge_item_topics bit ON bit.item_id = ri.item_id AND bit.topic_id = ?
                    WHERE (? IS NULL OR ri.primary_source = ? OR strpos(ri.sources_csv, ?) > 0)
                    ORDER BY ri.save_count DESC, ri.citation_count DESC, ri.title
                    LIMIT 15
                    """,
                    [topic_id, src, src, src or ""],
                )
            )
            return {
                "level": "topic",
                "topic": topic_info[0] if topic_info else None,
                "members": members,
                "papers": papers,
            }

        # level == "member"
        if not user_id:
            return {"level": "member", "member": None, "topics": [], "recent_saves": [], "recent_posts": []}
        member_info = _to_records(
            duck.execute(
                """
                SELECT u.user_id, u.full_name, u.role, d.department_name, p.programme_name,
                       (SELECT count(*)::int FROM fact_saves fs WHERE fs.user_id = u.user_id) AS total_saves,
                       (SELECT count(*)::int FROM fact_posts fp WHERE fp.author_id = u.user_id) AS total_posts,
                       (SELECT count(*)::int FROM fact_comments fc WHERE fc.author_id = u.user_id) AS total_comments,
                       (SELECT count(*)::int FROM fact_activity fa WHERE fa.user_id = u.user_id AND fa.event_type = 'search') AS total_searches,
                       (SELECT count(*)::int FROM fact_activity fa WHERE fa.user_id = u.user_id AND fa.event_type = 'view') AS total_views
                FROM dim_users u
                LEFT JOIN dim_departments d ON d.department_id = u.department_id
                LEFT JOIN dim_programmes p ON p.programme_id = u.programme_id
                WHERE u.user_id = ?
                """,
                [user_id],
            )
        )
        topics = _to_records(
            duck.execute(
                """
                SELECT t.topic_id, t.topic_name
                FROM bridge_user_interests bui
                JOIN dim_topics t ON t.topic_id = bui.topic_id
                WHERE bui.user_id = ?
                ORDER BY t.topic_name
                """,
                [user_id],
            )
        )
        recent_saves = _to_records(
            duck.execute(
                """
                SELECT ri.item_id, ri.title, ri.primary_source, fs.saved_at
                FROM fact_saves fs
                JOIN dim_research_items ri ON ri.item_id = fs.item_id
                WHERE fs.user_id = ?
                ORDER BY fs.saved_at DESC
                LIMIT 10
                """,
                [user_id],
            )
        )
        recent_posts = _to_records(
            duck.execute(
                """
                SELECT fp.post_id, fp.created_at, fp.comment_count, fp.upvote_count
                FROM fact_posts fp
                WHERE fp.author_id = ?
                ORDER BY fp.created_at DESC
                LIMIT 10
                """,
                [user_id],
            )
        )
        return {
            "level": "member",
            "member": member_info[0] if member_info else None,
            "topics": topics,
            "recent_saves": recent_saves,
            "recent_posts": recent_posts,
        }


def reconcile_warehouse_with_postgres(warehouse_dir: Path | None = None) -> dict[str, Any]:
    wdir = _ensure_warehouse(warehouse_dir)
    pg_counts: dict[str, int] = {}
    with connect_postgres() as conn:
        pg_counts["users"] = int(conn.execute("SELECT count(*) FROM users").fetchone()[0])
        pg_counts["research_items"] = int(
            conn.execute("SELECT count(*) FROM research_items WHERE merged_into_item_id IS NULL").fetchone()[0]
        )
        pg_counts["saved_items"] = int(conn.execute("SELECT count(*) FROM saved_items").fetchone()[0])
        pg_counts["posts"] = int(conn.execute("SELECT count(*) FROM posts WHERE NOT is_deleted").fetchone()[0])
        pg_counts["comments"] = int(
            conn.execute(
                "SELECT count(*) FROM comments c JOIN posts p ON p.post_id = c.post_id WHERE NOT c.is_deleted AND NOT p.is_deleted"
            ).fetchone()[0]
        )
        pg_counts["activity_events"] = int(conn.execute("SELECT count(*) FROM activity_events").fetchone()[0])

    duck_counts: dict[str, int] = {}
    with duckdb.connect(database=":memory:") as duck:
        _register_views(duck, wdir)
        duck_counts["users"] = int(duck.execute("SELECT count(*) FROM dim_users").fetchone()[0])
        duck_counts["research_items"] = int(duck.execute("SELECT count(*) FROM dim_research_items").fetchone()[0])
        duck_counts["saved_items"] = int(duck.execute("SELECT count(*) FROM fact_saves").fetchone()[0])
        duck_counts["posts"] = int(duck.execute("SELECT count(*) FROM fact_posts").fetchone()[0])
        duck_counts["comments"] = int(duck.execute("SELECT count(*) FROM fact_comments").fetchone()[0])
        duck_counts["activity_events"] = int(duck.execute("SELECT count(*) FROM fact_activity").fetchone()[0])

    checks = []
    all_match = True
    for key in pg_counts:
        matched = pg_counts[key] == duck_counts[key]
        if not matched:
            all_match = False
        checks.append(
            {
                "entity": key,
                "postgres_count": pg_counts[key],
                "duckdb_parquet_count": duck_counts[key],
                "matched": matched,
            }
        )
    return {
        "reconciled": all_match,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
