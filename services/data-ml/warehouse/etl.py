from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import psycopg
from psycopg.rows import dict_row

from scripts.ingestion.common import ROOT, build_config


WAREHOUSE_DIR = ROOT / "data" / "parquet" / "warehouse"
SYNTHETIC_PUBLISHER = "Chanakya Synthetic Fixture (not a real publication)"


def _write_parquet(path: Path, rows: list[dict[str, Any]], schema: pa.Schema | None = None) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    if rows:
        table = pa.Table.from_pylist(rows, schema=schema)
    elif schema is not None:
        table = schema.empty_table()
    else:
        raise ValueError(f"Cannot write empty Parquet table {path.name} without schema")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)
    return table.num_rows


def export_star_schema(
    db_host: str | None = None,
    minio_endpoint: str | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    config = build_config(db_host, minio_endpoint)
    target_dir = output_dir or WAREHOUSE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc)
    run_id = None

    with config.connect_postgres() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ingestion_runs (run_type, pipeline_name, source_id, status, started_at)
                VALUES ('warehouse_export', 'warehouse_star_schema', NULL, 'running', %s)
                RETURNING run_id
                """,
                (started_at,),
            )
            run_id = cur.fetchone()[0]
        conn.commit()

        try:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT department_id::text AS department_id,
                           name AS department_name,
                           code,
                           is_active
                    FROM departments
                    ORDER BY name
                    """
                )
                dim_departments = cur.fetchall()

                cur.execute(
                    """
                    SELECT programme_id::text AS programme_id,
                           department_id::text AS department_id,
                           name AS programme_name,
                           level
                    FROM programmes
                    ORDER BY name
                    """
                )
                dim_programmes = cur.fetchall()

                cur.execute(
                    """
                    SELECT u.user_id::text AS user_id,
                           u.full_name,
                           u.role,
                           u.department_id::text AS department_id,
                           u.programme_id::text AS programme_id,
                           u.is_synthetic,
                           u.is_active,
                           u.created_at
                    FROM users u
                    ORDER BY u.user_id
                    """
                )
                dim_users = cur.fetchall()

                cur.execute(
                    """
                    SELECT t.topic_id::text AS topic_id,
                           t.name AS topic_name,
                           t.normalized_name,
                           t.parent_topic_id::text AS parent_topic_id,
                           pt.name AS parent_topic_name
                    FROM topics t
                    LEFT JOIN topics pt ON pt.topic_id = t.parent_topic_id
                    ORDER BY t.name
                    """
                )
                dim_topics = cur.fetchall()

                cur.execute(
                    """
                    SELECT ri.item_id::text AS item_id,
                           ri.item_type,
                           ri.title,
                           ri.publication_date,
                           EXTRACT(YEAR FROM ri.publication_date)::int AS publication_year,
                           ri.publisher,
                           ri.journal_name,
                           ri.citation_count,
                           (ri.publisher = %s) AS is_synthetic,
                           coalesce((
                               SELECT string_agg(DISTINCT s.source_name, ', ' ORDER BY s.source_name)
                               FROM research_item_sources ris
                               JOIN ingestion_sources s ON s.source_id = ris.source_id
                               WHERE ris.item_id = ri.item_id
                           ), CASE WHEN ri.publisher = %s THEN 'Synthetic' ELSE 'Manual' END) AS sources_csv,
                           coalesce((
                               SELECT s.source_name
                               FROM research_item_sources ris
                               JOIN ingestion_sources s ON s.source_id = ris.source_id
                               WHERE ris.item_id = ri.item_id
                               ORDER BY s.source_name
                               LIMIT 1
                           ), CASE WHEN ri.publisher = %s THEN 'Synthetic' ELSE 'Manual' END) AS primary_source,
                           (SELECT count(*)::int FROM saved_items si WHERE si.item_id = ri.item_id) AS save_count,
                           (SELECT count(DISTINCT pi.post_id)::int
                            FROM post_items pi
                            JOIN posts p ON p.post_id = pi.post_id AND NOT p.is_deleted
                            WHERE pi.item_id = ri.item_id) AS discussion_count
                    FROM research_items ri
                    WHERE ri.merged_into_item_id IS NULL
                    ORDER BY ri.item_id
                    """,
                    (SYNTHETIC_PUBLISHER, SYNTHETIC_PUBLISHER, SYNTHETIC_PUBLISHER),
                )
                dim_research_items = cur.fetchall()

                cur.execute(
                    """
                    SELECT e.event_id::text AS event_id,
                           e.occurred_at,
                           (e.occurred_at AT TIME ZONE 'UTC')::date AS activity_date,
                           e.event_type,
                           e.user_id::text AS user_id,
                           u.department_id::text AS department_id,
                           e.target_item_id::text AS item_id,
                           e.target_post_id::text AS post_id,
                           e.target_user_id::text AS target_user_id,
                           e.search_query,
                           (coalesce(u.is_synthetic, false)
                            OR coalesce(e.metadata->>'fixture', '') = 'synthetic-v1') AS is_synthetic
                    FROM activity_events e
                    LEFT JOIN users u ON u.user_id = e.user_id
                    ORDER BY e.occurred_at, e.event_id
                    """
                )
                fact_activity = cur.fetchall()

                cur.execute(
                    """
                    SELECT si.saved_item_id::text AS saved_item_id,
                           si.user_id::text AS user_id,
                           u.department_id::text AS department_id,
                           si.item_id::text AS item_id,
                           si.saved_at,
                           (si.saved_at AT TIME ZONE 'UTC')::date AS saved_date,
                           u.is_synthetic
                    FROM saved_items si
                    JOIN users u ON u.user_id = si.user_id
                    ORDER BY si.saved_at, si.saved_item_id
                    """
                )
                fact_saves = cur.fetchall()

                cur.execute(
                    """
                    SELECT p.post_id::text AS post_id,
                           p.author_id::text AS author_id,
                           u.department_id::text AS department_id,
                           p.visibility,
                           p.created_at,
                           (p.created_at AT TIME ZONE 'UTC')::date AS post_date,
                           (SELECT count(*)::int FROM comments c WHERE c.post_id = p.post_id AND NOT c.is_deleted) AS comment_count,
                           (SELECT count(*)::int FROM post_votes pv WHERE pv.post_id = p.post_id) AS upvote_count,
                           u.is_synthetic
                    FROM posts p
                    JOIN users u ON u.user_id = p.author_id
                    WHERE NOT p.is_deleted
                    ORDER BY p.created_at, p.post_id
                    """
                )
                fact_posts = cur.fetchall()

                cur.execute(
                    """
                    SELECT c.comment_id::text AS comment_id,
                           c.post_id::text AS post_id,
                           c.author_id::text AS author_id,
                           u.department_id::text AS department_id,
                           c.created_at,
                           (c.created_at AT TIME ZONE 'UTC')::date AS comment_date,
                           u.is_synthetic
                    FROM comments c
                    JOIN users u ON u.user_id = c.author_id
                    JOIN posts p ON p.post_id = c.post_id AND NOT p.is_deleted
                    WHERE NOT c.is_deleted
                    ORDER BY c.created_at, c.comment_id
                    """
                )
                fact_comments = cur.fetchall()

                cur.execute(
                    """
                    SELECT it.item_id::text AS item_id,
                           it.topic_id::text AS topic_id,
                           it.assignment_method
                    FROM item_topics it
                    JOIN research_items ri ON ri.item_id = it.item_id AND ri.merged_into_item_id IS NULL
                    ORDER BY it.item_id, it.topic_id
                    """
                )
                bridge_item_topics = cur.fetchall()

                cur.execute(
                    """
                    SELECT pt.post_id::text AS post_id,
                           pt.topic_id::text AS topic_id
                    FROM post_topics pt
                    JOIN posts p ON p.post_id = pt.post_id AND NOT p.is_deleted
                    ORDER BY pt.post_id, pt.topic_id
                    """
                )
                bridge_post_topics = cur.fetchall()

                cur.execute(
                    """
                    SELECT pi.post_id::text AS post_id,
                           pi.item_id::text AS item_id
                    FROM post_items pi
                    JOIN posts p ON p.post_id = pi.post_id AND NOT p.is_deleted
                    ORDER BY pi.post_id, pi.item_id
                    """
                )
                bridge_post_items = cur.fetchall()

                cur.execute(
                    """
                    SELECT user_id::text AS user_id,
                           topic_id::text AS topic_id
                    FROM user_interests
                    ORDER BY user_id, topic_id
                    """
                )
                bridge_user_interests = cur.fetchall()

                cur.execute(
                    """
                    SELECT ge.snapshot_label,
                           ge.source_user_id::text AS source_user_id,
                           ge.target_user_id::text AS target_user_id,
                           su.department_id::text AS source_department_id,
                           tu.department_id::text AS target_department_id,
                           ge.relationship_type,
                           ge.weight::float8 AS weight,
                           ge.evidence_count
                    FROM graph_edges ge
                    JOIN users su ON su.user_id = ge.source_user_id
                    JOIN users tu ON tu.user_id = ge.target_user_id
                    ORDER BY ge.snapshot_label, ge.source_user_id, ge.target_user_id
                    """
                )
                fact_collaborations = cur.fetchall()

            all_dates = sorted(
                {
                    *(row["activity_date"] for row in fact_activity if row["activity_date"] is not None),
                    *(row["saved_date"] for row in fact_saves if row["saved_date"] is not None),
                    *(row["post_date"] for row in fact_posts if row["post_date"] is not None),
                    *(row["comment_date"] for row in fact_comments if row["comment_date"] is not None),
                }
            )
            dim_date = [
                {
                    "date_key": d,
                    "year": d.year,
                    "month": d.month,
                    "quarter": (d.month - 1) // 3 + 1,
                    "iso_week": d.strftime("%G-W%V"),
                    "month_key": d.strftime("%Y-%m"),
                }
                for d in all_dates
            ]

            schemas = {
                "dim_departments": pa.schema([
                    ("department_id", pa.string()),
                    ("department_name", pa.string()),
                    ("code", pa.string()),
                    ("is_active", pa.bool_()),
                ]),
                "dim_programmes": pa.schema([
                    ("programme_id", pa.string()),
                    ("department_id", pa.string()),
                    ("programme_name", pa.string()),
                    ("level", pa.string()),
                ]),
                "dim_users": pa.schema([
                    ("user_id", pa.string()),
                    ("full_name", pa.string()),
                    ("role", pa.string()),
                    ("department_id", pa.string()),
                    ("programme_id", pa.string()),
                    ("is_synthetic", pa.bool_()),
                    ("is_active", pa.bool_()),
                    ("created_at", pa.timestamp("us", tz="UTC")),
                ]),
                "dim_topics": pa.schema([
                    ("topic_id", pa.string()),
                    ("topic_name", pa.string()),
                    ("normalized_name", pa.string()),
                    ("parent_topic_id", pa.string()),
                    ("parent_topic_name", pa.string()),
                ]),
                "dim_research_items": pa.schema([
                    ("item_id", pa.string()),
                    ("item_type", pa.string()),
                    ("title", pa.string()),
                    ("publication_date", pa.date32()),
                    ("publication_year", pa.int32()),
                    ("publisher", pa.string()),
                    ("journal_name", pa.string()),
                    ("citation_count", pa.int32()),
                    ("is_synthetic", pa.bool_()),
                    ("sources_csv", pa.string()),
                    ("primary_source", pa.string()),
                    ("save_count", pa.int32()),
                    ("discussion_count", pa.int32()),
                ]),
                "dim_date": pa.schema([
                    ("date_key", pa.date32()),
                    ("year", pa.int32()),
                    ("month", pa.int32()),
                    ("quarter", pa.int32()),
                    ("iso_week", pa.string()),
                    ("month_key", pa.string()),
                ]),
                "fact_activity": pa.schema([
                    ("event_id", pa.string()),
                    ("occurred_at", pa.timestamp("us", tz="UTC")),
                    ("activity_date", pa.date32()),
                    ("event_type", pa.string()),
                    ("user_id", pa.string()),
                    ("department_id", pa.string()),
                    ("item_id", pa.string()),
                    ("post_id", pa.string()),
                    ("target_user_id", pa.string()),
                    ("search_query", pa.string()),
                    ("is_synthetic", pa.bool_()),
                ]),
                "fact_saves": pa.schema([
                    ("saved_item_id", pa.string()),
                    ("user_id", pa.string()),
                    ("department_id", pa.string()),
                    ("item_id", pa.string()),
                    ("saved_at", pa.timestamp("us", tz="UTC")),
                    ("saved_date", pa.date32()),
                    ("is_synthetic", pa.bool_()),
                ]),
                "fact_posts": pa.schema([
                    ("post_id", pa.string()),
                    ("author_id", pa.string()),
                    ("department_id", pa.string()),
                    ("visibility", pa.string()),
                    ("created_at", pa.timestamp("us", tz="UTC")),
                    ("post_date", pa.date32()),
                    ("comment_count", pa.int32()),
                    ("upvote_count", pa.int32()),
                    ("is_synthetic", pa.bool_()),
                ]),
                "fact_comments": pa.schema([
                    ("comment_id", pa.string()),
                    ("post_id", pa.string()),
                    ("author_id", pa.string()),
                    ("department_id", pa.string()),
                    ("created_at", pa.timestamp("us", tz="UTC")),
                    ("comment_date", pa.date32()),
                    ("is_synthetic", pa.bool_()),
                ]),
                "bridge_item_topics": pa.schema([
                    ("item_id", pa.string()),
                    ("topic_id", pa.string()),
                    ("assignment_method", pa.string()),
                ]),
                "bridge_post_topics": pa.schema([
                    ("post_id", pa.string()),
                    ("topic_id", pa.string()),
                ]),
                "bridge_post_items": pa.schema([
                    ("post_id", pa.string()),
                    ("item_id", pa.string()),
                ]),
                "bridge_user_interests": pa.schema([
                    ("user_id", pa.string()),
                    ("topic_id", pa.string()),
                ]),
                "fact_collaborations": pa.schema([
                    ("snapshot_label", pa.string()),
                    ("source_user_id", pa.string()),
                    ("target_user_id", pa.string()),
                    ("source_department_id", pa.string()),
                    ("target_department_id", pa.string()),
                    ("relationship_type", pa.string()),
                    ("weight", pa.float64()),
                    ("evidence_count", pa.int32()),
                ]),
            }

            datasets = {
                "dim_departments": dim_departments,
                "dim_programmes": dim_programmes,
                "dim_users": dim_users,
                "dim_topics": dim_topics,
                "dim_research_items": dim_research_items,
                "dim_date": dim_date,
                "fact_activity": fact_activity,
                "fact_saves": fact_saves,
                "fact_posts": fact_posts,
                "fact_comments": fact_comments,
                "bridge_item_topics": bridge_item_topics,
                "bridge_post_topics": bridge_post_topics,
                "bridge_post_items": bridge_post_items,
                "bridge_user_interests": bridge_user_interests,
                "fact_collaborations": fact_collaborations,
            }

            row_counts: dict[str, int] = {}
            for name, rows in datasets.items():
                row_counts[name] = _write_parquet(
                    target_dir / f"{name}.parquet", rows, schemas[name]
                )

            duckdb_counts: dict[str, int] = {}
            with duckdb.connect(database=":memory:") as duck:
                for name in datasets:
                    parquet_file = target_dir / f"{name}.parquet"
                    duckdb_counts[name] = int(
                        duck.execute("SELECT count(*) FROM read_parquet(?)", [str(parquet_file)]).fetchone()[0]
                    )
                    if duckdb_counts[name] != row_counts[name]:
                        raise RuntimeError(
                            f"DuckDB row count mismatch for {name}: wrote {row_counts[name]}, read {duckdb_counts[name]}"
                        )

            total_rows = sum(row_counts.values())
            completed_at = datetime.now(timezone.utc)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ingestion_runs
                    SET status='success', completed_at=%s,
                        records_fetched=%s, records_inserted=%s,
                        watermark=%s, error_message=NULL
                    WHERE run_id=%s
                    """,
                    (completed_at, total_rows, total_rows, completed_at.isoformat(), run_id),
                )
            conn.commit()
            return {
                "run_id": str(run_id),
                "warehouse_dir": str(target_dir),
                "tables": row_counts,
                "duckdb_validated": duckdb_counts,
                "exported_at": completed_at.isoformat(),
            }
        except Exception as exc:
            if run_id is not None:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE ingestion_runs
                        SET status='failed', completed_at=%s, error_message=%s
                        WHERE run_id=%s
                        """,
                        (datetime.now(timezone.utc), str(exc)[:4000], run_id),
                    )
                conn.commit()
            raise


if __name__ == "__main__":
    print(json.dumps(export_star_schema(), indent=2, default=str))
