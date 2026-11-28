from __future__ import annotations

from typing import Literal

import psycopg
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .database import connect_postgres
from .embedding_model import encode_texts
from .normalization import (
    normalize_arxiv_id,
    normalize_doi,
    normalize_openalex_id,
    normalize_title,
)


class SearchWeights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keyword: float = Field(default=0.40, ge=0, le=1)
    semantic: float = Field(default=0.40, ge=0, le=1)
    exact: float = Field(default=0.15, ge=0, le=1)
    metadata: float = Field(default=0.05, ge=0, le=1)

    @model_validator(mode="after")
    def require_positive_total(self) -> "SearchWeights":
        if self.keyword + self.semantic + self.exact + self.metadata <= 0:
            raise ValueError("At least one search weight must be greater than zero")
        return self


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    mode: Literal["keyword", "semantic", "hybrid"] = "hybrid"
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=1000)
    weights: SearchWeights = Field(default_factory=SearchWeights)
    user_id: str | None = None

    @field_validator("query")
    @classmethod
    def reject_blank_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query must contain non-whitespace characters")
        return value


_ITEM_FIELDS = """
    ri.item_id::text AS item_id,
    ri.title,
    ri.abstract,
    ri.publication_date,
    ri.doi,
    ri.arxiv_id,
    ri.canonical_url,
    ri.citation_count,
    ri.publisher,
    coalesce((
        SELECT jsonb_agg(
            jsonb_build_object('author_id', author.author_id, 'name', author.full_name)
            ORDER BY item_author.author_order
        )
        FROM item_authors item_author
        JOIN authors author ON author.author_id = item_author.author_id
        WHERE item_author.item_id = ri.item_id
    ), '[]'::jsonb) AS authors,
    coalesce((
        SELECT jsonb_agg(
            jsonb_build_object(
                'source', source.source_name,
                'external_id', item_source.external_record_id,
                'url', item_source.source_url
            )
            ORDER BY source.source_name, item_source.external_record_id
        )
        FROM research_item_sources item_source
        JOIN ingestion_sources source ON source.source_id = item_source.source_id
        WHERE item_source.item_id = ri.item_id
    ), '[]'::jsonb) AS sources
"""

_SYNTHETIC_PUBLISHER = "Chanakya Synthetic Fixture (not a real publication)"
_RRF_K = 60
_HYBRID_POOL_MAX = 2000


def _exact_identifier(query: str) -> tuple[str | None, str | None, str | None]:
    return (
        normalize_doi(query),
        normalize_arxiv_id(query),
        normalize_openalex_id(query),
    )


def _keyword_rows(
    conn: psycopg.Connection, query: str, limit: int, offset: int
) -> list[dict]:
    doi, arxiv_id, openalex_id = _exact_identifier(query)
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, true)",
            ("0.20",),
        )
        cursor.execute(
            f"""
            WITH search_query AS (
                SELECT websearch_to_tsquery('english', %s) AS tsquery,
                       %s::text AS doi,
                       %s::text AS arxiv_id,
                       %s::text AS openalex_id,
                       lower(trim(%s)) AS exact_title
            )
            SELECT {_ITEM_FIELDS},
                   ts_rank_cd(ri.search_vector, search_query.tsquery) AS keyword_score,
                   similarity(ri.title, %s) AS title_similarity,
                   CASE WHEN
                       (search_query.doi <> '' AND lower(coalesce(ri.doi, '')) = search_query.doi)
                       OR (search_query.arxiv_id <> ''
                           AND lower(coalesce(ri.arxiv_id, '')) = search_query.arxiv_id)
                       OR (search_query.openalex_id <> '' AND EXISTS (
                           SELECT 1
                           FROM research_item_sources item_source
                           JOIN ingestion_sources source ON source.source_id = item_source.source_id
                           WHERE item_source.item_id = ri.item_id
                             AND lower(source.source_name) = 'openalex'
                             AND upper(regexp_replace(item_source.external_record_id, '^.*/', ''))
                                 = search_query.openalex_id
                       ))
                       THEN true ELSE false
                   END AS exact_identifier,
                   lower(trim(ri.title)) = search_query.exact_title AS exact_title
            FROM research_items ri
            CROSS JOIN search_query
            WHERE ri.merged_into_item_id IS NULL
              AND (
                  ri.search_vector @@ search_query.tsquery
                  OR ri.title %% %s
                  OR lower(trim(ri.title)) = search_query.exact_title
                  OR (search_query.doi <> '' AND lower(coalesce(ri.doi, '')) = search_query.doi)
                  OR (search_query.arxiv_id <> ''
                      AND lower(coalesce(ri.arxiv_id, '')) = search_query.arxiv_id)
                  OR (search_query.openalex_id <> '' AND EXISTS (
                      SELECT 1
                      FROM research_item_sources item_source
                      JOIN ingestion_sources source ON source.source_id = item_source.source_id
                      WHERE item_source.item_id = ri.item_id
                        AND lower(source.source_name) = 'openalex'
                        AND upper(regexp_replace(item_source.external_record_id, '^.*/', ''))
                            = search_query.openalex_id
                  ))
              )
            ORDER BY exact_identifier DESC, exact_title DESC,
                     keyword_score DESC, title_similarity DESC,
                     ri.publication_date DESC NULLS LAST, ri.item_id
            LIMIT %s OFFSET %s
            """,
            (
                query,
                doi or "",
                arxiv_id or "",
                openalex_id or "",
                query,
                query,
                query,
                limit,
                offset,
            ),
        )
        return cursor.fetchall()


