from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from . import arxiv, openalex
from .common import build_config
from .rss import ingest_rss_feeds
from .database import (
    complete_export_run,
    complete_ingestion_run,
    load_metadata,
    mark_raw_processed,
    mark_run_failed,
    start_export_run,
    start_ingestion_run,
)
from .parquet_export import export_source
from .storage import persist_raw_pages
from .transform import transform_pages
from .validate import validate_raw_store, validate_run


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch and ingest external OpenAlex and arXiv research metadata.")
    parser.add_argument("--db-host", default=None, help="Override POSTGRES_HOST; use localhost from the host environment.")
    parser.add_argument("--minio-endpoint", default=None, help="Override MINIO_ENDPOINT; use localhost from the host environment.")
    parser.add_argument("--limit-per-source", type=int, default=250, help="Maximum normalized records per API source (1-2000).")
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=("OpenAlex", "arXiv", "RSS"),
        default=("OpenAlex", "arXiv"),
        help="Sources to ingest; defaults to OpenAlex and arXiv (pass RSS to include curated RSS feeds).",
    )
    return parser.parse_args()


def _keep_watermark(previous: str | None, current: str | None) -> str | None:
    if not current:
        return previous
    if not previous or current > previous:
        return current
    return previous


def _run_source(config, client, source_name: str, limit: int) -> dict[str, Any]:
    source_id, run_id, watermark, pipeline = start_ingestion_run(config, source_name)
    batch = None
    fetched = 0
    try:
        request_watermark = watermark
        if source_name == "OpenAlex" and watermark:
            today = datetime.now(timezone.utc).date().isoformat()
            request_watermark = min(watermark, today)
        elif source_name == "arXiv" and watermark:
            request_watermark = watermark[:10]
        batch = (
            openalex.fetch(config, limit, request_watermark)
            if source_name == "OpenAlex"
            else arxiv.fetch(config, limit, request_watermark)
        )
        fetched = batch.fetched_count
        papers, rejected = transform_pages(batch.pages, limit)
        batch.papers = papers
        batch.rejected_count = rejected
        safe_watermark = _keep_watermark(request_watermark, batch.watermark)
        with config.connect_postgres() as connection:
            stored_pages = persist_raw_pages(
                config,
                connection,
                client,
                source_id,
                run_id,
                batch.pages,
            )

        if papers:
            loaded = load_metadata(config, source_id, papers, stored_pages)
        else:
            mark_raw_processed(config, stored_pages)
            loaded = {
                "inserted": 0,
                "updated": 0,
                "linked": 0,
                "authors_seen": 0,
                "topics_seen": 0,
                "references_seen": 0,
            }
        complete_ingestion_run(
            config,
            run_id,
            fetched,
            loaded["inserted"],
            loaded["updated"],
            safe_watermark,
        )
        validation = validate_run(
            config,
            client,
            source_id,
            run_id,
            source_name,
            papers,
            stored_pages,
        )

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
        return {
            "source": source_name,
            "pipeline": pipeline,
            "run_id": str(run_id),
            "export_run_id": str(export_run_id),
            "status": "success",
            "records_fetched": fetched,
            "transformed": len(papers),
            "rejected": rejected,
            "source_records_linked": loaded["linked"],
            "records_inserted": loaded["inserted"],
            "records_updated": loaded["updated"],
            "authors_seen": loaded["authors_seen"],
            "topics_seen": loaded["topics_seen"],
            "references_seen": loaded["references_seen"],
            "raw_response_pages": len(batch.pages),
            "raw_objects_uploaded": sum(page.uploaded for page in stored_pages),
            "raw_objects_reused": sum(page.reused for page in stored_pages),
            "raw_checksum_verified": validation["raw_objects_checked"],
            "source_items_in_database": validation["distinct_items"],
            "authors_linked_in_database": validation["authors_linked"],
            "topics_linked_in_database": validation["topics_linked"],
            "citations_in_database": validation["citations"],
            "parquet_path": str(exported["path"]),
            "parquet_rows": exported["rows"],
            "parquet_duckdb_distinct_items": exported["distinct_items"],
            "watermark": safe_watermark,
        }
    except Exception as error:
        mark_run_failed(config, run_id, str(error), fetched)
        raise


def main() -> int:
    args = parse_args()
    if not 1 <= args.limit_per_source <= 2000:
        raise ValueError("--limit-per-source must be between 1 and 2000.")
    config = build_config(args.db_host, args.minio_endpoint)
    client = config.minio_client()
    if not client.bucket_exists(config.minio_bucket):
        raise RuntimeError(
            f"Required MinIO bucket {config.minio_bucket!r} does not exist; "
            "the ingestion pipeline will not create or substitute a bucket."
        )

    reports = []
    failures = []
    for source_name in args.sources:
        try:
            if source_name == "RSS":
                report = ingest_rss_feeds(config, limit_per_feed=min(args.limit_per_source, 50))
                print(json.dumps(report, indent=2, default=str))
                continue
            report = _run_source(config, client, source_name, args.limit_per_source)
            reports.append(report)
            print(json.dumps(report, indent=2, default=str))
        except Exception as error:
            failures.append(f"{source_name}: {error}")
            print(f"{source_name} ingestion failed: {error}", file=sys.stderr)

    try:
        raw_validation = validate_raw_store(config, client)
        print("Raw store validation: " + json.dumps(raw_validation, sort_keys=True))
    except Exception as error:
        failures.append(f"raw store validation: {error}")
        print(f"Raw store validation failed: {error}", file=sys.stderr)

    total_fetched = sum(report["records_fetched"] for report in reports)
    total_transformed = sum(report["transformed"] for report in reports)
    print(
        f"Pipeline totals: fetched={total_fetched}, transformed={total_transformed}, "
        f"rejected={sum(report['rejected'] for report in reports)}, "
        f"raw_pages={sum(report['raw_response_pages'] for report in reports)}, "
        f"new_minio_objects={sum(report['raw_objects_uploaded'] for report in reports)}, "
        f"parquet_rows={sum(report['parquet_rows'] for report in reports)}; target=500."
    )
    if failures:
        raise RuntimeError("; ".join(failures))
    if total_transformed < 500:
        print("The 500-record initial target was not reached; no records were fabricated.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ingestion pipeline failed: {error}", file=sys.stderr)
        raise
