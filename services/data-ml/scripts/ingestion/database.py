from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg

from .common import Config, stable_id
from .models import ExternalPaper
from .storage import StoredPage
from .transform import normalize_name


SOURCE_CONFIG = {
    "OpenAlex": ("openalex_papers", "https://api.openalex.org/works"),
    "arXiv": ("arxiv_papers", "https://export.arxiv.org/api/query"),
}


def _next_watermark(cursor: psycopg.Cursor[Any], source_id: UUID, pipeline_name: str) -> str | None:
    cursor.execute(
        """
        SELECT watermark
        FROM ingestion_runs
        WHERE source_id=%s AND pipeline_name=%s AND run_type='ingest'
          AND status='success' AND watermark IS NOT NULL
        ORDER BY completed_at DESC, started_at DESC
        LIMIT 1
        """,
        (source_id, pipeline_name),
    )
    row = cursor.fetchone()
    return row[0] if row else None


def start_ingestion_run(config: Config, source_name: str) -> tuple[UUID, UUID, str | None, str]:
    pipeline_name, base_url = SOURCE_CONFIG[source_name]
    with config.connect_postgres() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO ingestion_sources (source_name, source_type, base_url, is_active)
                VALUES (%s, 'api', %s, true)
                ON CONFLICT (source_name) DO UPDATE SET base_url=EXCLUDED.base_url
                RETURNING source_id
                """,
                (source_name, base_url),
            )
            source_id = cursor.fetchone()[0]
            watermark = _next_watermark(cursor, source_id, pipeline_name)
            cursor.execute(
                """
                INSERT INTO ingestion_runs (run_type, pipeline_name, source_id, status)
                VALUES ('ingest', %s, %s, 'running')
                RETURNING run_id
                """,
                (pipeline_name, source_id),
            )
            run_id = cursor.fetchone()[0]
    return source_id, run_id, watermark, pipeline_name


def mark_run_failed(config: Config, run_id: UUID, message: str, fetched: int = 0) -> None:
    error = message[:4000]
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE ingestion_runs
            SET status='failed', completed_at=%s, records_fetched=%s, error_message=%s
            WHERE run_id=%s AND status IN ('running', 'success')
            """,
            (datetime.now(timezone.utc), fetched, error, run_id),
        )


def _canonical_url(paper: ExternalPaper) -> str:
    if paper.doi:
        return f"https://doi.org/{paper.doi}"
    return paper.source_url


def _resolve_existing_items(
    cursor: psycopg.Cursor[Any],
    papers: list[ExternalPaper],
) -> tuple[dict[str, UUID], dict[str, UUID], dict[str, UUID]]:
    dois = list({paper.doi for paper in papers if paper.doi})
    arxiv_ids = list({paper.arxiv_id for paper in papers if paper.arxiv_id})
    urls = list({_canonical_url(paper) for paper in papers})
    cursor.execute(
        """
        SELECT item_id, doi, arxiv_id, canonical_url, publisher
        FROM research_items
        WHERE (doi = ANY(%s) AND doi IS NOT NULL)
           OR (arxiv_id = ANY(%s) AND arxiv_id IS NOT NULL)
           OR (canonical_url = ANY(%s) AND canonical_url IS NOT NULL)
        """,
        (dois, arxiv_ids, urls),
    )
    by_doi: dict[str, UUID] = {}
    by_arxiv: dict[str, UUID] = {}
    by_url: dict[str, UUID] = {}
    for item_id, doi, arxiv_id, canonical_url, publisher in cursor.fetchall():
        is_fixture = (
            (canonical_url or "").startswith("https://synthetic.chanakya.invalid/")
            or (publisher or "").startswith("Chanakya Synthetic Fixture")
        )
        if is_fixture:
            continue
        if doi:
            by_doi[doi] = item_id
        if arxiv_id:
            by_arxiv[arxiv_id] = item_id
        if canonical_url:
            by_url[canonical_url] = item_id
    return by_doi, by_arxiv, by_url


