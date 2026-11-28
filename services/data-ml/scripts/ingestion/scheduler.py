"""Scheduled batch refresh runner for external ingestion, embeddings, dedup, and DuckDB warehouse export."""

from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime, timezone

from search.database import connect_postgres
from search.deduplication import generate_paper_candidates
from search.embedding_model import encode_texts
from warehouse.etl import export_star_schema

from .common import build_config
from .export_only import export_existing_sources
from .rss import ingest_rss_feeds
from .run_ingestion import _run_source

logger = logging.getLogger("chanakya.scheduler")


def run_batch_cycle(
    include_external: bool = False,
    include_rss: bool = True,
    limit_per_source: int = 25,
) -> dict:
    config = build_config(None, None)
    summary: dict = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "external_ingestion": [],
        "rss": None,
        "embedded_new_items": 0,
        "dedup_candidates": {},
        "parquet_exports": [],
        "warehouse": None,
    }

    if include_external:
        client = config.minio_client()
        for source_name in ("OpenAlex", "arXiv"):
            summary["external_ingestion"].append(
                _run_source(config, client, source_name, limit_per_source)
            )
    else:
        summary["parquet_exports"] = export_existing_sources()

    if include_rss:
        summary["rss"] = ingest_rss_feeds(config, limit_per_feed=min(limit_per_source, 25))

    with connect_postgres() as conn:
        rows = conn.execute(
            """
            SELECT item_id::text, title, abstract
            FROM research_items
            WHERE embedding IS NULL AND merged_into_item_id IS NULL
            ORDER BY item_id
            LIMIT 250
            """
        ).fetchall()
        if rows:
            texts = [
                f"{title}\n{abstract}" if abstract else title
                for _, title, abstract in rows
            ]
            vectors = encode_texts(texts, batch_size=32)
            with conn.cursor() as cur:
                for (item_id, _, _), vec in zip(rows, vectors, strict=True):
                    literal = "[" + ",".join(f"{float(v):.8f}" for v in vec.tolist()) + "]"
                    cur.execute(
                        "UPDATE research_items SET embedding=%s::vector, embedding_model=%s WHERE item_id=%s::uuid",
                        (literal, "sentence-transformers/all-MiniLM-L6-v2", item_id),
                    )
            conn.commit()
            summary["embedded_new_items"] = len(rows)

        with conn.transaction():
            summary["dedup_candidates"] = generate_paper_candidates(conn)

    summary["warehouse"] = export_star_schema()
    summary["completed_at"] = datetime.now(timezone.utc).isoformat()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Run one refresh cycle and exit.")
    parser.add_argument("--interval-seconds", type=int, default=21600, help="Seconds between cycles (default 6h).")
    parser.add_argument("--include-external", action="store_true", help="Also poll OpenAlex and arXiv APIs.")
    parser.add_argument("--skip-rss", action="store_true", help="Skip curated RSS feed polling.")
    parser.add_argument("--limit-per-source", type=int, default=25)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    while True:
        result = run_batch_cycle(
            include_external=args.include_external,
            include_rss=not args.skip_rss,
            limit_per_source=args.limit_per_source,
        )
        print(json.dumps(result, indent=2, default=str))
        if args.once:
            return 0
        time.sleep(max(60, args.interval_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
