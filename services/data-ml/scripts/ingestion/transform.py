from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any
from urllib.parse import unquote, urlparse

from .models import ExternalAuthor, ExternalPaper, RawPage


_ARXIV_VERSION = re.compile(r"v\d+$", re.IGNORECASE)


def clean_text(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split())


def normalize_name(value: str) -> str:
    return clean_text(value).casefold()


def normalize_doi(value: Any) -> str | None:
    doi = clean_text(value).lower()
    if not doi:
        return None
    doi = re.sub(r"^(?:https?://)?(?:dx\.)?doi\.org/", "", doi)
    return doi.removeprefix("doi:").strip() or None


def normalize_arxiv_id(value: Any) -> str | None:
    raw = clean_text(value)
    if not raw:
        return None
    if raw.startswith("http"):
        raw = urlparse(raw).path.rsplit("/", 1)[-1]
    raw = unquote(raw).removeprefix("abs/")
    return _ARXIV_VERSION.sub("", raw).strip() or None


def _date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def reconstruct_openalex_abstract(index: Any) -> str:
    if not isinstance(index, dict):
        return ""
    positions: dict[int, str] = {}
    for word, offsets in index.items():
        if not isinstance(offsets, list):
            continue
        for offset in offsets:
            if isinstance(offset, int) and offset >= 0:
                positions[offset] = word
    return " ".join(positions[position] for position in range(max(positions, default=-1) + 1))


def transform_openalex(row: dict[str, Any], raw_checksum: str) -> ExternalPaper | None:
    raw_id = clean_text(row.get("id"))
    external_id = raw_id.rstrip("/").rsplit("/", 1)[-1]
    title = clean_text(row.get("title"))
    abstract = clean_text(reconstruct_openalex_abstract(row.get("abstract_inverted_index")))
    if not external_id or not title or not abstract:
        return None

    authors: list[ExternalAuthor] = []
    for authorship in row.get("authorships") or []:
        author = authorship.get("author") or {}
        name = clean_text(author.get("display_name"))
        if name:
            authors.append(ExternalAuthor(name, clean_text(author.get("id")) or None))

    topic_names = []
    for topic in row.get("topics") or []:
        name = clean_text(topic.get("display_name"))
        if name:
            topic_names.append(name)
    if not topic_names and isinstance(row.get("primary_topic"), dict):
        name = clean_text(row["primary_topic"].get("display_name"))
        if name:
            topic_names.append(name)

    location = row.get("primary_location") or {}
    source = location.get("source") or {}
    cited_ids = []
    for referenced in row.get("referenced_works") or []:
        ref_id = clean_text(referenced).rstrip("/").rsplit("/", 1)[-1]
        if ref_id:
            cited_ids.append(ref_id)

    publication_date = _date(row.get("publication_date"))
    doi = normalize_doi(row.get("doi"))
    return ExternalPaper(
        source="OpenAlex",
        external_id=external_id,
        raw_checksum=raw_checksum,
        title=title,
        abstract=abstract,
        publication_date=publication_date,
        doi=doi,
        arxiv_id=None,
        source_url=raw_id,
        authors=authors,
        topics=list(dict.fromkeys(topic_names)),
        referenced_ids=list(dict.fromkeys(cited_ids)),
        citation_count=max(0, int(row.get("cited_by_count") or 0)),
        publisher=clean_text(source.get("host_organization_name") or source.get("display_name")) or "OpenAlex",
        journal_name=clean_text(source.get("display_name")) or None,
        language=clean_text(row.get("language")) or None,
        watermark_value=publication_date.isoformat() if publication_date else None,
    )


def transform_arxiv(row: dict[str, Any], raw_checksum: str) -> ExternalPaper | None:
    source_url = clean_text(row.get("id"))
    arxiv_id = normalize_arxiv_id(source_url)
    title = clean_text(row.get("title"))
    abstract = clean_text(row.get("summary"))
    if not arxiv_id or not title or not abstract:
        return None
    authors = [
        ExternalAuthor(clean_text(name))
        for name in row.get("authors", [])
        if clean_text(name)
    ]
    published = _date(row.get("published"))
    doi = normalize_doi(row.get("doi"))
    return ExternalPaper(
        source="arXiv",
        external_id=arxiv_id,
        raw_checksum=raw_checksum,
        title=title,
        abstract=abstract,
        publication_date=published,
        doi=doi,
        arxiv_id=arxiv_id,
        source_url=f"https://arxiv.org/abs/{arxiv_id}",
        authors=authors,
        topics=list(dict.fromkeys(clean_text(category) for category in row.get("categories", []) if clean_text(category))),
        citation_count=0,
        publisher="arXiv",
        journal_name=clean_text(row.get("journal_ref")) or None,
        language="en",
        watermark_value=published.isoformat() if published else None,
    )


def transform_pages(pages: list[RawPage], limit: int) -> tuple[list[ExternalPaper], int]:
    records: list[ExternalPaper] = []
    rejected = 0
    seen = set()
    transform = transform_openalex if pages and pages[0].source == "OpenAlex" else transform_arxiv
    for page in pages:
        import hashlib

        checksum = hashlib.sha256(page.content).hexdigest()
        for raw_record in page.records:
            paper = transform(raw_record, checksum)
            if paper is None:
                rejected += 1
                continue
            dedupe_key = (paper.external_id, paper.doi, paper.arxiv_id)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            records.append(paper)
            if len(records) >= limit:
                return records, rejected
    return records, rejected
