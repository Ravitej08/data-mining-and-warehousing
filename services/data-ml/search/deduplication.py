from __future__ import annotations

from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

from .normalization import author_name_features, normalize_author_name


PAPER_METHODS = (
    "doi_exact",
    "arxiv_exact",
    "openalex_exact",
    "title_exact",
    "title_author",
    "title_topic",
)


@dataclass(frozen=True)
class AuthorCandidate:
    author_a_id: str
    author_b_id: str
    author_a_name: str
    author_b_name: str
    similarity: float
    method: str


def generate_paper_candidates(conn: psycopg.Connection) -> dict[str, int]:
    insert = """
        INSERT INTO duplicate_candidates (item_a_id, item_b_id, similarity, method)
        SELECT LEAST(pair.item_a_id, pair.item_b_id),
               GREATEST(pair.item_a_id, pair.item_b_id),
               pair.similarity,
               pair.method
        FROM ({pairs}) AS pair
        WHERE pair.item_a_id <> pair.item_b_id
        ON CONFLICT (item_a_id, item_b_id, method) DO NOTHING
    """
    identifier_pairs = """
        SELECT a.item_id AS item_a_id, b.item_id AS item_b_id,
               1.0::numeric AS similarity, 'doi_exact'::varchar AS method
        FROM research_items a
        JOIN research_items b
          ON lower(regexp_replace(
                 regexp_replace(trim(a.doi), '^(https?://)?(dx\\.)?doi\\.org/', '', 'i'),
                 '^doi:\\s*', '', 'i'
             )) = lower(regexp_replace(
                 regexp_replace(trim(b.doi), '^(https?://)?(dx\\.)?doi\\.org/', '', 'i'),
                 '^doi:\\s*', '', 'i'
             ))
         AND a.item_id < b.item_id
        WHERE a.doi IS NOT NULL
        UNION ALL
        SELECT a.item_id, b.item_id, 1.0::numeric, 'arxiv_exact'::varchar
        FROM research_items a
        JOIN research_items b
          ON lower(regexp_replace(
                 regexp_replace(
                     regexp_replace(trim(a.arxiv_id), '^(https?://)?arxiv\\.org/(abs|pdf)/', '', 'i'),
                     '^arxiv:\\s*', '', 'i'
                 ),
                 '(\\.pdf)?v[0-9]+$', '', 'i'
             )) = lower(regexp_replace(
                 regexp_replace(
                     regexp_replace(trim(b.arxiv_id), '^(https?://)?arxiv\\.org/(abs|pdf)/', '', 'i'),
                     '^arxiv:\\s*', '', 'i'
                 ),
                 '(\\.pdf)?v[0-9]+$', '', 'i'
             ))
         AND a.item_id < b.item_id
        WHERE a.arxiv_id IS NOT NULL
        UNION ALL
        SELECT a.item_id, b.item_id, 1.0::numeric, 'openalex_exact'::varchar
        FROM research_item_sources a
        JOIN research_item_sources b ON
          upper(regexp_replace(a.external_record_id, '^.*/', ''))
              = upper(regexp_replace(b.external_record_id, '^.*/', ''))
          AND a.item_id < b.item_id
        JOIN ingestion_sources source ON source.source_id = a.source_id
        JOIN ingestion_sources other_source ON other_source.source_id = b.source_id
        WHERE lower(source.source_name) = 'openalex'
          AND lower(other_source.source_name) = 'openalex'
    """
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(insert.format(pairs=identifier_pairs))

        cursor.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, true)",
            ("0.58",),
        )
        cursor.execute(
            """
            WITH title_pairs AS (
                SELECT a.item_id AS item_a_id, b.item_id AS item_b_id,
                       similarity(a.title, b.title) AS title_similarity,
                       CASE WHEN a.publication_date IS NOT NULL
                                  AND b.publication_date IS NOT NULL
                                  AND date_part('year', a.publication_date)
                                      = date_part('year', b.publication_date)
                            THEN 1.0 ELSE 0.0 END AS same_year
                FROM research_items a
                JOIN research_items b
                  ON a.item_id < b.item_id AND b.title % a.title
                WHERE a.merged_into_item_id IS NULL
                  AND b.merged_into_item_id IS NULL
            ),
            author_counts AS (
                SELECT item_id, count(*)::float AS author_count
                FROM item_authors
                GROUP BY item_id
            ),
            common_authors AS (
                SELECT a.item_id AS item_a_id, b.item_id AS item_b_id,
                       count(*)::float AS common_count
                FROM item_authors a
                JOIN item_authors b
                  ON a.author_id = b.author_id AND a.item_id < b.item_id
                GROUP BY a.item_id, b.item_id
            ),
            topic_counts AS (
                SELECT item_id, count(*)::float AS topic_count
                FROM item_topics
                GROUP BY item_id
            ),
            common_topics AS (
                SELECT a.item_id AS item_a_id, b.item_id AS item_b_id,
                       count(*)::float AS common_count
                FROM item_topics a
                JOIN item_topics b
                  ON a.topic_id = b.topic_id AND a.item_id < b.item_id
                GROUP BY a.item_id, b.item_id
            ),
            scored AS (
                SELECT pair.item_a_id, pair.item_b_id, pair.title_similarity,
                       coalesce(common.common_count, 0.0)
                         / greatest(coalesce(count_a.author_count, 0.0)
                                  + coalesce(count_b.author_count, 0.0)
                                  - coalesce(common.common_count, 0.0), 1.0) AS author_jaccard,
                       coalesce(common_topic.common_count, 0.0)
                         / greatest(coalesce(topic_a.topic_count, 0.0)
                                  + coalesce(topic_b.topic_count, 0.0)
                                  - coalesce(common_topic.common_count, 0.0), 1.0) AS topic_jaccard,
                       pair.same_year
                FROM title_pairs pair
                LEFT JOIN common_authors common
                  ON common.item_a_id = pair.item_a_id
                 AND common.item_b_id = pair.item_b_id
                LEFT JOIN author_counts count_a ON count_a.item_id = pair.item_a_id
                LEFT JOIN author_counts count_b ON count_b.item_id = pair.item_b_id
                LEFT JOIN common_topics common_topic
                  ON common_topic.item_a_id = pair.item_a_id
                 AND common_topic.item_b_id = pair.item_b_id
                LEFT JOIN topic_counts topic_a ON topic_a.item_id = pair.item_a_id
                LEFT JOIN topic_counts topic_b ON topic_b.item_id = pair.item_b_id
            )
            INSERT INTO duplicate_candidates (item_a_id, item_b_id, similarity, method)
            SELECT item_a_id, item_b_id,
                   CASE WHEN title_similarity = 1.0 THEN 1.0
                        WHEN title_similarity >= 0.92
                             AND (author_jaccard >= 0.25
                                  OR (same_year = 1.0 AND title_similarity >= 0.97))
                          THEN 0.8 * title_similarity + 0.15 * author_jaccard
                               + 0.05 * same_year
                        ELSE 0.65 * title_similarity + 0.25 * topic_jaccard
                             + 0.10 * same_year
                   END,
                   CASE WHEN title_similarity = 1.0 THEN 'title_exact'
                        WHEN title_similarity >= 0.92
                             AND (author_jaccard >= 0.25
                                  OR (same_year = 1.0 AND title_similarity >= 0.97))
                          THEN 'title_author'
                        ELSE 'title_topic'
                   END
            FROM scored
            WHERE title_similarity = 1.0
               OR (title_similarity >= 0.92
                   AND (author_jaccard >= 0.25
                        OR (same_year = 1.0 AND title_similarity >= 0.97)))
               OR (title_similarity >= 0.58 AND topic_jaccard >= 0.50)
            ON CONFLICT (item_a_id, item_b_id, method) DO NOTHING
            """
        )
        cursor.execute(
            """
            SELECT method, count(*) AS candidate_count
            FROM duplicate_candidates
            WHERE method = ANY(%s)
            GROUP BY method
            ORDER BY method
            """,
            (list(PAPER_METHODS),),
        )
        counts = {row["method"]: row["candidate_count"] for row in cursor.fetchall()}
    return {method: counts.get(method, 0) for method in PAPER_METHODS}


