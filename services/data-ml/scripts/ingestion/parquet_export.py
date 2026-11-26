from __future__ import annotations

import json
import hashlib
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import psycopg

from .common import ROOT, Config
from .transform import normalize_arxiv_id


def _affiliations_by_record(source_name: str, payload: bytes) -> dict[str, list[dict[str, str | None]]]:
    result: dict[str, list[dict[str, str | None]]] = defaultdict(list)
    if source_name == "OpenAlex":
        works = json.loads(payload).get("results", [])
        for work in works:
            external_id = str(work.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
            for authorship in work.get("authorships") or []:
                author = authorship.get("author") or {}
                author_name = author.get("display_name")
                for institution in authorship.get("institutions") or []:
                    result[external_id].append(
                        {
                            "author_name": author_name,
                            "institution_id": institution.get("id"),
                            "institution_name": institution.get("display_name"),
                            "ror": institution.get("ror"),
                            "country_code": institution.get("country_code"),
                        }
                    )
        return result

    atom = "{http://www.w3.org/2005/Atom}"
    arxiv = "{http://arxiv.org/schemas/atom}"
    root = ET.fromstring(payload)
    for entry in root.findall(f"{atom}entry"):
        external_id = normalize_arxiv_id(entry.findtext(f"{atom}id"))
        if not external_id:
            continue
        for author in entry.findall(f"{atom}author"):
            author_name = author.findtext(f"{atom}name")
            for affiliation in author.findall(f"{arxiv}affiliation"):
                name = (affiliation.text or "").strip()
                if name:
                    result[external_id].append(
                        {
                            "author_name": author_name,
                            "institution_id": None,
                            "institution_name": name,
                            "ror": None,
                            "country_code": None,
                        }
                    )
    return result


def export_source(config: Config, source_name: str, minio_client) -> dict[str, Any]:
    with config.connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT source_id FROM ingestion_sources WHERE source_name=%s", (source_name,))
        source_row = cursor.fetchone()
        if not source_row:
            raise RuntimeError(f"No ingestion source exists for {source_name}.")
        source_id = source_row[0]
        cursor.execute(
            """
            SELECT ri.item_id::text, ri.title, ri.abstract, ri.doi, ri.arxiv_id,
                   ri.canonical_url, ri.publication_date, ri.publisher, ri.journal_name,
                   ri.language, ri.citation_count, ris.external_record_id, ris.source_url,
                   ris.raw_record_id::text, raw.object_key, raw.checksum_sha256,
                   ris.last_seen_at
            FROM research_item_sources ris
            JOIN research_items ri ON ri.item_id=ris.item_id
            LEFT JOIN raw_ingestion_records raw ON raw.raw_record_id=ris.raw_record_id
            WHERE ris.source_id=%s
            ORDER BY ri.item_id, ris.external_record_id
            """,
            (source_id,),
        )
        base_rows = cursor.fetchall()
        if not base_rows:
            raise RuntimeError(f"No transformed {source_name} records are available to export.")

        grouped: dict[str, dict[str, Any]] = {}
        raw_records_by_key: dict[str, set[str]] = defaultdict(set)
        checksums_by_key: dict[str, str] = {}
        raw_keys_by_item: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for row in base_rows:
            item_id = row[0]
            output = grouped.setdefault(
                item_id,
                {
                    "item_id": item_id,
                    "source_name": source_name,
                    "title": row[1],
                    "abstract": row[2],
                    "doi": row[3],
                    "arxiv_id": row[4],
                    "canonical_url": row[5],
                    "publication_date": row[6],
                    "publisher": row[7],
                    "journal_name": row[8],
                    "language": row[9],
                    "citation_count": row[10],
                    "external_record_ids": set(),
                    "source_urls": set(),
                    "raw_record_ids": set(),
                    "raw_object_keys": set(),
                    "raw_checksums": set(),
                    "last_seen_at": row[16],
                },
            )
            output["external_record_ids"].add(row[11])
            if row[12]:
                output["source_urls"].add(row[12])
            if row[13]:
                output["raw_record_ids"].add(row[13])
            if row[14]:
                output["raw_object_keys"].add(row[14])
            if row[15]:
                output["raw_checksums"].add(row[15])
            if row[14] and row[11]:
                raw_records_by_key[row[14]].add(row[11])
                raw_keys_by_item[item_id].add((row[14], row[11]))
                if row[15]:
                    checksums_by_key[row[14]] = row[15]
            if row[16] and (not output["last_seen_at"] or row[16] > output["last_seen_at"]):
                output["last_seen_at"] = row[16]

        item_ids = list(grouped)
        cursor.execute(
            """
            SELECT ia.item_id::text, a.full_name
            FROM item_authors ia JOIN authors a ON a.author_id=ia.author_id
            WHERE ia.item_id=ANY(%s::uuid[])
            ORDER BY ia.item_id, ia.author_order
            """,
            ([UUID(item_id) for item_id in item_ids],),
        )
        authors: dict[str, list[str]] = defaultdict(list)
        for item_id, name in cursor.fetchall():
            authors[item_id].append(name)

        cursor.execute(
            """
            SELECT it.item_id::text, t.name
            FROM item_topics it JOIN topics t ON t.topic_id=it.topic_id
            WHERE it.item_id=ANY(%s::uuid[])
            ORDER BY it.item_id, t.normalized_name
            """,
            ([UUID(item_id) for item_id in item_ids],),
        )
        topics: dict[str, list[str]] = defaultdict(list)
        for item_id, name in cursor.fetchall():
            topics[item_id].append(name)

        cursor.execute(
            """
            SELECT citing_item_id::text, cited_item_id::text, cited_external_id
            FROM item_references
            WHERE citing_item_id=ANY(%s::uuid[])
            ORDER BY citing_item_id, reference_id
            """,
            ([UUID(item_id) for item_id in item_ids],),
        )
        references: dict[str, list[dict[str, str | None]]] = defaultdict(list)
        for item_id, cited_id, external_id in cursor.fetchall():
            references[item_id].append(
                {"item_id": cited_id, "external_id": external_id}
            )

        affiliations: dict[tuple[str, str], list[dict[str, str | None]]] = defaultdict(list)
        for object_key, external_ids in raw_records_by_key.items():
            response = minio_client.get_object(config.minio_bucket, object_key)
            try:
                payload = response.read()
            finally:
                response.close()
                response.release_conn()
            checksum = hashlib.sha256(payload).hexdigest()
            if checksums_by_key.get(object_key) != checksum:
                raise RuntimeError(f"MinIO checksum mismatch while exporting {object_key}")
            extracted = _affiliations_by_record(source_name, payload)
            for external_id in external_ids:
                affiliations[(object_key, external_id)].extend(extracted.get(external_id, []))

        output_rows = []
        for item_id, row in grouped.items():
            row["external_record_ids"] = sorted(row["external_record_ids"])
            row["source_urls"] = sorted(row["source_urls"])
            row["raw_record_ids"] = sorted(row["raw_record_ids"])
            row["raw_object_keys"] = sorted(row["raw_object_keys"])
            row["raw_checksums"] = sorted(row["raw_checksums"])
            row["author_names_json"] = json.dumps(authors[item_id], ensure_ascii=False)
            row["topic_names_json"] = json.dumps(topics[item_id], ensure_ascii=False)
            row["references_json"] = json.dumps(references[item_id], ensure_ascii=False)
            affiliation_rows = []
            seen_affiliations = set()
            for object_key, external_id in raw_keys_by_item[item_id]:
                for affiliation in affiliations[(object_key, external_id)]:
                    encoded = json.dumps(affiliation, ensure_ascii=False, sort_keys=True)
                    if encoded not in seen_affiliations:
                        seen_affiliations.add(encoded)
                        affiliation_rows.append(affiliation)
            row["institution_affiliations_json"] = json.dumps(
                affiliation_rows, ensure_ascii=False
            )
            for key in ("external_record_ids", "source_urls", "raw_record_ids", "raw_object_keys", "raw_checksums"):
                row[key + "_json"] = json.dumps(row.pop(key), ensure_ascii=False)
            output_rows.append(row)

        watermark = max(
            (row["last_seen_at"].isoformat() for row in output_rows if row["last_seen_at"]),
            default=None,
        )

    source_slug = "openalex" if source_name == "OpenAlex" else "arxiv"
    output_path = ROOT / "data" / "parquet" / f"{source_slug}_research_items.parquet"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(".parquet.tmp")
    table = pa.Table.from_pylist(output_rows)
    pq.write_table(table, temporary_path, compression="zstd")
    temporary_path.replace(output_path)

    with duckdb.connect(database=":memory:") as warehouse:
        count, distinct_count, synthetic_count = warehouse.execute(
            """
            SELECT count(*), count(DISTINCT item_id),
                   count(*) FILTER (WHERE canonical_url LIKE 'https://synthetic.chanakya.invalid/%')
            FROM read_parquet(?)
            """,
            [str(output_path)],
        ).fetchone()
    if count != distinct_count or synthetic_count:
        raise RuntimeError(
            f"DuckDB export validation failed for {source_name}: "
            f"rows={count}, distinct_items={distinct_count}, synthetic_rows={synthetic_count}"
        )
    return {
        "path": output_path,
        "rows": count,
        "distinct_items": distinct_count,
        "watermark": watermark,
        "columns": table.column_names,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
