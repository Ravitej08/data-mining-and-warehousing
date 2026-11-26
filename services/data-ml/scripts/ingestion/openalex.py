from __future__ import annotations

import json
import math
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from .common import Config
from .models import RawPage, SourceBatch


SOURCE = "OpenAlex"
BASE_URL = "https://api.openalex.org/works"
SEARCH_AREAS = (
    "machine learning",
    "wireless sensor networks",
    "biotechnology bioinformatics",
    "climate change renewable energy",
    "statistics optimization",
    "digital humanities research policy",
)
SELECT_FIELDS = ",".join(
    (
        "id",
        "doi",
        "title",
        "abstract_inverted_index",
        "publication_date",
        "authorships",
        "topics",
        "primary_topic",
        "referenced_works",
        "cited_by_count",
        "language",
        "primary_location",
        "updated_date",
    )
)


def _request(
    client: httpx.Client,
    config: Config,
    search: str,
    page_number: int,
    per_page: int,
    since: date | None,
) -> tuple[bytes, list[dict[str, Any]]]:
    filters = ["type:article", "is_oa:true", "has_abstract:true"]
    if since:
        filters.append(f"from_publication_date:{since.isoformat()}")
    params: dict[str, Any] = {
        "search": search,
        "filter": ",".join(filters),
        "sort": "publication_date:desc",
        "per_page": per_page,
        "page": page_number,
        "select": SELECT_FIELDS,
    }
    if config.mailto:
        params["mailto"] = config.mailto
    user_agent = "ChanakyaResearchCommons/1.0"
    if config.mailto:
        user_agent += f" (mailto:{config.mailto})"
    headers = {"User-Agent": user_agent, "Accept-Encoding": "identity"}
    if config.openalex_api_key:
        headers["Authorization"] = f"Bearer {config.openalex_api_key}"

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = client.get(BASE_URL, params=params, headers=headers)
            response.raise_for_status()
            body = response.content
            payload = json.loads(body)
            results = payload.get("results")
            if not isinstance(results, list):
                raise ValueError("OpenAlex returned a response without a results array.")
            return body, results
        except (httpx.HTTPError, json.JSONDecodeError, ValueError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2**attempt)
    raise RuntimeError(f"OpenAlex request failed: {last_error}") from last_error


def fetch(config: Config, limit: int, watermark: str | None) -> SourceBatch:
    if not 1 <= limit <= 2000:
        raise ValueError("OpenAlex limit must be between 1 and 2000.")
    today = datetime.now(timezone.utc).date()
    watermark_date = date.fromisoformat(watermark) if watermark else None
    if watermark_date and watermark_date > today:
        watermark_date = today
    since = watermark_date - timedelta(days=2) if watermark_date else None
    per_page = min(100, max(1, math.ceil(limit / len(SEARCH_AREAS))))
    pages: list[RawPage] = []
    seen_ids: set[str] = set()
    fetched_count = 0
    page_numbers = [1] * len(SEARCH_AREAS)
    exhausted = [False] * len(SEARCH_AREAS)
    timeout = httpx.Timeout(config.http_timeout)

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        while len(seen_ids) < limit and not all(exhausted):
            made_request = False
            for index, search in enumerate(SEARCH_AREAS):
                if exhausted[index] or len(seen_ids) >= limit:
                    continue
                if made_request:
                    time.sleep(0.2)
                body, results = _request(
                    client,
                    config,
                    search,
                    page_numbers[index],
                    per_page,
                    since,
                )
                made_request = True
                ordinal = len(pages) + 1
                pages.append(RawPage(SOURCE, ordinal, body, "application/json", results))
                fetched_count += len(results)
                page_numbers[index] += 1
                if len(results) < per_page:
                    exhausted[index] = True
                for result in results:
                    external_id = str(result.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
                    if external_id:
                        seen_ids.add(external_id)
                if len(seen_ids) >= limit:
                    break

    rejected = sum(1 for page in pages for result in page.records if not result.get("id") or not result.get("title"))
    watermark_values = [
        str(row.get("publication_date"))
        for page in pages
        for row in page.records
        if row.get("publication_date") and str(row["publication_date"])[:10] <= today.isoformat()
    ]
    return SourceBatch(
        source=SOURCE,
        pages=pages,
        papers=[],
        fetched_count=fetched_count,
        rejected_count=rejected,
        watermark=max(watermark_values, default=watermark),
    )
