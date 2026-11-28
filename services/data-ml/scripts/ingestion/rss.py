from __future__ import annotations

import hashlib
import io
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import feedparser
import httpx
import psycopg

from .common import Config, stable_id
from .transform import normalize_name

CURATED_RSS_FEEDS: list[dict[str, str]] = [
    {
        "slug": "mit-news-ai",
        "name": "MIT News — Artificial Intelligence",
        "url": "https://news.mit.edu/topic/mitartificial-intelligence2-rss.xml",
        "default_topic": "Machine Learning",
    },
    {
        "slug": "berkeley-bair",
        "name": "BAIR Blog",
        "url": "https://bair.berkeley.edu/blog/feed.xml",
        "default_topic": "Artificial Intelligence",
    },
    {
        "slug": "nature-research",
        "name": "Nature Latest Research",
        "url": "https://www.nature.com/nature.rss",
        "default_topic": "Science Education",
    },
]

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(_TAG_RE.sub(" ", value).split()).strip()
    return cleaned or None


def _parse_entry_date(entry: Any) -> datetime | None:
    for field in ("published", "updated"):
        raw = entry.get(field)
        if not raw:
            continue
        try:
            parsed = parsedate_to_datetime(raw)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            try:
                parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def _safe_http_url(value: str | None) -> str | None:
    if not value:
        return None
    parts = urlsplit(value.strip())
    if parts.scheme in {"http", "https"} and parts.netloc:
        return value.strip()
    return None