def _semantic_rows(
    conn: psycopg.Connection,
    embedding: list[float],
    limit: int,
    offset: int,
) -> list[dict]:
    vector_literal = "[" + ",".join(f"{float(value):.8f}" for value in embedding) + "]"
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            f"""
            WITH query_embedding AS (SELECT %s::vector AS value)
            SELECT {_ITEM_FIELDS},
                   1 - (ri.embedding <=> query_embedding.value) AS semantic_score
            FROM research_items ri
            CROSS JOIN query_embedding
            WHERE ri.merged_into_item_id IS NULL
              AND ri.embedding IS NOT NULL
            ORDER BY ri.embedding <=> query_embedding.value, ri.item_id
            LIMIT %s OFFSET %s
            """,
            (vector_literal, limit, offset),
        )
        return cursor.fetchall()


def _metadata_quality(item: dict) -> float:
    score = 0.0
    if item["abstract"]:
        score += 0.50
    if item["authors"]:
        score += 0.20
    if item["publication_date"]:
        score += 0.15
    if item["sources"] or item["publisher"] == _SYNTHETIC_PUBLISHER:
        score += 0.15
    return score


def _format_result(item: dict, score: float, signals: dict) -> dict:
    return {
        "item_id": item["item_id"],
        "title": item["title"],
        "abstract": item["abstract"],
        "authors": item["authors"],
        "year": item["publication_date"].year if item["publication_date"] else None,
        "doi": item["doi"],
        "arxiv_id": item["arxiv_id"],
        "openalex_ids": [
            source["external_id"]
            for source in item["sources"]
            if source["source"].lower() == "openalex"
        ],
        "sources": item["sources"],
        "is_synthetic": item["publisher"] == _SYNTHETIC_PUBLISHER,
        "score": round(float(score), 6),
        "signals": signals,
    }


