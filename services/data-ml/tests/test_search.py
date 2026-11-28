from __future__ import annotations

import unittest
from unittest.mock import MagicMock, Mock

from search.evaluation import information_retrieval_metrics
from search.normalization import (
    author_name_features,
    normalize_arxiv_id,
    normalize_doi,
    normalize_openalex_id,
    normalize_title,
)
from search.retrieval import SearchRequest, _record_search_event


class NormalizationTests(unittest.TestCase):
    def test_normalizes_external_identifiers(self) -> None:
        self.assertEqual(normalize_doi("https://doi.org/10.1234/ABC.1"), "10.1234/abc.1")
        self.assertEqual(normalize_arxiv_id("https://arxiv.org/abs/2501.01234v2"), "2501.01234")
        self.assertEqual(normalize_openalex_id("https://openalex.org/w12345"), "W12345")
        self.assertIsNone(normalize_openalex_id("not an OpenAlex ID"))

    def test_normalizes_titles_and_author_initials(self) -> None:
        self.assertEqual(normalize_title("Café-based Methods: A Study!"), "cafe based methods a study")
        self.assertEqual(author_name_features("A. Bhat"), ("a", "bhat"))
        self.assertEqual(author_name_features("Aarav Bhat"), ("a", "bhat"))


class RetrievalMetricTests(unittest.TestCase):
    def test_computes_binary_rank_metrics(self) -> None:
        metrics = information_retrieval_metrics(
            ["irrelevant", "relevant-a", "irrelevant-2", "relevant-b"],
            {"relevant-a", "relevant-b", "relevant-c"},
        )
        self.assertAlmostEqual(metrics["precision@5"], 0.4)
        self.assertAlmostEqual(metrics["precision@10"], 0.2)
        self.assertAlmostEqual(metrics["recall@10"], 2 / 3)
        self.assertAlmostEqual(metrics["mrr"], 0.5)
        self.assertGreater(metrics["ndcg@10"], 0)

    def test_rejects_blank_queries_and_zero_weights(self) -> None:
        with self.assertRaises(ValueError):
            SearchRequest(query="   ")
        with self.assertRaises(ValueError):
            SearchRequest(
                query="research",
                weights={"keyword": 0, "semantic": 0, "exact": 0, "metadata": 0},
            )


class SearchActivityTests(unittest.TestCase):
    def test_records_successful_search_with_existing_event_metadata(self) -> None:
        cursor = Mock()
        cursor_context = MagicMock()
        cursor_context.__enter__.return_value = cursor
        connection = Mock()
        connection.cursor.return_value = cursor_context
        cursor.fetchone.return_value = ("event-id",)
        request = SearchRequest(
            query="computational biology",
            mode="hybrid",
            user_id="e9465667-16ad-41bd-b16a-21bec5057a6a",
        )
        response = {
            "results": [
                {"item_id": "paper-a"},
                {"item_id": "paper-b"},
            ]
        }

        event_id = _record_search_event(connection, request, response)

        statement, parameters = cursor.execute.call_args.args
        self.assertIn("INSERT INTO activity_events", statement)
        self.assertEqual(parameters[0], request.user_id)
        self.assertEqual(parameters[1], "computational biology")
        self.assertEqual(
            parameters[2].obj,
            {
                "result_count": 2,
                "panel": "hybrid",
                "results_shown": ["paper-a", "paper-b"],
            },
        )
        self.assertEqual(event_id, "event-id")


if __name__ == "__main__":
    unittest.main()
