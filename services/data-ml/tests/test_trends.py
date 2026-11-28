from __future__ import annotations

import unittest
from datetime import date

from trends.calculations import (
    calculate_activity_series,
    calculate_topic_trends,
    detect_abnormal_activity,
)


class TrendCalculationTests(unittest.TestCase):
    def test_empty_activity_returns_no_trends_or_chart_points(self) -> None:
        self.assertEqual(calculate_topic_trends([]), [])
        self.assertEqual(calculate_activity_series([], 7, date(2026, 11, 26)), [])

    def test_growth_requires_sufficient_activity_in_both_windows(self) -> None:
        rows = [
            {
                "topic_id": "topic-a",
                "topic_name": "Research Methods",
                "period": "current",
                "activity_type": "searches",
                "activity_count": 20,
            },
            {
                "topic_id": "topic-a",
                "topic_name": "Research Methods",
                "period": "previous",
                "activity_type": "searches",
                "activity_count": 9,
            },
            {
                "topic_id": "topic-b",
                "topic_name": "Research Ethics",
                "period": "current",
                "activity_type": "searches",
                "activity_count": 9,
            },
            {
                "topic_id": "topic-b",
                "topic_name": "Research Ethics",
                "period": "previous",
                "activity_type": "searches",
                "activity_count": 20,
            },
        ]

        topics = calculate_topic_trends(rows)

        self.assertEqual(len(topics), 2)
        self.assertTrue(all(topic["growth_percent"] is None for topic in topics))
        self.assertTrue(all(not topic["is_sudden_increase"] for topic in topics))

    def test_growth_flags_only_sufficient_twofold_increases(self) -> None:
        rows = [
            {
                "topic_id": "topic-a",
                "topic_name": "Research Methods",
                "period": "current",
                "activity_type": "discussions",
                "activity_count": 20,
            },
            {
                "topic_id": "topic-a",
                "topic_name": "Research Methods",
                "period": "previous",
                "activity_type": "discussions",
                "activity_count": 10,
            },
        ]

        topic = calculate_topic_trends(rows)[0]

        self.assertEqual(topic["growth_percent"], 100.0)
        self.assertTrue(topic["is_sudden_increase"])

    def test_activity_series_fills_days_only_when_real_counts_exist(self) -> None:
        rows = [
            {"activity_date": "2026-11-25", "activity_type": "saves", "activity_count": 2},
        ]

        series = calculate_activity_series(rows, 3, date(2026, 11, 26))

        self.assertEqual([point["total"] for point in series], [0, 2, 0])


class AbnormalActivityTests(unittest.TestCase):
    def test_empty_and_below_threshold_patterns_are_not_flagged(self) -> None:
        rows = [
            {
                "account_ref": "acct-test",
                "detector_name": "repeated_search",
                "event_count": 19,
                "observed_date": "2026-11-26",
            },
            {
                "account_ref": "acct-test",
                "detector_name": "repetitive_post",
                "event_count": 2,
                "observed_date": "2026-11-26",
            },
        ]

        self.assertEqual(detect_abnormal_activity([]), [])
        self.assertEqual(detect_abnormal_activity(rows), [])

    def test_repeated_search_and_post_flags_include_reason_and_no_action(self) -> None:
        rows = [
            {
                "account_ref": "acct-search",
                "detector_name": "repeated_search",
                "event_count": 20,
                "observed_date": "2026-11-26",
            },
            {
                "account_ref": "acct-post",
                "detector_name": "repetitive_post",
                "event_count": 3,
                "observed_date": "2026-11-26",
            },
        ]

        flags = detect_abnormal_activity(rows)

        self.assertEqual(len(flags), 2)
        self.assertTrue(all(flag["reason"] for flag in flags))
        self.assertTrue(all(flag["automatic_action"] == "none" for flag in flags))


if __name__ == "__main__":
    unittest.main()
