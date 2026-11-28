from __future__ import annotations

import unittest

from recommendations.service import recommend_papers_for_user, recommend_people_for_user


class _Cursor:
    def __init__(self, responses: list[tuple[object, list[dict]]]) -> None:
        self.responses = responses
        self.index = -1
        self.statement = ""

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def execute(self, statement: str, _parameters=()) -> None:
        self.statement = statement
        self.index += 1

    def fetchone(self):
        return self.responses[self.index][0]

    def fetchall(self):
        return self.responses[self.index][1]


class _Connection:
    def __init__(self, responses: list[tuple[object, list[dict]]]) -> None:
        self.cursor_instance = _Cursor(responses)

    def cursor(self, **_kwargs):
        return self.cursor_instance


def _paper(item_id: str, *, saves: int, citations: int, topics: list[dict] | None = None) -> dict:
    return {
        "item_id": item_id,
        "title": f"Research {item_id}",
        "abstract": "An abstract for a real research paper.",
        "doi": None,
        "arxiv_id": None,
        "canonical_url": None,
        "publication_date": None,
        "publisher": "Research Publisher",
        "citation_count": citations,
        "is_synthetic": False,
        "content_sim": 0,
        "save_count": saves,
        "authors": [],
        "topics": topics or [],
    }


class PaperRecommendationTests(unittest.TestCase):
    def test_new_user_gets_popularity_and_citation_fallback(self) -> None:
        connection = _Connection([
            ({"has_embedding": False, "embedding_text": None}, []),
            (None, []),
            (None, []),
            (None, []),
            (None, []),
            (None, [_paper("popular", saves=8, citations=10), _paper("newer", saves=2, citations=2)]),
        ])

        result = recommend_papers_for_user(connection, "member-id", pagerank_scores={})

        self.assertEqual(result["mode"], "cold_start")
        self.assertEqual(result["items"][0]["item_id"], "popular")
        self.assertTrue(result["items"][0]["reasons"])

    def test_saved_papers_are_excluded_and_interest_matches_are_explained(self) -> None:
        connection = _Connection([
            ({"has_embedding": False, "embedding_text": None}, []),
            (None, [{"item_id": "already-saved"}]),
            (None, [{"topic_id": "topic-ai", "name": "Artificial Intelligence"}]),
            (None, []),
            (None, []),
            (None, [
                _paper("already-saved", saves=1, citations=0),
                _paper("matching", saves=0, citations=0, topics=[
                    {"topic_id": "topic-ai", "name": "Artificial Intelligence"},
                ]),
            ]),
        ])

        result = recommend_papers_for_user(connection, "member-id", pagerank_scores={})

        self.assertEqual(result["mode"], "hybrid_graph_personalized")
        self.assertEqual([item["item_id"] for item in result["items"]], ["matching"])
        self.assertIn("Artificial Intelligence", result["items"][0]["reasons"][0])


class ResearcherRecommendationTests(unittest.TestCase):
    def test_followed_topics_explain_matches_and_synthetic_members_are_filtered(self) -> None:
        connection = _Connection([
            ({"department_id": "department-a", "has_embedding": False, "embedding_text": None}, []),
            (None, []),
            (None, [{"topic_id": "topic-ml"}]),
            (None, []),
            (None, []),
            (None, [{
                "user_id": "researcher-id",
                "full_name": "Researcher",
                "role": "researcher",
                "department_id": "department-a",
                "department_name": "Computing",
                "programme_name": None,
                "research_interests_text": "Machine learning",
                "community_id": None,
                "profile_sim": 0,
                "follower_count": 0,
                "interests": [{"topic_id": "topic-ml", "name": "Machine Learning"}],
            }]),
        ])

        result = recommend_people_for_user(connection, "member-id")

        self.assertEqual(result["mode"], "graph_community_content")
        self.assertEqual([person["user_id"] for person in result["people"]], ["researcher-id"])
        self.assertIn("Machine Learning", result["people"][0]["reasons"][0])
        self.assertIn("NOT u.is_synthetic", connection.cursor_instance.statement)


if __name__ == "__main__":
    unittest.main()
