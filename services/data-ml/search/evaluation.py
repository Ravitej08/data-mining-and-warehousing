from __future__ import annotations

import csv
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg.types.json import Jsonb

from .deduplication import AuthorCandidate, PAPER_METHODS, find_author_candidates
from .embedding_model import encode_texts
from .retrieval import SearchRequest, search_with_connection


SEARCH_DATASET_VERSION = "item_topics_v1"
GROUND_TRUTH_DIR = next(
    (
        parent / "data" / "ground-truth"
        for parent in Path(__file__).resolve().parents
        if (parent / "data" / "ground-truth").is_dir()
    ),
    None,
)
if GROUND_TRUTH_DIR is None:
    raise RuntimeError("The versioned data/ground-truth directory is not available")


def information_retrieval_metrics(
    result_ids: Iterable[str], relevant_ids: set[str], cutoff: int = 10
) -> dict[str, float]:
    ranked_ids = list(result_ids)
    if cutoff < 1:
        raise ValueError("cutoff must be positive")
    hits = [1 if item_id in relevant_ids else 0 for item_id in ranked_ids[:cutoff]]
    precision_at_5 = sum(hits[:5]) / 5
    precision_at_10 = sum(hits[:10]) / 10
    recall_at_10 = sum(hits[:10]) / len(relevant_ids) if relevant_ids else 0.0
    reciprocal_rank = next(
        (1 / rank for rank, hit in enumerate(hits, start=1) if hit),
        0.0,
    )
    dcg = sum(hit / math.log2(rank + 1) for rank, hit in enumerate(hits, start=1))
    ideal_hits = min(len(relevant_ids), cutoff)
    ideal_dcg = sum(
        1 / math.log2(rank + 1)
        for rank in range(1, ideal_hits + 1)
    )
    return {
        "precision@5": precision_at_5,
        "precision@10": precision_at_10,
        "recall@10": recall_at_10,
        "mrr": reciprocal_rank,
        "ndcg@10": dcg / ideal_dcg if ideal_dcg else 0.0,
    }


def _insert_evaluation_run(
    conn: psycopg.Connection,
    feature: str,
    algorithm: str,
    dataset_version: str,
    metrics: dict[str, float],
    details: dict,
    started_at: datetime,
) -> None:
    with conn.transaction():
        row = conn.execute(
            """
            INSERT INTO evaluation_runs
                (feature_name, algorithm_name, dataset_version, started_at, status, completed_at)
            VALUES (%s, %s, %s, %s, 'success', now())
            RETURNING evaluation_run_id
            """,
            (feature, algorithm, dataset_version, started_at),
        ).fetchone()
        run_id = row[0]
        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO evaluation_metrics
                    (evaluation_run_id, metric_name, metric_value, metric_details)
                VALUES (%s, %s, %s, %s)
                """,
                [
                    (run_id, name, value, Jsonb(details))
                    for name, value in metrics.items()
                ],
            )


def _load_search_judgments(conn: psycopg.Connection, query_limit: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT topic.name AS query,
               array_agg(DISTINCT item.item_id::text ORDER BY item.item_id::text) AS relevant_ids
        FROM topics topic
        JOIN item_topics assignment ON assignment.topic_id = topic.topic_id
        JOIN research_items item ON item.item_id = assignment.item_id
        WHERE item.merged_into_item_id IS NULL
          AND length(trim(topic.name)) > 1
        GROUP BY topic.topic_id, topic.name
        HAVING count(DISTINCT item.item_id) >= 5
        ORDER BY count(DISTINCT item.item_id) DESC, topic.name
        LIMIT %s
        """,
        (query_limit,),
    ).fetchall()
    return [
        {"query": row[0], "relevant_ids": set(row[1])}
        for row in rows
    ]


def evaluate_search(
    conn: psycopg.Connection, query_limit: int = 20
) -> dict[str, dict]:
    judgments = _load_search_judgments(conn, query_limit)
    if not judgments:
        raise RuntimeError("No topic-linked items are available for search evaluation")
    query_embeddings = encode_texts(
        [judgment["query"] for judgment in judgments],
        batch_size=16,
    )
    approaches = {
        "keyword": "postgres_fulltext_trgm_v1",
        "semantic": "minilm_l6_v2_cosine_v1",
        "hybrid": "rrf_exact_metadata_v1",
    }
    results: dict[str, dict] = {}
    total_judgments = sum(len(judgment["relevant_ids"]) for judgment in judgments)
    for mode, algorithm in approaches.items():
        started_at = datetime.now(timezone.utc)
        per_query = []
        for index, judgment in enumerate(judgments):
            embedding = query_embeddings[index].tolist() if mode != "keyword" else None
            response = search_with_connection(
                conn,
                SearchRequest(query=judgment["query"], mode=mode, limit=10),
                query_embedding=embedding,
            )
            per_query.append(
                information_retrieval_metrics(
                    (item["item_id"] for item in response["results"]),
                    judgment["relevant_ids"],
                )
            )
        averaged = {
            metric: sum(row[metric] for row in per_query) / len(per_query)
            for metric in per_query[0]
        }
        details = {
            "query_count": len(judgments),
            "relevance_judgments": total_judgments,
            "label_source": "item_topics links; weak metadata relevance proxy",
            "dataset_version": SEARCH_DATASET_VERSION,
            "cutoff": 10,
        }
        _insert_evaluation_run(
            conn,
            "F5_search",
            algorithm,
            SEARCH_DATASET_VERSION,
            averaged,
            details,
            started_at,
        )
        results[mode] = {
            "algorithm": algorithm,
            "query_count": len(judgments),
            "relevance_judgments": total_judgments,
            "metrics": {name: round(value, 6) for name, value in averaged.items()},
        }
    return results


