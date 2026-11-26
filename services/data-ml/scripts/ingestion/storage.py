from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

import psycopg

from .common import Config
from .models import RawPage


@dataclass
class StoredPage:
    page: RawPage
    raw_record_id: UUID
    object_key: str
    checksum: str
    uploaded: bool
    reused: bool


def persist_raw_pages(
    config: Config,
    connection: psycopg.Connection,
    client,
    source_id: UUID,
    run_id: UUID,
    pages: list[RawPage],
) -> list[StoredPage]:
    stored: list[StoredPage] = []
    seen: dict[str, StoredPage] = {}
    source_slug = "openalex" if pages and pages[0].source == "OpenAlex" else "arxiv"
    run_date = datetime.now(timezone.utc).date().isoformat()

    with connection.cursor() as cursor:
        for page in pages:
            checksum = hashlib.sha256(page.content).hexdigest()
            if checksum in seen:
                previous = seen[checksum]
                stored.append(
                    StoredPage(page, previous.raw_record_id, previous.object_key, checksum, False, True)
                )
                continue
            cursor.execute(
                "SELECT raw_record_id, object_key FROM raw_ingestion_records "
                "WHERE source_id=%s AND checksum_sha256=%s",
                (source_id, checksum),
            )
            existing = cursor.fetchone()
            if existing:
                result = StoredPage(page, existing[0], existing[1], checksum, False, True)
            else:
                suffix = ".json" if page.content_type == "application/json" else ".atom.xml"
                object_key = (
                    f"raw/{source_slug}/{run_date}/{run_id}/"
                    f"page-{page.ordinal:04d}-{checksum}{suffix}"
                )
                client.put_object(
                    config.minio_bucket,
                    object_key,
                    io.BytesIO(page.content),
                    len(page.content),
                    content_type=page.content_type,
                    metadata={
                        "sha256": checksum,
                        "source": page.source,
                        "ingestion-run-id": str(run_id),
                    },
                )
                cursor.execute(
                    """
                    INSERT INTO raw_ingestion_records
                        (run_id, source_id, external_record_id, object_key, content_type, checksum_sha256)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING raw_record_id
                    """,
                    (
                        run_id,
                        source_id,
                        f"page-{page.ordinal:04d}",
                        object_key,
                        page.content_type,
                        checksum,
                    ),
                )
                result = StoredPage(page, cursor.fetchone()[0], object_key, checksum, True, False)
            stored.append(result)
            seen[checksum] = result
    return stored
