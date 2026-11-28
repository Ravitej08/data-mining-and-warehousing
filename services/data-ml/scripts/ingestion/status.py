from __future__ import annotations

import os
import re
from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg


_URL_PATTERN = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)\b"
    r"(?:\s*[:=]\s*|\s+)(?:'[^']*'|\"[^\"]*\"|[^\s,;]+)"
)
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+\S+")
_RAW_STATUSES = ("pending", "processed", "failed", "skipped")


def _safe_error_message(message: str | None) -> str | None:
    if not message:
        return None

    def strip_url_query(match: re.Match[str]) -> str:
        return _safe_url(match.group(0)) or "[url redacted]"

    safe_message = _URL_PATTERN.sub(strip_url_query, message)
    safe_message = _SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=[redacted]", safe_message)
    safe_message = _BEARER_PATTERN.sub("Bearer [redacted]", safe_message)
    if len(safe_message) > 500:
        return safe_message[:497] + "..."
    return safe_message


def _safe_url(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def _raw_counts() -> dict[str, int]:
    return {status: 0 for status in _RAW_STATUSES}


def _run_from_row(row: tuple[Any, ...], raw_counts: dict[str, int] | None = None) -> dict[str, Any]:
    return {
        "run_id": row[0],
        "run_type": row[1],
        "pipeline_name": row[2],
        "source_name": row[3],
        "status": row[4],
        "started_at": row[5].isoformat() if row[5] else None,
        "completed_at": row[6].isoformat() if row[6] else None,
        "watermark": row[7],
        "records_fetched": row[8],
        "records_inserted": row[9],
        "records_updated": row[10],
        "raw_records": raw_counts or _raw_counts(),
        "error_message": _safe_error_message(row[11]),
    }


def get_ingestion_status() -> dict[str, Any]:
    source_rows: list[tuple[Any, ...]] = []
    source_raw_counts: dict[str, dict[str, int]] = defaultdict(_raw_counts)
    all_raw_counts = _raw_counts()
    recent_runs: list[dict[str, Any]] = []

    with psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5434")),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=10,
    ) as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT s.source_id::text, s.source_name, s.source_type, s.base_url,
                   s.is_active, s.created_at,
                   latest.run_id::text, latest.run_type, latest.pipeline_name,
                   latest.status, latest.started_at, latest.completed_at,
                   latest.watermark, latest.records_fetched,
                   latest.records_inserted, latest.records_updated,
                   latest.error_message
            FROM ingestion_sources s
            LEFT JOIN LATERAL (
                SELECT run_id, run_type, pipeline_name, status, started_at,
                       completed_at, watermark, records_fetched,
                       records_inserted, records_updated, error_message
                FROM ingestion_runs
                WHERE source_id=s.source_id
                ORDER BY started_at DESC, run_id DESC
                LIMIT 1
            ) latest ON true
            ORDER BY s.source_name
            """
        )
        source_rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT r.run_id::text, r.run_type, r.pipeline_name, s.source_name,
                   r.status, r.started_at, r.completed_at, r.watermark,
                   r.records_fetched, r.records_inserted, r.records_updated,
                   r.error_message
            FROM ingestion_runs r
            LEFT JOIN ingestion_sources s ON s.source_id=r.source_id
            ORDER BY r.started_at DESC, r.run_id DESC
            LIMIT 25
            """
        )
        run_rows = cursor.fetchall()
        latest_run_ids = [row[6] for row in source_rows if row[6]]
        run_ids = list(dict.fromkeys([row[0] for row in run_rows] + latest_run_ids))
        raw_counts_by_run: dict[str, dict[str, int]] = defaultdict(_raw_counts)
        if run_ids:
            cursor.execute(
                """
                SELECT run_id::text, processing_status, count(*)
                FROM raw_ingestion_records
                WHERE run_id=ANY(%s::uuid[])
                GROUP BY run_id, processing_status
                """,
                (run_ids,),
            )
            for run_id, status, count in cursor.fetchall():
                raw_counts_by_run[run_id][status] = count

        cursor.execute(
            """
            SELECT processing_status, count(*)
            FROM raw_ingestion_records
            GROUP BY processing_status
            """
        )
        for status, count in cursor.fetchall():
            all_raw_counts[status] = count

        cursor.execute(
            """
            SELECT source_id::text, processing_status, count(*)
            FROM raw_ingestion_records
            GROUP BY source_id, processing_status
            """
        )
        for source_id, status, count in cursor.fetchall():
            source_raw_counts[source_id][status] = count

    for row in run_rows:
        recent_runs.append(_run_from_row(row, raw_counts_by_run[row[0]]))

    sources: list[dict[str, Any]] = []
    for row in source_rows:
        source_id, source_name, source_type, base_url, is_active, created_at = row[:6]
        latest_row = (
            (
                row[6],
                row[7],
                row[8],
                source_name,
                row[9],
                row[10],
                row[11],
                row[12],
                row[13],
                row[14],
                row[15],
                row[16],
            )
            if row and row[6]
            else None
        )
        sources.append(
            {
                "source_name": source_name,
                "source_type": source_type,
                "base_url": _safe_url(base_url),
                "is_active": is_active,
                "created_at": created_at.isoformat() if created_at else None,
                "latest_run": (
                    _run_from_row(latest_row, raw_counts_by_run[row[6]])
                    if latest_row
                    else None
                ),
                "raw_records": source_raw_counts[source_id],
            }
        )

    return {
        "sources": sources,
        "runs": recent_runs,
        "raw_records": all_raw_counts,
    }
