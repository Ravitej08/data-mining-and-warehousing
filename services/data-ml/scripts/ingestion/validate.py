from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

import psycopg

from .common import Config
from .models import ExternalPaper
from .storage import StoredPage


def validate_run(
    config: Config,
    client,
    source_id: UUID,
    run_id: UUID,
    source_name: str,
    papers: list[ExternalPaper],
    stored_pages: list[StoredPage],
) -> dict[str, Any]:
    raw_ids = list({page.raw_record_id for page in stored_pages})
    raw_manifest = {}
    if raw_ids:
        with config.connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT raw_record_id, object_key, checksum_sha256
                FROM raw_ingestion_records
                WHERE raw_record_id=ANY(%s)
                """,
                (raw_ids,),
            )
            raw_manifest = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}

    verified_objects = 0
    for stored in stored_pages:
        manifest_entry = raw_manifest.get(stored.raw_record_id)
        if not manifest_entry or manifest_entry != (stored.object_key, stored.checksum):
            raise RuntimeError(f"PostgreSQL raw manifest mismatch for {stored.object_key}")
        response = client.get_object(config.minio_bucket, stored.object_key)
        try:
            payload = response.read()
        finally:
            response.close()
            response.release_conn()
        checksum = hashlib.sha256(payload).hexdigest()
        if checksum != stored.checksum:
            raise RuntimeError(f"MinIO checksum mismatch for {stored.object_key}")
        verified_objects += 1

    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT count(DISTINCT ris.item_source_id),
                   count(DISTINCT ris.item_source_id) FILTER (WHERE ri.canonical_url LIKE 'https://synthetic.chanakya.invalid/%%'),
                   count(DISTINCT ris.item_id), count(DISTINCT ia.author_id),
                   count(DISTINCT it.topic_id)
            FROM research_item_sources ris
            JOIN research_items ri ON ri.item_id=ris.item_id
            LEFT JOIN item_authors ia ON ia.item_id=ri.item_id
            LEFT JOIN item_topics it ON it.item_id=ri.item_id
            WHERE ris.source_id=%s
            """,
            (source_id,),
        )
        source_links, synthetic_links, distinct_items, author_count, topic_count = cursor.fetchone()
        cursor.execute(
            """
            SELECT count(*) FROM item_references ir
            JOIN research_item_sources ris ON ris.item_id=ir.citing_item_id
            WHERE ris.source_id=%s AND ir.source='OpenAlex'
            """,
            (source_id,),
        )
        citation_count = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT count(*) FROM raw_ingestion_records
            WHERE run_id=%s AND source_id=%s
            """,
            (run_id, source_id),
        )
        raw_records_in_run = cursor.fetchone()[0]
        cursor.execute(
            """
            SELECT status, records_fetched, records_inserted, records_updated, watermark
            FROM ingestion_runs WHERE run_id=%s
            """,
            (run_id,),
        )
        run = cursor.fetchone()
        if not run:
            raise RuntimeError("The ingestion run is missing from PostgreSQL.")
        cursor.execute(
            """
            SELECT count(*) FROM (
                SELECT source_id, external_record_id
                FROM research_item_sources
                GROUP BY source_id, external_record_id
                HAVING count(*) > 1
            ) duplicates
            """
        )
        duplicate_source_links = cursor.fetchone()[0]

    if run[0] != "success":
        raise RuntimeError(f"Ingestion run status is {run[0]}, expected success.")
    if synthetic_links:
        raise RuntimeError("External source links point to synthetic fixture papers.")
    if duplicate_source_links:
        raise RuntimeError("Duplicate source identifiers exist in research_item_sources.")
    if len(papers) and not source_links:
        raise RuntimeError("Fetched papers were not linked to the source.")
    if len(stored_pages) and verified_objects != len(stored_pages):
        raise RuntimeError("Not all raw response objects passed checksum validation.")
    if not raw_records_in_run and any(not page.reused for page in stored_pages):
        raise RuntimeError("Raw records were not associated with this ingestion run.")

    return {
        "source": source_name,
        "run_id": str(run_id),
        "status": run[0],
        "records_fetched": run[1],
        "records_inserted": run[2],
        "records_updated": run[3],
        "watermark": run[4],
        "source_links": source_links,
        "distinct_items": distinct_items,
        "authors_linked": author_count,
        "topics_linked": topic_count,
        "citations": citation_count,
        "raw_objects_checked": verified_objects,
        "raw_records_in_run": raw_records_in_run,
        "duplicate_source_links": duplicate_source_links,
    }


def validate_raw_store(config: Config, client) -> dict[str, int]:
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT object_key, checksum_sha256 FROM raw_ingestion_records ORDER BY object_key"
        )
        manifest = dict(cursor.fetchall())

    checked = 0
    for object_key, expected_checksum in manifest.items():
        response = client.get_object(config.minio_bucket, object_key)
        try:
            actual_checksum = hashlib.sha256(response.read()).hexdigest()
        finally:
            response.close()
            response.release_conn()
        if actual_checksum != expected_checksum:
            raise RuntimeError(f"Stored MinIO object checksum mismatch for {object_key}")
        checked += 1

    actual_keys = {
        obj.object_name
        for obj in client.list_objects(config.minio_bucket, prefix="raw/", recursive=True)
    }
    if actual_keys != set(manifest):
        raise RuntimeError(
            f"MinIO/PostgreSQL raw manifest mismatch: objects={len(actual_keys)}, records={len(manifest)}"
        )
    return {
        "raw_ingestion_records": len(manifest),
        "raw_minio_objects": len(actual_keys),
        "raw_checksums_verified": checked,
    }