def search_with_connection(
    conn: psycopg.Connection,
    request: SearchRequest,
    query_embedding: list[float] | None = None,
) -> dict:
    if request.mode == "keyword":
        rows = _keyword_rows(conn, request.query, request.limit + 1, request.offset)
        has_more = len(rows) > request.limit
        page = rows[: request.limit]
        results = [
            _format_result(
                row,
                row["keyword_score"],
                {
                    "keyword_score": float(row["keyword_score"]),
                    "title_similarity": float(row["title_similarity"]),
                    "exact_identifier": row["exact_identifier"],
                    "exact_title": row["exact_title"],
                },
            )
            for row in page
        ]
        return {
            "query": request.query,
            "mode": request.mode,
            "limit": request.limit,
            "offset": request.offset,
            "has_more": has_more,
            "results": results,
        }

    if query_embedding is None:
        query_embedding = encode_texts([request.query])[0].tolist()
    if len(query_embedding) != 384:
        raise ValueError(f"Search embedding must have 384 dimensions, received {len(query_embedding)}")

    if request.mode == "semantic":
        rows = _semantic_rows(conn, query_embedding, request.limit + 1, request.offset)
        has_more = len(rows) > request.limit
        results = [
            _format_result(
                row,
                row["semantic_score"],
                {"semantic_similarity": float(row["semantic_score"])},
            )
            for row in rows[: request.limit]
        ]
        return {
            "query": request.query,
            "mode": request.mode,
            "limit": request.limit,
            "offset": request.offset,
            "has_more": has_more,
            "results": results,
        }

    candidate_limit = min(
        _HYBRID_POOL_MAX,
        max(100, request.offset + request.limit + 50),
    )
    keyword_rows = _keyword_rows(conn, request.query, candidate_limit, 0)
    semantic_rows = _semantic_rows(conn, query_embedding, candidate_limit, 0)
    combined: dict[str, dict] = {}
    keyword_rank: dict[str, int] = {}
    semantic_rank: dict[str, int] = {}
    for rank, row in enumerate(keyword_rows, start=1):
        combined[row["item_id"]] = row
        keyword_rank[row["item_id"]] = rank
    for rank, row in enumerate(semantic_rows, start=1):
        combined.setdefault(row["item_id"], row)
        semantic_rank[row["item_id"]] = rank

    weights = request.weights.model_dump()
    total_weight = sum(weights.values())
    weights = {name: value / total_weight for name, value in weights.items()}
    doi, arxiv_id, openalex_id = _exact_identifier(request.query)
    ranked: list[tuple[float, dict, dict]] = []
    for item_id, row in combined.items():
        exact_identifier = bool(
            (doi and (row["doi"] or "").lower() == doi)
            or (arxiv_id and (row["arxiv_id"] or "").lower() == arxiv_id)
            or (
                openalex_id
                and any(
                    source["source"].lower() == "openalex"
                    and source["external_id"].rsplit("/", 1)[-1].upper() == openalex_id
                    for source in row["sources"]
                )
            )
        )
        exact_title = normalize_title(row["title"]) == normalize_title(request.query)
        metadata_quality = _metadata_quality(row)
        keyword_position = keyword_rank.get(item_id)
        semantic_position = semantic_rank.get(item_id)
        keyword_relevance = (
            (1 + _RRF_K) / (_RRF_K + keyword_position)
            if keyword_position is not None
            else 0.0
        )
        semantic_relevance = (
            (1 + _RRF_K) / (_RRF_K + semantic_position)
            if semantic_position is not None
            else 0.0
        )
        exact_relevance = 1.0 if exact_identifier or exact_title else 0.0
        score = (
            weights["keyword"] * keyword_relevance
            + weights["semantic"] * semantic_relevance
            + weights["exact"] * exact_relevance
            + weights["metadata"] * metadata_quality
        )
        signals = {
            "keyword_rank": keyword_position,
            "semantic_rank": semantic_position,
            "exact_identifier": exact_identifier,
            "exact_title": exact_title,
            "metadata_quality": round(metadata_quality, 4),
        }
        ranked.append((score, row, signals))

    ranked.sort(key=lambda result: (-result[0], result[1]["item_id"]))
    start = request.offset
    end = start + request.limit
    page = ranked[start : end + 1]
    return {
        "query": request.query,
        "mode": request.mode,
        "limit": request.limit,
        "offset": request.offset,
        "candidate_count": len(ranked),
        "has_more": len(page) > request.limit,
        "results": [
            _format_result(row, score, signals)
            for score, row, signals in page[: request.limit]
        ],
    }