def find_author_candidates(conn: psycopg.Connection) -> list[AuthorCandidate]:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, true)",
            ("0.25",),
        )
        cursor.execute(
            """
            SELECT a.author_id::text AS author_a_id,
                   b.author_id::text AS author_b_id,
                   a.full_name AS author_a_name,
                   b.full_name AS author_b_name,
                   similarity(a.normalized_name, b.normalized_name) AS trigram_similarity
            FROM authors a
            JOIN LATERAL (
                SELECT candidate.author_id, candidate.full_name, candidate.normalized_name
                FROM authors candidate
                WHERE candidate.author_id > a.author_id
                  AND candidate.normalized_name % a.normalized_name
            ) b ON true
            ORDER BY a.author_id, b.author_id
            """
        )
        rows = cursor.fetchall()

    candidates: list[AuthorCandidate] = []
    for row in rows:
        name_a = normalize_author_name(row["author_a_name"])
        name_b = normalize_author_name(row["author_b_name"])
        features_a = author_name_features(row["author_a_name"])
        features_b = author_name_features(row["author_b_name"])
        if name_a == name_b:
            similarity, method = 1.0, "exact_normalized_name"
        elif features_a and features_b and features_a == features_b:
            abbreviated = any(
                len(name.split()[0]) == 1
                for name in (name_a, name_b)
            )
            similarity = 0.95 if abbreviated else 0.78 + 0.2 * row["trigram_similarity"]
            method = "initial_surname" if abbreviated else "same_surname_initial"
        else:
            continue
        candidates.append(
            AuthorCandidate(
                author_a_id=row["author_a_id"],
                author_b_id=row["author_b_id"],
                author_a_name=row["author_a_name"],
                author_b_name=row["author_b_name"],
                similarity=float(similarity),
                method=method,
            )
        )
    return candidates


def paper_candidate_summary(conn: psycopg.Connection) -> dict[str, int]:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT CASE
                     WHEN similarity >= 0.98 THEN 'high'
                     WHEN similarity >= 0.85 THEN 'likely'
                     ELSE 'review'
                   END AS confidence,
                   count(*) AS candidate_count
            FROM duplicate_candidates
            WHERE method = ANY(%s)
            GROUP BY confidence
            """,
            (list(PAPER_METHODS),),
        )
        return {row["confidence"]: row["candidate_count"] for row in cursor.fetchall()}
