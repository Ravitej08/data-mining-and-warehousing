from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass
class RawPage:
    source: str
    ordinal: int
    content: bytes
    content_type: str
    records: list[dict[str, Any]]


@dataclass
class ExternalAuthor:
    full_name: str
    external_id: str | None = None


@dataclass
class ExternalPaper:
    source: str
    external_id: str
    raw_checksum: str
    title: str
    abstract: str
    publication_date: date | None
    doi: str | None
    arxiv_id: str | None
    source_url: str
    authors: list[ExternalAuthor] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    referenced_ids: list[str] = field(default_factory=list)
    citation_count: int = 0
    publisher: str | None = None
    journal_name: str | None = None
    language: str | None = None
    watermark_value: str | None = None


@dataclass
class SourceBatch:
    source: str
    pages: list[RawPage]
    papers: list[ExternalPaper]
    fetched_count: int
    rejected_count: int
    watermark: str | None
