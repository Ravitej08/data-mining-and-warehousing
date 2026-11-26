from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from .common import Config
from .models import RawPage, SourceBatch


SOURCE = "arXiv"
BASE_URL = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
CATEGORIES = (
    "cat:cs.AI OR cat:cs.CL OR cat:cs.LG OR cat:cs.CV OR "
    "cat:eess.SP OR cat:q-bio.GN OR cat:q-bio.QM OR "
    "cat:math.ST OR cat:stat.ML OR cat:physics.soc-ph OR cat:econ.GN"
)


def _parse_feed(content: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(content)
    records: list[dict[str, Any]] = []
    for entry in root.findall(f"{ATOM}entry"):
        authors = [
            author.findtext(f"{ATOM}name", default="").strip()
            for author in entry.findall(f"{ATOM}author")
        ]
        categories = [
            category.attrib["term"]
            for category in entry.findall(f"{ATOM}category")
            if category.attrib.get("term")
        ]
        records.append(
            {
                "id": entry.findtext(f"{ATOM}id", default="").strip(),
                "title": entry.findtext(f"{ATOM}title", default="").strip(),
                "summary": entry.findtext(f"{ATOM}summary", default="").strip(),
                "published": entry.findtext(f"{ATOM}published"),
                "updated": entry.findtext(f"{ATOM}updated"),
                "authors": authors,
                "categories": categories,
                "doi": entry.findtext(f"{ARXIV}doi"),
                "journal_ref": entry.findtext(f"{ARXIV}journal_ref"),
            }
        )
    return records


def fetch(config: Config, limit: int, watermark: str | None) -> SourceBatch:
    if not 1 <= limit <= 2000:
        raise ValueError("arXiv limit must be between 1 and 2000.")
    query = CATEGORIES
    if watermark:
        submitted_since = date.fromisoformat(watermark[:10]) - timedelta(days=2)
        submitted_through = datetime.now(timezone.utc).date()
        query = (
            f"({CATEGORIES}) AND submittedDate:"
            f"[{submitted_since:%Y%m%d}0000 TO {submitted_through:%Y%m%d}2359]"
        )

    pages: list[RawPage] = []
    fetched_count = 0
    start = 0
    timeout = httpx.Timeout(config.http_timeout)
    headers = {"User-Agent": "ChanakyaResearchCommons/1.0", "Accept-Encoding": "identity"}
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        while fetched_count < limit:
            if pages:
                time.sleep(max(3.0, config.arxiv_delay))
            count = min(2000, limit - fetched_count)
            response = client.get(
                BASE_URL,
                params={
                    "search_query": query,
                    "start": start,
                    "max_results": count,
                    "sortBy": "submittedDate",
                    "sortOrder": "descending",
                },
                headers=headers,
            )
            response.raise_for_status()
            body = response.content
            records = _parse_feed(body)
            pages.append(RawPage(SOURCE, len(pages) + 1, body, "application/atom+xml", records))
            fetched_count += len(records)
            start += len(records)
            if not records or len(records) < count:
                break

    watermark_values = [
        str(row.get("published"))[:10]
        for page in pages
        for row in page.records
        if row.get("published")
    ]
    return SourceBatch(
        source=SOURCE,
        pages=pages,
        papers=[],
        fetched_count=fetched_count,
        rejected_count=sum(1 for page in pages for row in page.records if not row.get("id") or not row.get("title")),
        watermark=max(watermark_values, default=watermark),
    )
