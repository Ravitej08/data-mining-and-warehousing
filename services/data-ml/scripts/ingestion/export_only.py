from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .common import build_config
from .database import complete_export_run, start_export_run
from .parquet_export import export_source


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export existing PostgreSQL + MinIO scholarly records to Parquet and validate with DuckDB."
    )
    parser.add_argument("--db-host", default=None, help="Override POSTGRES_HOST (e.g. localhost on host).")
    parser.add_argument("--minio-endpoint", default=None, help="Override MINIO_ENDPOINT (e.g. localhost on host).")
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=("OpenAlex", "arXiv"),
        default=("OpenAlex", "arXiv"),
        help="Sources to export; defaults to both OpenAlex and arXiv.",
    )
    return parser.parse_args()


def export_existing_sources(
    db_host: str | None = None,
    minio_endpoint: str | None = None,
    sources: tuple[str, ...] | list[str] = ("OpenAlex", "arXiv"),
) -> list[dict[str, Any]]:
    config = build_config(db_host, minio_endpoint)
    client = config.minio_client()
    if not client.bucket_exists(config.minio_bucket):
        raise RuntimeError(f"Required MinIO bucket {config.minio_bucket!r} does not exist.")

    reports: list[dict[str, Any]] = []
    for source_name in sources:
        with config.connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT source_id FROM ingestion_sources WHERE source_name=%s",
                (source_name,),
            )
            row = cursor.fetchone()
            if not row:
                raise RuntimeError(f"Ingestion source {source_name!r} was not found.")
            source_id = row[0]

        export_run_id = start_export_run(config, source_id, source_name)
        try:
            exported = export_source(config, source_name, client)
        except Exception as error:
            complete_export_run(config, export_run_id, 0, None, str(error))
            raise
        complete_export_run(
            config,
            export_run_id,
            exported["rows"],
            exported["watermark"],
        )
        reports.append(
            {
                "source": source_name,
                "export_run_id": str(export_run_id),
                "status": "success",
                "parquet_path": str(exported["path"]),
                "parquet_rows": exported["rows"],
                "distinct_items": exported["distinct_items"],
                "watermark": exported["watermark"],
                "columns": exported["columns"],
            }
        )
    return reports


def main() -> int:
    args = parse_args()
    reports = export_existing_sources(
        db_host=args.db_host,
        minio_endpoint=args.minio_endpoint,
        sources=args.sources,
    )
    print(json.dumps(reports, indent=2, default=str))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"export-only pipeline failed: {error}", file=sys.stderr)
        raise