def load_metadata(
    config: Config,
    source_id: UUID,
    papers: list[ExternalPaper],
    stored_pages: list[StoredPage],
) -> dict[str, Any]:
    pipeline_name, _ = SOURCE_CONFIG[papers[0].source] if papers else (None, None)
    if not pipeline_name:
        raise ValueError("Cannot load an empty batch without a source name.")
    fetched_at = datetime.now(timezone.utc)
    raw_ids_by_checksum = {page.checksum: page.raw_record_id for page in stored_pages}
    item_by_external: dict[str, UUID] = {}
    inserted = 0
    updated = 0

    with config.connect_postgres() as connection:
        with connection.cursor() as cursor:
            by_doi, by_arxiv, by_url = _resolve_existing_items(cursor, papers)
            item_rows = []
            new_item_ids: set[UUID] = set()
            normalized_titles: dict[str, set[UUID]] = defaultdict(set)

            for paper in papers:
                canonical_url = _canonical_url(paper)
                item_id = (
                    by_doi.get(paper.doi) if paper.doi else None
                ) or (
                    by_arxiv.get(paper.arxiv_id) if paper.arxiv_id else None
                ) or by_url.get(canonical_url)
                if item_id is None:
                    item_id = stable_id("external-item", f"{paper.source}:{paper.external_id}")
                    if item_id not in new_item_ids:
                        item_rows.append(
                            (
                                item_id,
                                "paper",
                                paper.title,
                                paper.abstract,
                                paper.doi,
                                paper.arxiv_id,
                                canonical_url,
                                paper.publication_date,
                                paper.publisher,
                                paper.journal_name,
                                paper.language,
                                paper.citation_count,
                                None,
                                None,
                                None,
                                fetched_at,
                                fetched_at,
                            )
                        )
                        new_item_ids.add(item_id)
                    if paper.doi:
                        by_doi[paper.doi] = item_id
                    if paper.arxiv_id:
                        by_arxiv[paper.arxiv_id] = item_id
                    by_url[canonical_url] = item_id
                else:
                    cursor.execute(
                        """
                        UPDATE research_items
                        SET abstract=COALESCE(abstract, %s),
                            doi=COALESCE(doi, %s),
                            arxiv_id=COALESCE(arxiv_id, %s),
                            citation_count=GREATEST(citation_count, %s),
                            publisher=COALESCE(publisher, %s),
                            journal_name=COALESCE(journal_name, %s),
                            language=COALESCE(language, %s)
                        WHERE item_id=%s
                          AND (canonical_url IS NULL OR canonical_url NOT LIKE 'https://synthetic.chanakya.invalid/%%')
                        """,
                        (
                            paper.abstract,
                            paper.doi,
                            paper.arxiv_id,
                            paper.citation_count,
                            paper.publisher,
                            paper.journal_name,
                            paper.language,
                            item_id,
                        ),
                    )
                    updated += 1
                item_by_external[paper.external_id] = item_id
                normalized_titles[normalize_name(paper.title)].add(item_id)

            if item_rows:
                cursor.executemany(
                    """
                    INSERT INTO research_items
                        (item_id, item_type, title, abstract, doi, arxiv_id, canonical_url,
                         publication_date, publisher, journal_name, language, citation_count,
                         merged_into_item_id, embedding, embedding_model, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    item_rows,
                )
                cursor.execute(
                    "SELECT count(*) FROM research_items WHERE item_id=ANY(%s)",
                    (list(new_item_ids),),
                )
                inserted = cursor.fetchone()[0]
                if inserted != len(new_item_ids):
                    raise RuntimeError(
                        f"Only {inserted} of {len(new_item_ids)} planned external research items were inserted; "
                        "an identifier conflict could not be resolved."
                    )

            author_entries: dict[UUID, tuple[str, str | None]] = {}
            author_external_ids = set()
            for paper in papers:
                for author in paper.authors:
                    name = author.full_name.strip()
                    normalized = normalize_name(name)
                    if not name or not normalized:
                        continue
                    external_id = author.external_id or None
                    author_id = stable_id(
                        "external-author",
                        external_id or f"{paper.source}:{normalized}",
                    )
                    author_entries.setdefault(author_id, (name[:255], external_id))
                    if external_id:
                        author_external_ids.add(external_id)

            author_ids = list(author_entries)
            cursor.execute(
                "SELECT author_id, external_author_id FROM authors "
                "WHERE author_id=ANY(%s) OR external_author_id=ANY(%s)",
                (author_ids, list(author_external_ids)),
            )
            author_by_id = {row[0]: row[0] for row in cursor.fetchall()}
            cursor.execute(
                "SELECT author_id, external_author_id FROM authors WHERE external_author_id=ANY(%s)",
                (list(author_external_ids),),
            )
            author_by_external = {row[1]: row[0] for row in cursor.fetchall() if row[1]}
            author_rows = []
            resolved_author_ids: dict[UUID, UUID] = {}
            for author_id, (name, external_id) in author_entries.items():
                actual_id = author_by_external.get(external_id, author_by_id.get(author_id, author_id))
                resolved_author_ids[author_id] = actual_id
                author_rows.append(
                    (actual_id, name, normalize_name(name)[:255], external_id, None, None, fetched_at)
                )
            if author_rows:
                cursor.executemany(
                    """
                    INSERT INTO authors
                        (author_id, full_name, normalized_name, external_author_id,
                         canonical_author_id, user_id, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    author_rows,
                )
            item_author_rows = []
            for paper in papers:
                item_id = item_by_external[paper.external_id]
                linked = set()
                for order, author in enumerate(paper.authors, start=1):
                    normalized = normalize_name(author.full_name)
                    author_id = stable_id(
                        "external-author",
                        author.external_id or f"{paper.source}:{normalized}",
                    )
                    actual_id = resolved_author_ids.get(author_id, author_id)
                    if actual_id in linked:
                        continue
                    linked.add(actual_id)
                    item_author_rows.append((item_id, actual_id, order, "author"))
            if item_author_rows:
                cursor.executemany(
                    """
                    INSERT INTO item_authors (item_id, author_id, author_order, author_role)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    item_author_rows,
                )

            topic_names = {}
            for paper in papers:
                for raw_name in paper.topics:
                    name = raw_name[:150].strip()
                    key = normalize_name(name)
                    if key:
                        topic_names.setdefault(key, name)
            cursor.execute(
                "SELECT topic_id, normalized_name FROM topics WHERE normalized_name=ANY(%s)",
                (list(topic_names),),
            )
            topic_ids = {row[1]: row[0] for row in cursor.fetchall()}
            new_topic_rows = [
                (stable_id("external-topic", key), value, key, None, "Imported research classification.", fetched_at)
                for key, value in topic_names.items()
                if key not in topic_ids
            ]
            if new_topic_rows:
                cursor.executemany(
                    """
                    INSERT INTO topics (topic_id, name, normalized_name, parent_topic_id, description, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    new_topic_rows,
                )
                cursor.execute(
                    "SELECT topic_id, normalized_name FROM topics WHERE normalized_name=ANY(%s)",
                    (list(topic_names),),
                )
                topic_ids = {row[1]: row[0] for row in cursor.fetchall()}
            item_topic_rows = []
            for paper in papers:
                for key in dict.fromkeys(normalize_name(name) for name in paper.topics):
                    topic_id = topic_ids.get(key)
                    if topic_id:
                        item_topic_rows.append(
                            (item_by_external[paper.external_id], topic_id, "source", 1.0)
                        )
            if item_topic_rows:
                cursor.executemany(
                    """
                    INSERT INTO item_topics (item_id, topic_id, assignment_method, confidence)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    item_topic_rows,
                )

            source_links = []
            for paper in papers:
                source_links.append(
                    (
                        item_by_external[paper.external_id],
                        source_id,
                        paper.external_id,
                        raw_ids_by_checksum.get(paper.raw_checksum),
                        paper.source_url,
                        fetched_at,
                    )
                )
            cursor.executemany(
                """
                INSERT INTO research_item_sources
                    (item_id, source_id, external_record_id, raw_record_id, source_url, last_seen_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (source_id, external_record_id) DO UPDATE
                SET item_id=EXCLUDED.item_id,
                    raw_record_id=COALESCE(EXCLUDED.raw_record_id, research_item_sources.raw_record_id),
                    source_url=COALESCE(EXCLUDED.source_url, research_item_sources.source_url),
                    last_seen_at=EXCLUDED.last_seen_at
                """,
                source_links,
            )

            references = []
            openalex_refs = {
                ref
                for paper in papers
                for ref in paper.referenced_ids
            }
            existing_ref_items: dict[str, UUID] = {}
            if openalex_refs:
                cursor.execute(
                    """
                    SELECT ris.external_record_id, ris.item_id
                    FROM research_item_sources ris
                    JOIN ingestion_sources src ON src.source_id=ris.source_id
                    WHERE src.source_name='OpenAlex' AND ris.external_record_id=ANY(%s)
                    """,
                    (list(openalex_refs),),
                )
                existing_ref_items = {row[0]: row[1] for row in cursor.fetchall()}
            for paper in papers:
                citing_id = item_by_external[paper.external_id]
                for ref in paper.referenced_ids:
                    cited_id = item_by_external.get(ref) or existing_ref_items.get(ref)
                    if cited_id == citing_id:
                        continue
                    reference_key = f"{citing_id}:OpenAlex:{ref}"
                    references.append(
                        (
                            stable_id("reference", reference_key),
                            citing_id,
                            cited_id,
                            f"openalex:{ref}",
                            "OpenAlex",
                        )
                    )
            if references:
                cursor.executemany(
                    """
                    INSERT INTO item_references
                        (reference_id, citing_item_id, cited_item_id, cited_external_id, source)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    references,
                )

            cursor.execute(
                """
                UPDATE item_references pending
                SET cited_item_id=ris.item_id
                FROM research_item_sources ris
                JOIN ingestion_sources src ON src.source_id=ris.source_id
                WHERE src.source_name='OpenAlex'
                  AND pending.source='OpenAlex'
                  AND pending.cited_item_id IS NULL
                  AND pending.cited_external_id='openalex:' || ris.external_record_id
                  AND pending.citing_item_id <> ris.item_id
                  AND NOT EXISTS (
                      SELECT 1
                      FROM item_references resolved
                      WHERE resolved.citing_item_id=pending.citing_item_id
                        AND resolved.cited_item_id=ris.item_id
                        AND resolved.cited_item_id IS NOT NULL
                  )
                """
            )

            duplicate_rows = []
            for ids in normalized_titles.values():
                distinct_ids = sorted(ids, key=str)
                for index, first in enumerate(distinct_ids):
                    for second in distinct_ids[index + 1 :]:
                        duplicate_rows.append(
                            (
                                stable_id("title-duplicate", f"{first}:{second}"),
                                first,
                                second,
                                1.0,
                                "exact_title",
                                "pending",
                                fetched_at,
                            )
                        )
            if duplicate_rows:
                cursor.executemany(
                    """
                    INSERT INTO duplicate_candidates
                        (candidate_id, item_a_id, item_b_id, similarity, method, status, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    duplicate_rows,
                )

            raw_record_ids = list({page.raw_record_id for page in stored_pages})
            if raw_record_ids:
                cursor.execute(
                    """
                    UPDATE raw_ingestion_records
                    SET processing_status='processed', processed_at=%s
                    WHERE raw_record_id=ANY(%s)
                    """,
                    (fetched_at, raw_record_ids),
                )

    return {
        "inserted": inserted,
        "updated": updated,
        "linked": len(papers),
        "authors_seen": len(author_entries),
        "topics_seen": len(topic_names),
        "references_seen": len(references),
        "rejected": 0,
    }


def complete_ingestion_run(
    config: Config,
    run_id: UUID,
    fetched: int,
    inserted: int,
    updated: int,
    watermark: str | None,
) -> None:
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE ingestion_runs
            SET status='success', completed_at=%s, records_fetched=%s,
                records_inserted=%s, records_updated=%s, watermark=%s, error_message=NULL
            WHERE run_id=%s AND status='running'
            """,
            (datetime.now(timezone.utc), fetched, inserted, updated, watermark, run_id),
        )


def mark_raw_processed(config: Config, stored_pages: list[StoredPage]) -> None:
    raw_ids = list({page.raw_record_id for page in stored_pages})
    if not raw_ids:
        return
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE raw_ingestion_records
            SET processing_status='processed', processed_at=%s
            WHERE raw_record_id=ANY(%s)
            """,
            (datetime.now(timezone.utc), raw_ids),
        )


def start_export_run(config: Config, source_id: UUID, source_name: str) -> UUID:
    pipeline_name = f"parquet_{'openalex' if source_name == 'OpenAlex' else 'arxiv'}"
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO ingestion_runs (run_type, pipeline_name, source_id, status)
            VALUES ('warehouse_export', %s, %s, 'running')
            RETURNING run_id
            """,
            (pipeline_name, source_id),
        )
        return cursor.fetchone()[0]


def complete_export_run(
    config: Config,
    run_id: UUID,
    row_count: int,
    watermark: str | None,
    error: str | None = None,
) -> None:
    status = "failed" if error else "success"
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE ingestion_runs
            SET status=%s, completed_at=%s, records_fetched=%s,
                records_inserted=%s, watermark=%s, error_message=%s
            WHERE run_id=%s
            """,
            (status, datetime.now(timezone.utc), row_count, row_count, watermark, error[:4000] if error else None, run_id),
        )