def _record_search_event(conn: psycopg.Connection, request: SearchRequest, response: dict) -> str | None:
    results = response["results"]
    metadata = Jsonb(
        {
            "result_count": len(results),
            "panel": request.mode,
            "results_shown": [result["item_id"] for result in results],
        }
    )
    with conn.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO activity_events (user_id, event_type, search_query, metadata, occurred_at)
            VALUES (%s::uuid, 'search', %s, %s, now())
            RETURNING event_id::text
            """,
            (request.user_id, request.query, metadata),
        )
        row = cursor.fetchone()
        return row[0] if row else None


def search_research_items(request: SearchRequest) -> dict:
    try:
        with connect_postgres() as conn:
            response = search_with_connection(conn, request)
            query_event_id = _record_search_event(conn, request, response)
            if query_event_id:
                response["query_event_id"] = query_event_id
            return response
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Research search database is unavailable") from error


def search_people_hybrid(query: str, limit: int = 10, viewer_id: str | None = None) -> dict:
    embedding = encode_texts([query])[0].tolist()
    vector_literal = "[" + ",".join(f"{float(v):.8f}" for v in embedding) + "]"
    with connect_postgres() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT u.user_id::text AS user_id,
                   u.full_name,
                   u.role,
                   u.department_id::text AS department_id,
                   d.name AS department_name,
                   u.programme_id::text AS programme_id,
                   p.name AS programme_name,
                   u.research_interests_text,
                   u.bio,
                   (%s::uuid IS NOT NULL AND EXISTS (
                       SELECT 1 FROM user_follows uf WHERE uf.follower_id = %s::uuid AND uf.followed_id = u.user_id
                   )) AS is_following,
                   (CASE WHEN u.search_vector @@ websearch_to_tsquery('english', %s)
                         THEN ts_rank_cd(u.search_vector, websearch_to_tsquery('english', %s))
                         ELSE 0.0 END
                    + CASE WHEN u.full_name ILIKE '%%' || %s || '%%' THEN 0.4 ELSE 0.0 END
                    + CASE WHEN d.name ILIKE '%%' || %s || '%%' THEN 0.25 ELSE 0.0 END
                    + CASE WHEN u.embedding IS NOT NULL
                           THEN GREATEST(0.0, 1.0 - (u.embedding <=> %s::vector)) * 0.65
                           ELSE 0.0 END) AS score,
                   coalesce((
                       SELECT jsonb_agg(jsonb_build_object('topic_id', t.topic_id::text, 'name', t.name)
                                        ORDER BY t.name)
                       FROM user_interests ui JOIN topics t ON t.topic_id = ui.topic_id
                       WHERE ui.user_id = u.user_id
                   ), '[]'::jsonb) AS interests
            FROM users u
            LEFT JOIN departments d ON d.department_id = u.department_id
            LEFT JOIN programmes p ON p.programme_id = u.programme_id
            WHERE u.is_active = true
              AND (%s::uuid IS NULL OR u.user_id <> %s::uuid)
              AND (
                  u.search_vector @@ websearch_to_tsquery('english', %s)
                  OR u.full_name ILIKE '%%' || %s || '%%'
                  OR d.name ILIKE '%%' || %s || '%%'
                  OR u.research_interests_text ILIKE '%%' || %s || '%%'
                  OR EXISTS (
                      SELECT 1 FROM user_interests ui JOIN topics t ON t.topic_id = ui.topic_id
                      WHERE ui.user_id = u.user_id AND t.name ILIKE '%%' || %s || '%%'
                  )
                  OR (u.embedding IS NOT NULL AND (1.0 - (u.embedding <=> %s::vector)) >= 0.28)
              )
            ORDER BY score DESC, u.full_name
            LIMIT %s
            """,
            (
                viewer_id, viewer_id,
                query, query, query, query, vector_literal,
                viewer_id, viewer_id,
                query, query, query, query, query, vector_literal,
                limit,
            ),
        )
        rows = cur.fetchall()
    return {
        "query": query,
        "people": [
            {
                "user_id": r["user_id"],
                "full_name": r["full_name"],
                "role": r["role"],
                "department_id": r["department_id"],
                "department_name": r["department_name"],
                "programme_id": r["programme_id"],
                "programme_name": r["programme_name"],
                "research_interests_text": r["research_interests_text"],
                "bio": r["bio"],
                "is_following": bool(r["is_following"]),
                "interests": r["interests"] or [],
                "score": round(float(r["score"] or 0.0), 4),
            }
            for r in rows
        ],
    }