def _load_pairs(filename: str, expected_key: str) -> list[dict]:
    path = GROUND_TRUTH_DIR / filename
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return [row for row in rows if row[expected_key].strip().lower() == "true"]


def evaluate_paper_deduplication(conn: psycopg.Connection) -> dict:
    started_at = datetime.now(timezone.utc)
    rows = _load_pairs(
        "v1_duplicate_paper_pairs.csv",
        "expected_duplicate",
    )
    expected = {
        tuple(sorted((row["item_a_id"], row["item_b_id"])))
        for row in rows
    }
    fixture_items = {item_id for pair in expected for item_id in pair}
    candidate_rows = conn.execute(
        """
        SELECT item_a_id::text, item_b_id::text
        FROM duplicate_candidates
        WHERE method = ANY(%s)
        """,
        (list(PAPER_METHODS),),
    ).fetchall()
    predicted = {
        tuple(sorted((left, right)))
        for left, right in candidate_rows
        if left in fixture_items and right in fixture_items
    }
    true_positives = len(expected & predicted)
    false_positives = len(predicted - expected)
    false_negatives = len(expected - predicted)
    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(expected) if expected else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    metrics = {
        "true_positives": float(true_positives),
        "false_positives": float(false_positives),
        "false_negatives": float(false_negatives),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }
    details = {
        "ground_truth_pairs": len(expected),
        "closed_world_item_count": len(fixture_items),
        "candidate_methods": list(PAPER_METHODS),
        "automatic_merges": 0,
    }
    _insert_evaluation_run(
        conn,
        "F5_dedup",
        "multi_signal_trgm_v1",
        "v1_duplicate_paper_pairs",
        metrics,
        details,
        started_at,
    )
    return {
        "ground_truth_pairs": len(expected),
        "evaluation_items": len(fixture_items),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def evaluate_author_matching(
    conn: psycopg.Connection, candidates: list[AuthorCandidate] | None = None
) -> dict:
    started_at = datetime.now(timezone.utc)
    rows = _load_pairs(
        "v1_author_name_variants.csv",
        "expected_same_author",
    )
    expected = {
        tuple(sorted((row["variant_author_id"], row["canonical_author_id"])))
        for row in rows
    }
    fixture_authors = {author_id for pair in expected for author_id in pair}
    matches = candidates if candidates is not None else find_author_candidates(conn)
    predicted = {
        tuple(sorted((candidate.author_a_id, candidate.author_b_id)))
        for candidate in matches
        if candidate.author_a_id in fixture_authors
        and candidate.author_b_id in fixture_authors
    }
    true_positives = len(expected & predicted)
    false_positives = len(predicted - expected)
    false_negatives = len(expected - predicted)
    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(expected) if expected else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    canonical_ids = {row["canonical_author_id"] for row in rows}
    candidate_canonicals: dict[str, set[str]] = {
        row["variant_author_id"]: set() for row in rows
    }
    for candidate in matches:
        if candidate.author_a_id in candidate_canonicals and candidate.author_b_id in canonical_ids:
            candidate_canonicals[candidate.author_a_id].add(candidate.author_b_id)
        if candidate.author_b_id in candidate_canonicals and candidate.author_a_id in canonical_ids:
            candidate_canonicals[candidate.author_b_id].add(candidate.author_a_id)
    ambiguous = sum(len(matches_for_variant) > 1 for matches_for_variant in candidate_canonicals.values())
    unresolved = sum(not matches_for_variant for matches_for_variant in candidate_canonicals.values())
    metrics = {
        "true_positives": float(true_positives),
        "false_positives": float(false_positives),
        "false_negatives": float(false_negatives),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "ambiguous_variants": float(ambiguous),
        "unresolved_variants": float(unresolved),
    }
    details = {
        "ground_truth_variants": len(expected),
        "closed_world_author_count": len(fixture_authors),
        "candidate_matches_total": len(matches),
        "ambiguous_variants": ambiguous,
        "unresolved_variants": unresolved,
        "automatic_merges": 0,
        "institution_data_available": False,
    }
    _insert_evaluation_run(
        conn,
        "F5_author_match",
        "normalized_initial_trgm_v1",
        "v1_author_name_variants",
        metrics,
        details,
        started_at,
    )
    return {
        "ground_truth_variants": len(expected),
        "candidate_matches_total": len(matches),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "ambiguous_variants": ambiguous,
        "unresolved_variants": unresolved,
        "automatic_merges": 0,
    }


def run_evaluation(conn: psycopg.Connection, query_limit: int = 20) -> dict:
    embedding_count = conn.execute(
        "SELECT count(*) FROM research_items WHERE embedding IS NOT NULL"
    ).fetchone()[0]
    if embedding_count == 0:
        raise RuntimeError("No research-item embeddings exist; run the corpus embedding script first")
    author_candidates = find_author_candidates(conn)
    return {
        "search": evaluate_search(conn, query_limit),
        "paper_deduplication": evaluate_paper_deduplication(conn),
        "author_matching": evaluate_author_matching(conn, author_candidates),
    }