def parse_rss_feed(
    raw_bytes: bytes,
    feed_slug: str,
    default_topic: str,
    since_iso: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    parsed = feedparser.parse(raw_bytes)
    since_dt: datetime | None = None
    if since_iso:
        try:
            since_dt = datetime.fromisoformat(since_iso)
            if since_dt.tzinfo is None:
                since_dt = since_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            since_dt = None

    articles: list[dict[str, Any]] = []
    latest_dt = since_dt
    for entry in parsed.entries:
        link = _safe_http_url(entry.get("link"))
        title = _strip_html(entry.get("title"))
        if not link or not title:
            continue
        published_dt = _parse_entry_date(entry)
        if since_dt and published_dt and published_dt <= since_dt:
            continue
        if published_dt and (latest_dt is None or published_dt > latest_dt):
            latest_dt = published_dt
        summary = _strip_html(entry.get("summary") or entry.get("description"))
        external_id = str(entry.get("id") or link)[:500]
        tags = [
            str(tag.get("term")).strip()[:150]
            for tag in (entry.get("tags") or [])
            if isinstance(tag, dict) and tag.get("term")
        ]
        if default_topic not in tags:
            tags.append(default_topic)
        articles.append(
            {
                "external_id": f"{feed_slug}:{external_id}",
                "title": title[:500],
                "abstract": summary[:5000] if summary else None,
                "canonical_url": link,
                "publication_date": published_dt.date() if published_dt else None,
                "publisher": feed_slug,
                "topics": tags[:8],
            }
        )
    return articles, latest_dt.isoformat() if latest_dt else since_iso


def ingest_rss_feeds(
    config: Config,
    feeds: list[dict[str, str]] | None = None,
    limit_per_feed: int = 25,
) -> dict[str, Any]:
    client = config.minio_client()
    if not client.bucket_exists(config.minio_bucket):
        raise RuntimeError(f"Required MinIO bucket {config.minio_bucket!r} does not exist.")

    selected_feeds = feeds or CURATED_RSS_FEEDS
    fetched_total = 0
    inserted_total = 0
    updated_total = 0
    run_reports: list[dict[str, Any]] = []

    with config.connect_postgres() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ingestion_sources (source_name, source_type, base_url, is_active)
                VALUES ('Curated RSS', 'rss', 'https://news.mit.edu', true)
                ON CONFLICT (source_name) DO UPDATE SET is_active = true
                RETURNING source_id
                """
            )
            source_id: UUID = cur.fetchone()[0]
            cur.execute(
                """
                SELECT watermark
                FROM ingestion_runs
                WHERE source_id=%s AND pipeline_name='curated_rss_articles'
                  AND run_type='ingest' AND status='success' AND watermark IS NOT NULL
                ORDER BY completed_at DESC, started_at DESC
                LIMIT 1
                """,
                (source_id,),
            )
            wm_row = cur.fetchone()
            previous_watermark = wm_row[0] if wm_row else None

            cur.execute(
                """
                INSERT INTO ingestion_runs (run_type, pipeline_name, source_id, status)
                VALUES ('ingest', 'curated_rss_articles', %s, 'running')
                RETURNING run_id
                """,
                (source_id,),
            )
            run_id: UUID = cur.fetchone()[0]
        conn.commit()

        new_watermark = previous_watermark
        errors: list[str] = []
        try:
            with httpx.Client(timeout=config.http_timeout, follow_redirects=True) as http:
                for feed in selected_feeds:
                    try:
                        resp = http.get(feed["url"])
                        resp.raise_for_status()
                    except Exception as exc:
                        errors.append(f"{feed['slug']}: {exc}")
                        continue

                    raw_bytes = resp.content
                    checksum = hashlib.sha256(raw_bytes).hexdigest()
                    run_date = datetime.now(timezone.utc).date().isoformat()

                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT raw_record_id, object_key FROM raw_ingestion_records "
                            "WHERE source_id=%s AND checksum_sha256=%s",
                            (source_id, checksum),
                        )
                        existing_raw = cur.fetchone()
                        if existing_raw:
                            raw_record_id, object_key = existing_raw
                        else:
                            object_key = f"raw/rss/{feed['slug']}/{run_date}/{run_id}/{checksum}.xml"
                            client.put_object(
                                config.minio_bucket,
                                object_key,
                                io.BytesIO(raw_bytes),
                                len(raw_bytes),
                                content_type="application/xml",
                                metadata={"sha256": checksum, "feed": feed["slug"]},
                            )
                            cur.execute(
                                """
                                INSERT INTO raw_ingestion_records
                                    (run_id, source_id, external_record_id, object_key, content_type, checksum_sha256)
                                VALUES (%s, %s, %s, %s, 'application/xml', %s)
                                RETURNING raw_record_id
                                """,
                                (run_id, source_id, feed["slug"], object_key, checksum),
                            )
                            raw_record_id = cur.fetchone()[0]

                        articles, feed_wm = parse_rss_feed(
                            raw_bytes, feed["slug"], feed["default_topic"], previous_watermark
                        )
                        articles = articles[:limit_per_feed]
                        fetched_total += len(articles)
                        if feed_wm and (not new_watermark or feed_wm > new_watermark):
                            new_watermark = feed_wm

                        for art in articles:
                            cur.execute(
                                """
                                SELECT item_id FROM research_items
                                WHERE canonical_url = %s AND merged_into_item_id IS NULL
                                LIMIT 1
                                """,
                                (art["canonical_url"],),
                            )
                            row = cur.fetchone()
                            if row:
                                item_id = row[0]
                                updated_total += 1
                            else:
                                item_id = stable_id("rss-article", art["external_id"])
                                cur.execute(
                                    """
                                    INSERT INTO research_items
                                        (item_id, item_type, title, abstract, canonical_url, publication_date, publisher)
                                    VALUES (%s, 'article', %s, %s, %s, %s, %s)
                                    ON CONFLICT DO NOTHING
                                    RETURNING item_id
                                    """,
                                    (
                                        item_id,
                                        art["title"],
                                        art["abstract"],
                                        art["canonical_url"],
                                        art["publication_date"],
                                        art["publisher"],
                                    ),
                                )
                                if cur.fetchone():
                                    inserted_total += 1
                                else:
                                    cur.execute(
                                        "SELECT item_id FROM research_items WHERE canonical_url=%s LIMIT 1",
                                        (art["canonical_url"],),
                                    )
                                    found = cur.fetchone()
                                    if found:
                                        item_id = found[0]

                            cur.execute(
                                """
                                INSERT INTO research_item_sources
                                    (item_id, source_id, external_record_id, raw_record_id, source_url)
                                VALUES (%s, %s, %s, %s, %s)
                                ON CONFLICT (source_id, external_record_id) DO UPDATE
                                SET last_seen_at = now(),
                                    raw_record_id = EXCLUDED.raw_record_id
                                """,
                                (item_id, source_id, art["external_id"], raw_record_id, art["canonical_url"]),
                            )

                            for topic_name in art["topics"]:
                                norm = normalize_name(topic_name)
                                if not norm:
                                    continue
                                cur.execute(
                                    "SELECT topic_id FROM topics WHERE normalized_name=%s",
                                    (norm,),
                                )
                                t_row = cur.fetchone()
                                if t_row:
                                    topic_id = t_row[0]
                                else:
                                    topic_id = stable_id("external-topic", norm)
                                    cur.execute(
                                        """
                                        INSERT INTO topics (topic_id, name, normalized_name, description)
                                        VALUES (%s, %s, %s, 'Imported RSS topic.')
                                        ON CONFLICT DO NOTHING
                                        """,
                                        (topic_id, topic_name[:150], norm[:150]),
                                    )
                                    cur.execute(
                                        "SELECT topic_id FROM topics WHERE normalized_name=%s",
                                        (norm,),
                                    )
                                    topic_id = cur.fetchone()[0]
                                cur.execute(
                                    """
                                    INSERT INTO item_topics (item_id, topic_id, assignment_method, confidence)
                                    VALUES (%s, %s, 'source', 1.0)
                                    ON CONFLICT DO NOTHING
                                    """,
                                    (item_id, topic_id),
                                )

                        cur.execute(
                            """
                            UPDATE raw_ingestion_records
                            SET processing_status='processed', processed_at=%s
                            WHERE raw_record_id=%s
                            """,
                            (datetime.now(timezone.utc), raw_record_id),
                        )
                    conn.commit()
                    run_reports.append({"feed": feed["slug"], "articles": len(articles), "object_key": object_key})

            status = "partial" if errors and run_reports else ("failed" if errors else "success")
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ingestion_runs
                    SET status=%s, completed_at=%s, records_fetched=%s,
                        records_inserted=%s, records_updated=%s, watermark=%s, error_message=%s
                    WHERE run_id=%s
                    """,
                    (
                        status,
                        datetime.now(timezone.utc),
                        fetched_total,
                        inserted_total,
                        updated_total,
                        new_watermark,
                        "; ".join(errors)[:4000] if errors else None,
                        run_id,
                    ),
                )
            conn.commit()
            return {
                "run_id": str(run_id),
                "status": status,
                "records_fetched": fetched_total,
                "records_inserted": inserted_total,
                "records_updated": updated_total,
                "watermark": new_watermark,
                "feeds": run_reports,
                "errors": errors,
            }
        except Exception as exc:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingestion_runs SET status='failed', completed_at=%s, error_message=%s WHERE run_id=%s",
                    (datetime.now(timezone.utc), str(exc)[:4000], run_id),
                )
            conn.commit()
            raise
