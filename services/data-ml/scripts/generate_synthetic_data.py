#!/usr/bin/env python
"""Generate deterministic, clearly synthetic Chanakya demo data."""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import sys
import time
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import psycopg
from psycopg.types.json import Jsonb


NAMESPACE = uuid.UUID("c3fb3ac7-2820-49d5-9247-5298ff8a7b81")
SYNTHETIC_DOMAIN = "synthetic.chanakya.invalid"
PAPER_URL_PREFIX = "https://synthetic.chanakya.invalid/papers/"
SNAPSHOT = "synthetic-fixture-v1"
PASSWORD_MARKER = "SYNTHETIC_ONLY_NOT_A_VALID_PASSWORD_HASH"

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering", "Computing, software systems, artificial intelligence, and data science."),
    ("ECE", "Electronics and Communication Engineering", "Electronic systems, communications, signal processing, and embedded devices."),
    ("BIO", "Biotechnology", "Biological systems, bioinformatics, biomedical engineering, and computational biology."),
    ("ENV", "Environmental Sciences", "Climate, sustainability, ecology, and environmental monitoring."),
    ("MAT", "Mathematics and Statistics", "Applied mathematics, probability, statistics, and mathematical modelling."),
    ("HUM", "Humanities and Social Sciences", "Education, society, language, public policy, and responsible technology."),
]

TOPICS = [
    (0, "Machine Learning", "Learning algorithms and their evaluation."),
    (0, "Natural Language Processing", "Language technologies and information extraction."),
    (0, "Data Mining", "Pattern discovery in large and complex datasets."),
    (0, "Cyber-Physical Systems", "Connected sensing, computing, and physical systems."),
    (1, "Signal Processing", "Analysis and transformation of measured signals."),
    (1, "Wireless Networks", "Communication systems and network protocols."),
    (1, "Embedded Systems", "Resource-aware computing platforms."),
    (1, "Medical Imaging", "Computational acquisition and analysis of images."),
    (2, "Bioinformatics", "Computational methods for biological data."),
    (2, "Genomics", "Analysis of genomes and molecular variation."),
    (2, "Biomedical Devices", "Engineering methods for health and clinical applications."),
    (2, "Computational Biology", "Mathematical and computational models of biology."),
    (3, "Climate Change", "Climate processes, impacts, and adaptation."),
    (3, "Renewable Energy", "Sustainable generation and storage of energy."),
    (3, "Biodiversity", "Species, ecosystems, and conservation."),
    (3, "Environmental Sensing", "Measurement and monitoring of environmental systems."),
    (4, "Statistical Learning", "Statistical foundations of predictive methods."),
    (4, "Optimization", "Algorithms for constrained and continuous optimization."),
    (4, "Network Science", "Structure and dynamics of complex networks."),
    (4, "Causal Inference", "Methods for estimating causal relationships."),
    (5, "Science Education", "Teaching and learning in science and engineering."),
    (5, "Research Policy", "Institutions and policies shaping research."),
    (5, "Digital Humanities", "Computational approaches to culture and society."),
    (5, "Responsible AI", "Accountability, transparency, and social effects of AI."),
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavna", "Dev", "Diya", "Farah", "Gautam",
    "Isha", "Kabir", "Kavya", "Kiran", "Leela", "Maya", "Meera", "Neel", "Nisha", "Omar",
    "Pranav", "Priya", "Rhea", "Rohan", "Sana", "Sanjay", "Siddharth", "Tara", "Varun", "Zoya",
]
LAST_NAMES = [
    "Bhat", "Chandra", "Das", "Desai", "Fernandes", "Ghosh", "Iyer", "Jain", "Kapoor", "Khan",
    "Kulkarni", "Menon", "Nair", "Pillai", "Rao", "Reddy", "Saxena", "Shah", "Sharma", "Singh",
    "Srinivasan", "Thomas", "Varma", "Verma", "Yadav",
]
ROLE_COUNTS = (("student", 30), ("faculty", 8), ("researcher", 10), ("admin", 2))
SPAM_MEMBER_NUMBERS = (4, 13, 23, 34, 45)

TITLE_PATTERNS = [
    "A practical framework for {topic} in university research settings",
    "Measuring the effects of {topic} across interdisciplinary teams",
    "A comparative study of methods for {topic}",
    "Robust evaluation strategies for {topic}",
    "Connecting {topic} with reproducible data workflows",
    "Scalable approaches to {topic}: methods and open questions",
]
ABSTRACT_PATTERNS = [
    "This synthetic fixture examines {topic} through a reproducible study design. "
    "It compares baseline methods with a context-aware approach using controlled observations. "
    "The fabricated results illustrate how data quality, evaluation choices, and domain context "
    "can affect research conclusions. This record is for software testing only.",
    "This clearly fabricated demonstration paper studies {topic} across several university "
    "research scenarios. The synthetic analysis describes an interpretable workflow, reports "
    "illustrative comparisons, and discusses limitations. It is not a real scholarly publication "
    "and must not be cited as research evidence.",
]
POST_PATTERNS = [
    "I am exploring {topic} and would value suggestions for a reliable starting point. "
    "Which methods have worked well in your department?",
    "Our group is comparing approaches to {topic}. I have shared a synthetic fixture paper "
    "for discussion; what evaluation criteria should we consider?",
    "A question for colleagues interested in {topic}: how do you make results reproducible "
    "across different datasets and teams?",
    "We are planning an interdisciplinary reading group around {topic}. "
    "Please share useful concepts or open questions.",
]
COMMENT_PATTERNS = [
    "A useful angle is to compare the assumptions before selecting a metric.",
    "We saw a related issue in our department; documenting the data split helped.",
    "Would a cross-department reading group make sense for this topic?",
    "The synthetic example is useful for testing the workflow, but should not be treated as evidence.",
    "I would include a simple baseline so the evaluation is easier to interpret.",
    "That connects well with our work; I can share a reproducible outline.",
]


def stable_id(kind: str, key: object) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


def normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def batches(rows: Sequence[tuple[Any, ...]], size: int = 500) -> Iterable[Sequence[tuple[Any, ...]]]:
    for offset in range(0, len(rows), size):
        yield rows[offset : offset + size]


def insert_many(
    cursor: psycopg.Cursor[Any],
    statement: str,
    rows: Sequence[tuple[Any, ...]],
    batch_size: int = 500,
) -> None:
    for batch in batches(rows, batch_size):
        cursor.executemany(statement, batch)


def event_timestamp(rng: random.Random, days: Sequence[date], weights: Sequence[float]) -> datetime:
    selected = rng.choices(days, weights=weights, k=1)[0]
    return datetime.combine(
        selected,
        datetime_time(hour=rng.randrange(7, 23), minute=rng.randrange(60)),
        tzinfo=timezone.utc,
    )


def date_distribution(as_of: date) -> tuple[list[date], list[float]]:
    start = as_of - timedelta(days=200)
    days = [start + timedelta(days=index) for index in range(201)]
    weekday_weights = (0.72, 1.0, 1.13, 1.08, 0.98, 1.16, 0.61)
    weights = []
    for day in days:
        month_phase = (day.month - 1) / 12 * math.tau
        seasonal = 0.78 + 0.34 * (1 + math.sin(month_phase - 0.8)) / 2
        weights.append(weekday_weights[day.weekday()] * seasonal)
    return days, weights


def member_name(number: int) -> str:
    first = FIRST_NAMES[(number * 7 + number // len(FIRST_NAMES)) % len(FIRST_NAMES)]
    last = LAST_NAMES[(number * 11 + number // len(LAST_NAMES)) % len(LAST_NAMES)]
    return f"{first} {last}"


def connect_kwargs() -> dict[str, Any]:
    project_root = find_project_root()
    if project_root is not None:
        from dotenv import load_dotenv

        load_dotenv(project_root / ".env", override=False)
    if os.getenv("DATABASE_URL"):
        return {"conninfo": os.environ["DATABASE_URL"]}
    required = ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Missing database configuration variables: {', '.join(missing)}")
    return {
        "host": os.getenv("SYNTHETIC_DB_HOST", os.environ["POSTGRES_HOST"]),
        "port": int(os.getenv("POSTGRES_PORT", "5432")),
        "dbname": os.environ["POSTGRES_DB"],
        "user": os.environ["POSTGRES_USER"],
        "password": os.environ["POSTGRES_PASSWORD"],
        "connect_timeout": 10,
    }


def find_project_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "database" / "schema.sql").is_file() and (parent / "data" / "ground-truth").is_dir():
            return parent
    return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261123)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 11, 23))
    parser.add_argument("--db-host", default=None, help="Override POSTGRES_HOST, e.g. localhost from the host machine.")
    parser.add_argument("--departments", type=int, default=6)
    parser.add_argument("--members", type=int, default=50)
    parser.add_argument("--papers", type=int, default=500)
    parser.add_argument("--posts", type=int, default=600)
    parser.add_argument("--comments", type=int, default=1500)
    parser.add_argument("--events", type=int, default=12000)
    args = parser.parse_args()
    minimums = {
        "departments": (args.departments, 6),
        "members": (args.members, 50),
        "papers": (args.papers, 500),
        "posts + comments": (args.posts + args.comments, 2000),
        "events": (args.events, 10000),
    }
    too_small = [name for name, (value, minimum) in minimums.items() if value < minimum]
    if too_small:
        parser.error("Course minimum not met for: " + ", ".join(too_small))
    if args.departments != 6:
        parser.error("This frozen fixture defines exactly six departments.")
    if args.as_of < date(2026, 1, 1):
        parser.error("--as-of must be a modern date to keep fixture timestamps realistic.")
    return args


def create_records(args: argparse.Namespace) -> dict[str, Any]:
    rng = random.Random(args.seed)
    as_of: date = args.as_of
    member_ids = [stable_id("user", number) for number in range(1, args.members + 1)]
    department_ids = [stable_id("department", code) for code, _, _ in DEPARTMENTS]
    topic_ids = [stable_id("topic", name) for _, name, _ in TOPICS]
    item_ids = [stable_id("research-item", number) for number in range(1, args.papers + 1)]
    days, day_weights = date_distribution(as_of)

    department_rows = [
        (department_ids[index], name, code, description, datetime.combine(as_of - timedelta(days=900), datetime_time(), timezone.utc))
        for index, (code, name, description) in enumerate(DEPARTMENTS)
    ]
    topic_rows = [
        (
            topic_ids[index],
            name,
            normalized(name),
            None,
            description,
            datetime.combine(as_of - timedelta(days=800), datetime_time(), timezone.utc),
        )
        for index, (_, name, description) in enumerate(TOPICS)
    ]
    department_topics: dict[int, list[int]] = defaultdict(list)
    for index, (department_index, _, _) in enumerate(TOPICS):
        department_topics[department_index].append(index)

    roles = [role for role, count in ROLE_COUNTS for _ in range(count)]
    if args.members > len(roles):
        roles.extend(("student",) * (args.members - len(roles)))
    roles = roles[: args.members]
    rng.shuffle(roles)
    spam_set = {number for number in SPAM_MEMBER_NUMBERS if number <= args.members}
    member_departments = {member_ids[i]: i % len(DEPARTMENTS) for i in range(args.members)}
    member_topics: dict[uuid.UUID, set[int]] = {}
    user_rows = []
    interest_rows = []
    for index, user_id in enumerate(member_ids):
        number = index + 1
        department_index = member_departments[user_id]
        local_topics = department_topics[department_index]
        selected = set(rng.sample(local_topics, k=min(2, len(local_topics))))
        cross_topics = [topic for topic in range(len(TOPICS)) if topic not in local_topics]
        selected.add(rng.choice(cross_topics))
        member_topics[user_id] = selected
        name = member_name(number)
        bio = (
            "Synthetic spam ground-truth account used only to test moderation labels."
            if number in spam_set
            else f"Synthetic university {roles[index]} interested in interdisciplinary research and {TOPICS[min(selected)][1]}."
        )
        created_at = datetime.combine(as_of - timedelta(days=rng.randint(220, 1000)), datetime_time(), timezone.utc)
        user_rows.append(
            (
                user_id,
                f"member-{number:03d}@{SYNTHETIC_DOMAIN}",
                PASSWORD_MARKER,
                roles[index],
                department_ids[department_index],
                name,
                bio,
                None,
                None,
                None,
                ", ".join(TOPICS[topic][1] for topic in sorted(selected)),
                True,
                True,
                True,
                None,
                None,
                created_at,
                created_at,
            )
        )
        for topic_index in sorted(selected):
            interest_rows.append(
                (user_id, topic_ids[topic_index], rng.choice(("beginner", "intermediate", "advanced")), created_at)
            )

    follow_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for user_id in member_ids:
        department_index = member_departments[user_id]
        candidates = [candidate for candidate in member_ids if candidate != user_id]
        weights = [3.2 if member_departments[candidate] == department_index else 0.8 for candidate in candidates]
        for followed in rng.choices(candidates, weights=weights, k=9):
            if followed != user_id:
                follow_pairs.add((user_id, followed))
    follow_rows = [
        (follower, followed, datetime.combine(as_of - timedelta(days=rng.randint(1, 190)), datetime_time(), timezone.utc))
        for follower, followed in sorted(follow_pairs, key=lambda pair: (str(pair[0]), str(pair[1])))
    ]
    topic_follow_pairs = {
        (user_id, topic_ids[topic])
        for user_id, selected in member_topics.items()
        for topic in sorted(selected)
    }
    topic_follow_rows = [
        (user_id, topic_id, datetime.combine(as_of - timedelta(days=rng.randint(1, 190)), datetime_time(), timezone.utc))
        for user_id, topic_id in sorted(topic_follow_pairs, key=lambda pair: (str(pair[0]), str(pair[1])))
    ]

    item_topic_map: dict[uuid.UUID, set[int]] = {}
    research_rows = []
    item_topic_rows = []
    duplicate_pairs = []
    duplicate_count = 10
    for index, item_id in enumerate(item_ids):
        number = index + 1
        topic_index = index % len(TOPICS)
        department_index, topic_name, _ = TOPICS[topic_index]
        selected_topics = {topic_index}
        dept_candidates = department_topics[department_index]
        if len(dept_candidates) > 1:
            selected_topics.add(rng.choice([candidate for candidate in dept_candidates if candidate != topic_index]))
        if number <= duplicate_count * 2 and number % 2 == 0:
            selected_topics = item_topic_map[item_ids[index - 1]].copy()
        item_topic_map[item_id] = selected_topics
        if number <= duplicate_count * 2:
            pair_number = (number + 1) // 2
            title = f"Synthetic fixture duplicate {pair_number:02d}: {topic_name} research methods"
            abstract = (
                f"SYNTHETIC FIXTURE — NOT A REAL PUBLICATION. This fabricated near-duplicate record "
                f"illustrates entity resolution for {topic_name}. It reports no real scholarly findings."
            )
            if number % 2 == 0:
                abstract += " This paired record uses a minor wording variation."
        else:
            title = f"Synthetic fixture {number:04d}: " + rng.choice(TITLE_PATTERNS).format(topic=topic_name)
            abstract = rng.choice(ABSTRACT_PATTERNS).format(topic=topic_name)
            abstract = "SYNTHETIC FIXTURE — NOT A REAL PUBLICATION. " + abstract
        publication_date = as_of - timedelta(days=rng.randint(30, 2400))
        research_rows.append(
            (
                item_id,
                "paper",
                title,
                abstract,
                None,
                None,
                f"{PAPER_URL_PREFIX}{number:04d}",
                publication_date,
                "Chanakya Synthetic Fixture (not a real publication)",
                "Synthetic Research Methods Series",
                "en",
                rng.randint(0, 300),
                None,
                None,
                None,
                datetime.combine(publication_date, datetime_time(), timezone.utc),
                datetime.combine(publication_date, datetime_time(), timezone.utc),
            )
        )
        for selected_topic in sorted(selected_topics):
            item_topic_rows.append(
                (item_id, topic_ids[selected_topic], "manual", round(rng.uniform(0.65, 0.99), 4))
            )
        if number <= duplicate_count * 2 and number % 2 == 0:
            duplicate_pairs.append((item_ids[index - 1], item_id))

    authors: list[dict[str, Any]] = []
    author_ids = []
    for index in range(72):
        author_id = stable_id("author", index + 1)
        name = f"{FIRST_NAMES[(index * 3) % len(FIRST_NAMES)]} {LAST_NAMES[(index * 7) % len(LAST_NAMES)]}"
        author_ids.append(author_id)
        authors.append(
            {
                "id": author_id,
                "name": name,
                "normalized": normalized(name),
                "canonical": None,
                "user": member_ids[index % len(member_ids)] if index < len(member_ids) else None,
            }
        )
    variant_rows = []
    author_ground_truth = []
    variant_ids = []
    for index in range(8):
        canonical = authors[index]
        variant_id = stable_id("author-variant", index + 1)
        pieces = canonical["name"].split()
        variant_name = f"{pieces[0][0]}. {pieces[-1]}"
        variant_ids.append(variant_id)
        variant_rows.append(
            (
                variant_id,
                variant_name,
                canonical["normalized"],
                None,
                canonical["id"],
                None,
                datetime.combine(as_of - timedelta(days=400), datetime_time(), timezone.utc),
            )
        )
        author_ground_truth.append(
            {
                "variant_author_id": str(variant_id),
                "variant_name": variant_name,
                "canonical_author_id": str(canonical["id"]),
                "canonical_name": canonical["name"],
                "expected_same_author": "true",
            }
        )
    canonical_author_rows = [
        (
            author["id"],
            author["name"],
            author["normalized"],
            None,
            author["canonical"],
            author["user"],
            datetime.combine(as_of - timedelta(days=600), datetime_time(), timezone.utc),
        )
        for author in authors
    ]
    item_author_rows = []
    for item_index, item_id in enumerate(item_ids):
        selected_authors = rng.sample(author_ids, k=rng.randint(2, 4))
        if item_index < len(variant_ids):
            selected_authors[-1] = variant_ids[item_index]
        for order, author_id in enumerate(selected_authors, start=1):
            item_author_rows.append((item_id, author_id, order, "author" if order > 1 else "lead"))

    reference_rows = []
    for index, citing_id in enumerate(item_ids):
        if index < 3:
            continue
        cited_indices = rng.sample(range(index), k=min(rng.randint(1, 3), index))
        for cited_index in cited_indices:
            cited_id = item_ids[cited_index]
            reference_rows.append(
                (
                    stable_id("reference", f"{citing_id}:{cited_id}"),
                    citing_id,
                    cited_id,
                    None,
                    "synthetic_fixture",
                )
            )

    collection_ids = {user_id: stable_id("collection", user_id) for user_id in member_ids}
    collection_rows = [
        (
            collection_ids[user_id],
            user_id,
            "Synthetic research reading list",
            "Synthetic fixture collection for reproducible project testing.",
            True,
            datetime.combine(as_of - timedelta(days=160), datetime_time(), timezone.utc),
        )
        for user_id in member_ids
    ]
    item_indices_by_topic: dict[int, list[uuid.UUID]] = defaultdict(list)
    for item_id, selected in item_topic_map.items():
        for topic_index in selected:
            item_indices_by_topic[topic_index].append(item_id)
    saved_pairs = []
    saved_seen = set()
    for user_id in member_ids:
        selected_topics = member_topics[user_id]
        candidates = list(item_ids)
        rng.shuffle(candidates)
        candidates.sort(key=lambda item_id: len(item_topic_map[item_id] & selected_topics), reverse=True)
        added = 0
        for item_id in candidates:
            pair = (user_id, item_id)
            if pair not in saved_seen:
                saved_seen.add(pair)
                saved_pairs.append(pair)
                added += 1
            if added == 30:
                break

    member_weights_list = [1 / ((rank + 1) ** 0.88) for rank in range(len(member_ids))]
    shuffled_member_order = member_ids.copy()
    rng.shuffle(shuffled_member_order)
    member_weights = dict(zip(shuffled_member_order, member_weights_list))
    user_ids = list(member_ids)
    user_weights = [member_weights[user_id] for user_id in user_ids]

    saved_rows = []
    event_rows = []
    event_number = 0
    for user_id, item_id in saved_pairs:
        occurred_at = event_timestamp(rng, days, day_weights)
        saved_rows.append(
            (
                stable_id("saved-item", f"{user_id}:{item_id}"),
                user_id,
                item_id,
                collection_ids[user_id],
                "Saved by deterministic synthetic fixture generator.",
                occurred_at,
            )
        )
        event_rows.append(
            (
                stable_id("activity-event", event_number),
                user_id,
                "save",
                item_id,
                None,
                None,
                None,
                Jsonb({"fixture": "synthetic-v1", "collection_id": str(collection_ids[user_id])}),
                occurred_at,
            )
        )
        event_number += 1

    def choose_item(user_id: uuid.UUID) -> uuid.UUID:
        selected = member_topics[user_id]
        choices = [item_id for item_id in item_ids if item_topic_map[item_id] & selected]
        return rng.choice(choices or item_ids)

    remaining_events = args.events - len(saved_pairs)
    view_count = remaining_events * 5 // 7
    search_count = remaining_events - view_count
    for _ in range(view_count):
        user_id = rng.choices(user_ids, weights=user_weights, k=1)[0]
        item_id = choose_item(user_id)
        event_rows.append(
            (
                stable_id("activity-event", event_number),
                user_id,
                "view",
                item_id,
                None,
                None,
                None,
                Jsonb({"fixture": "synthetic-v1"}),
                event_timestamp(rng, days, day_weights),
            )
        )
        event_number += 1
    for _ in range(search_count):
        user_id = rng.choices(user_ids, weights=user_weights, k=1)[0]
        topic_index = rng.choice(sorted(member_topics[user_id]))
        event_rows.append(
            (
                stable_id("activity-event", event_number),
                user_id,
                "search",
                None,
                None,
                None,
                TOPICS[topic_index][1],
                Jsonb({"fixture": "synthetic-v1", "panel": "all", "results_shown": []}),
                event_timestamp(rng, days, day_weights),
            )
        )
        event_number += 1
    rng.shuffle(event_rows)

    post_rows = []
    post_topic_rows = []
    post_item_rows = []
    post_ids = [stable_id("post", index + 1) for index in range(args.posts)]
    for index, post_id in enumerate(post_ids):
        author_id = rng.choices(user_ids, weights=user_weights, k=1)[0]
        topic_index = rng.choice(sorted(member_topics[author_id]))
        created_at = event_timestamp(rng, days, day_weights)
        content = rng.choice(POST_PATTERNS).format(topic=TOPICS[topic_index][1])
        if index % 3 == 0:
            content += " Synthetic fixture context: attached records are not real publications."
        post_rows.append((post_id, author_id, content, rng.choices(("public", "university", "followers"), (0.72, 0.2, 0.08))[0], False, created_at, created_at))
        for selected_topic in sorted({topic_index, *rng.sample(sorted(member_topics[author_id]), k=1)}):
            post_topic_rows.append((post_id, topic_ids[selected_topic]))
        if index % 3 == 0:
            post_item_rows.append((post_id, choose_item(author_id), created_at))

    comments_by_post: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    comment_rows = []
    for index in range(args.comments):
        post_index = index % len(post_ids)
        post_id = post_ids[post_index]
        post_author_id = post_rows[post_index][1]
        created_at = event_timestamp(rng, days, day_weights)
        if created_at < post_rows[post_index][5]:
            created_at = post_rows[post_index][5] + timedelta(minutes=rng.randint(1, 500))
        candidates = [user_id for user_id in user_ids if member_departments[user_id] == member_departments[post_author_id]]
        author_id = rng.choice(candidates) if rng.random() < 0.62 and candidates else rng.choice(user_ids)
        previous = comments_by_post[post_id]
        parent_id = rng.choice(previous) if previous and rng.random() < 0.58 else None
        comment_id = stable_id("comment", index + 1)
        comments_by_post[post_id].append(comment_id)
        content = rng.choice(COMMENT_PATTERNS)
        if index % 17 == 0:
            content += " Synthetic discussion fixture."
        comment_rows.append((comment_id, post_id, author_id, parent_id, content, False, created_at, created_at))

    vote_rows = []
    for post_index, post_id in enumerate(post_ids):
        voters = rng.sample(user_ids, k=min(5, len(user_ids)))
        for user_id in voters:
            vote_rows.append((user_id, post_id, 1, post_rows[post_index][5]))

    graph_pairs = set()
    cross_department_pairs = [
        (member_ids[left], member_ids[right])
        for left in range(len(member_ids))
        for right in range(left + 1, len(member_ids))
        if member_departments[member_ids[left]] != member_departments[member_ids[right]]
    ]
    rng.shuffle(cross_department_pairs)
    for left, right in cross_department_pairs:
        ordered = tuple(sorted((left, right), key=str))
        if ordered not in graph_pairs:
            graph_pairs.add(ordered)
        if len(graph_pairs) == 90:
            break
    graph_rows = [
        (
            stable_id("graph-edge", f"{SNAPSHOT}:{left}:{right}"),
            SNAPSHOT,
            left,
            right,
            "shared_interest",
            round(rng.uniform(0.1, 1.0), 6),
            rng.randint(1, 8),
            Jsonb({"fixture": "synthetic-v1", "cross_department": True}),
            datetime.combine(as_of, datetime_time(), timezone.utc),
        )
        for left, right in sorted(graph_pairs, key=lambda pair: (str(pair[0]), str(pair[1])))
    ]
    community_rows = [
        (SNAPSHOT, user_id, index % 5)
        for index, user_id in enumerate(member_ids)
    ]

    duplicate_ground_truth = []
    duplicate_rows = []
    for index, (item_a, item_b) in enumerate(duplicate_pairs, start=1):
        item_a, item_b = sorted((item_a, item_b), key=str)
        duplicate_rows.append((stable_id("duplicate-candidate", index), item_a, item_b, 0.94, "synthetic_fixture_v1", "pending", datetime.combine(as_of, datetime_time(), timezone.utc)))
        duplicate_ground_truth.append(
            {
                "item_a_id": str(item_a),
                "item_b_id": str(item_b),
                "expected_duplicate": "true",
                "fixture_pair": f"duplicate-{index:02d}",
            }
        )

    spike_topic_indices = (0, 4, 8, 12, 16, 20)
    trend_rows = []
    alert_rows = []
    spike_ground_truth = []
    for index, topic_index in enumerate(spike_topic_indices, start=1):
        end_day = as_of - timedelta(days=18 * index)
        start_day = end_day - timedelta(days=6)
        mentions = 180 + index * 13
        previous = 18 + index * 2
        growth = (mentions - previous) / previous
        trend_id = stable_id("trend-snapshot", index)
        trend_rows.append(
            (
                trend_id,
                topic_ids[topic_index],
                datetime.combine(start_day, datetime_time(), timezone.utc),
                datetime.combine(end_day, datetime_time(), timezone.utc),
                mentions,
                previous,
                round(growth, 4),
                round(growth * 10, 4),
                datetime.combine(as_of, datetime_time(), timezone.utc),
            )
        )
        alert_rows.append(
            (
                stable_id("monitoring-alert", index),
                topic_ids[topic_index],
                "topic_spike",
                "medium",
                f"Synthetic fixture spike: {TOPICS[topic_index][1]}",
                "Planted synthetic topic spike for evaluation; not a live operational alert.",
                Jsonb({"fixture": "synthetic-v1", "trend_id": str(trend_id)}),
                "open",
                datetime.combine(end_day, datetime_time(), timezone.utc),
                None,
            )
        )
        spike_ground_truth.append(
            {
                "trend_id": str(trend_id),
                "topic_id": str(topic_ids[topic_index]),
                "topic_name": TOPICS[topic_index][1],
                "window_start": start_day.isoformat(),
                "window_end": end_day.isoformat(),
                "expected_spike": "true",
                "mention_count": str(mentions),
                "previous_count": str(previous),
            }
        )
    flag_rows = [
        (
            stable_id("activity-flag", user_id),
            user_id,
            None,
            "synthetic_ground_truth_v1",
            0.98,
            "Planted synthetic spam account for evaluation; no real user is implicated.",
            "open",
            datetime.combine(as_of, datetime_time(), timezone.utc),
            None,
            None,
        )
        for user_id in (member_ids[number - 1] for number in sorted(spam_set))
    ]
    spam_ground_truth = [
        {
            "user_id": str(member_ids[number - 1]),
            "email": f"member-{number:03d}@{SYNTHETIC_DOMAIN}",
            "expected_label": "spam",
            "reason": "Planted synthetic spam account used only for moderation evaluation.",
        }
        for number in sorted(spam_set)
    ]

    return {
        "department_ids": department_ids,
        "topic_ids": topic_ids,
        "member_ids": member_ids,
        "item_ids": item_ids,
        "post_ids": post_ids,
        "snapshot": SNAPSHOT,
        "departments": department_rows,
        "topics": topic_rows,
        "users": user_rows,
        "interests": interest_rows,
        "follows": follow_rows,
        "topic_follows": topic_follow_rows,
        "research_items": research_rows,
        "authors": canonical_author_rows,
        "author_variants": variant_rows,
        "item_authors": item_author_rows,
        "item_topics": item_topic_rows,
        "references": reference_rows,
        "collections": collection_rows,
        "saved_items": saved_rows,
        "posts": post_rows,
        "post_topics": post_topic_rows,
        "post_items": post_item_rows,
        "comments": comment_rows,
        "post_votes": vote_rows,
        "activity_events": event_rows,
        "duplicate_candidates": duplicate_rows,
        "graph_edges": graph_rows,
        "communities": community_rows,
        "trends": trend_rows,
        "alerts": alert_rows,
        "flags": flag_rows,
        "ground_truth": {
            "v1_duplicate_paper_pairs.csv": duplicate_ground_truth,
            "v1_author_name_variants.csv": author_ground_truth,
            "v1_synthetic_spam_accounts.csv": spam_ground_truth,
            "v1_topic_spike_events.csv": spike_ground_truth,
        },
        "activity_start": as_of - timedelta(days=200),
        "activity_end": as_of,
    }


def persist_records(records: dict[str, Any]) -> None:
    statements = [
        ("departments", "INSERT INTO departments (department_id,name,code,description,created_at) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["departments"]),
        ("topics", "INSERT INTO topics (topic_id,name,normalized_name,parent_topic_id,description,created_at) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["topics"]),
        ("users", "INSERT INTO users (user_id,email,password_hash,role,department_id,full_name,bio,profile_image_url,personal_website,publication_url,research_interests_text,is_active,email_verified,is_synthetic,embedding,embedding_model,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["users"]),
        ("user_interests", "INSERT INTO user_interests (user_id,topic_id,proficiency_level,created_at) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["interests"]),
        ("user_follows", "INSERT INTO user_follows (follower_id,followed_id,created_at) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", records["follows"]),
        ("topic_follows", "INSERT INTO topic_follows (user_id,topic_id,created_at) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", records["topic_follows"]),
        ("research_items", "INSERT INTO research_items (item_id,item_type,title,abstract,doi,arxiv_id,canonical_url,publication_date,publisher,journal_name,language,citation_count,merged_into_item_id,embedding,embedding_model,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["research_items"]),
        ("authors", "INSERT INTO authors (author_id,full_name,normalized_name,external_author_id,canonical_author_id,user_id,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["authors"]),
        ("author_variants", "INSERT INTO authors (author_id,full_name,normalized_name,external_author_id,canonical_author_id,user_id,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["author_variants"]),
        ("item_authors", "INSERT INTO item_authors (item_id,author_id,author_order,author_role) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["item_authors"]),
        ("item_topics", "INSERT INTO item_topics (item_id,topic_id,assignment_method,confidence) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["item_topics"]),
        ("item_references", "INSERT INTO item_references (reference_id,citing_item_id,cited_item_id,cited_external_id,source) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["references"]),
        ("collections", "INSERT INTO collections (collection_id,user_id,name,description,is_private,created_at) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["collections"]),
        ("saved_items", "INSERT INTO saved_items (saved_item_id,user_id,item_id,collection_id,private_note,saved_at) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["saved_items"]),
        ("posts", "INSERT INTO posts (post_id,author_id,content,visibility,is_deleted,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["posts"]),
        ("post_topics", "INSERT INTO post_topics (post_id,topic_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", records["post_topics"]),
        ("post_items", "INSERT INTO post_items (post_id,item_id,attached_at) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", records["post_items"]),
        ("comments", "INSERT INTO comments (comment_id,post_id,author_id,parent_comment_id,content,is_deleted,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["comments"]),
        ("post_votes", "INSERT INTO post_votes (user_id,post_id,vote_type,created_at) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["post_votes"]),
        ("activity_events", "INSERT INTO activity_events (event_id,user_id,event_type,target_item_id,target_post_id,target_user_id,search_query,metadata,occurred_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["activity_events"]),
        ("duplicate_candidates", "INSERT INTO duplicate_candidates (candidate_id,item_a_id,item_b_id,similarity,method,status,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["duplicate_candidates"]),
        ("graph_edges", "INSERT INTO graph_edges (graph_edge_id,snapshot_label,source_user_id,target_user_id,relationship_type,weight,evidence_count,evidence,generated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["graph_edges"]),
        ("user_communities", "INSERT INTO user_communities (snapshot_label,user_id,community_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", records["communities"]),
        ("topic_trend_snapshots", "INSERT INTO topic_trend_snapshots (trend_id,topic_id,window_start,window_end,mention_count,previous_count,growth_rate,trend_score,calculated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["trends"]),
        ("monitoring_alerts", "INSERT INTO monitoring_alerts (alert_id,topic_id,alert_type,severity,title,description,related_data,status,created_at,resolved_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["alerts"]),
        ("activity_flags", "INSERT INTO activity_flags (flag_id,user_id,event_id,detector_name,anomaly_score,reason,status,created_at,reviewed_by,reviewed_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", records["flags"]),
    ]
    with psycopg.connect(**connect_kwargs()) as connection:
        with connection.cursor() as cursor:
            for name, statement, rows in statements:
                insert_many(cursor, statement, rows)
                print(f"inserted-or-existing {name}: {len(rows)} deterministic rows")
            cursor.execute("REFRESH MATERIALIZED VIEW mv_item_save_counts")


def write_ground_truth(records: dict[str, Any]) -> dict[str, int]:
    project_root = find_project_root()
    if project_root is None:
        raise RuntimeError("Could not locate project root; run this script from the checked-out project.")
    directory = project_root / "data" / "ground-truth"
    directory.mkdir(parents=True, exist_ok=True)
    counts = {}
    for filename, rows in records["ground_truth"].items():
        path = directory / filename
        if rows:
            fieldnames = list(rows[0].keys())
        else:
            fieldnames = ["empty"]
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(path)
        counts[filename] = len(rows)
    return counts


def scalar(cursor: psycopg.Cursor[Any], query: str, params: tuple[Any, ...] = ()) -> Any:
    cursor.execute(query, params)
    row = cursor.fetchone()
    return row[0] if row else None


def validate(records: dict[str, Any], args: argparse.Namespace, csv_counts: dict[str, int]) -> dict[str, Any]:
    user_ids = records["member_ids"]
    item_ids = records["item_ids"]
    post_ids = records["post_ids"]
    with psycopg.connect(**connect_kwargs()) as connection:
        with connection.cursor() as cursor:
            report = {
                "departments": scalar(cursor, "SELECT count(*) FROM departments WHERE department_id = ANY(%s)", (records["department_ids"],)),
                "members": scalar(cursor, "SELECT count(*) FROM users WHERE user_id = ANY(%s) AND is_synthetic", (user_ids,)),
                "papers": scalar(cursor, "SELECT count(*) FROM research_items WHERE item_id = ANY(%s) AND abstract IS NOT NULL AND canonical_url LIKE 'https://synthetic.chanakya.invalid/%%' AND publisher LIKE 'Chanakya Synthetic Fixture%%'", (item_ids,)),
                "authors": scalar(cursor, "SELECT count(*) FROM authors WHERE author_id = ANY(%s)", ([row[0] for row in records["authors"]] + [row[0] for row in records["author_variants"]],)),
                "user_interests": scalar(cursor, "SELECT count(*) FROM user_interests WHERE user_id = ANY(%s)", (user_ids,)),
                "user_follows": scalar(cursor, "SELECT count(*) FROM user_follows WHERE follower_id = ANY(%s)", (user_ids,)),
                "topic_follows": scalar(cursor, "SELECT count(*) FROM topic_follows WHERE user_id = ANY(%s)", (user_ids,)),
                "collections": scalar(cursor, "SELECT count(*) FROM collections WHERE user_id = ANY(%s)", (user_ids,)),
                "saved_items": scalar(cursor, "SELECT count(*) FROM saved_items WHERE user_id = ANY(%s) AND item_id = ANY(%s)", (user_ids, item_ids)),
                "posts": scalar(cursor, "SELECT count(*) FROM posts WHERE post_id = ANY(%s)", (post_ids,)),
                "comments": scalar(cursor, "SELECT count(*) FROM comments WHERE post_id = ANY(%s)", (post_ids,)),
                "post_topics": scalar(cursor, "SELECT count(*) FROM post_topics WHERE post_id = ANY(%s)", (post_ids,)),
                "post_items": scalar(cursor, "SELECT count(*) FROM post_items WHERE post_id = ANY(%s)", (post_ids,)),
                "post_votes": scalar(cursor, "SELECT count(*) FROM post_votes WHERE post_id = ANY(%s)", (post_ids,)),
                "activity_events": scalar(cursor, "SELECT count(*) FROM activity_events WHERE user_id = ANY(%s) AND event_type IN ('save','view','search')", (user_ids,)),
                "duplicate_candidates": scalar(cursor, "SELECT count(*) FROM duplicate_candidates WHERE method='synthetic_fixture_v1' AND item_a_id = ANY(%s)", (item_ids,)),
                "item_authors": scalar(cursor, "SELECT count(*) FROM item_authors WHERE item_id = ANY(%s)", (item_ids,)),
                "item_topics": scalar(cursor, "SELECT count(*) FROM item_topics WHERE item_id = ANY(%s)", (item_ids,)),
                "citations": scalar(cursor, "SELECT count(*) FROM item_references WHERE citing_item_id = ANY(%s) AND source='synthetic_fixture'", (item_ids,)),
                "cross_department_edges": scalar(cursor, "SELECT count(*) FROM graph_edges WHERE snapshot_label=%s AND evidence->>'cross_department'='true'", (SNAPSHOT,)),
                "community_assignments": scalar(cursor, "SELECT count(*) FROM user_communities WHERE snapshot_label=%s", (SNAPSHOT,)),
                "topic_spikes": scalar(cursor, "SELECT count(*) FROM topic_trend_snapshots WHERE trend_id = ANY(%s)", ([row[0] for row in records["trends"]],)),
                "monitoring_alerts": scalar(cursor, "SELECT count(*) FROM monitoring_alerts WHERE alert_id = ANY(%s)", ([row[0] for row in records["alerts"]],)),
                "spam_flags": scalar(cursor, "SELECT count(*) FROM activity_flags WHERE flag_id = ANY(%s)", ([row[0] for row in records["flags"]],)),
                "unvalidated_foreign_keys": scalar(cursor, "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated"),
                "application_tables": scalar(cursor, "SELECT count(*) FROM pg_tables WHERE schemaname='public'"),
            }
            cursor.execute(
                "SELECT min(occurred_at), max(occurred_at), count(*) FILTER (WHERE event_type='save'), "
                "count(*) FILTER (WHERE event_type='view'), count(*) FILTER (WHERE event_type='search') "
                "FROM activity_events WHERE user_id = ANY(%s) AND event_type IN ('save','view','search')",
                (user_ids,),
            )
            start_at, end_at, save_events, view_events, search_events = cursor.fetchone()
            cursor.execute(
                "SELECT role, count(*) FROM users WHERE user_id = ANY(%s) GROUP BY role ORDER BY role",
                (user_ids,),
            )
            report_roles = dict(cursor.fetchall())
            cursor.execute(
                "SELECT d.code, count(*) FROM users u JOIN departments d USING (department_id) "
                "WHERE u.user_id = ANY(%s) GROUP BY d.code ORDER BY d.code",
                (user_ids,),
            )
            report_departments = dict(cursor.fetchall())
            report.update(
                {
                    "activity_start": start_at,
                    "activity_end": end_at,
                    "save_events": save_events,
                    "view_events": view_events,
                    "search_events": search_events,
                    "event_span_days": (end_at.date() - start_at.date()).days if start_at and end_at else 0,
                    "ground_truth_csv_rows": csv_counts,
                    "role_distribution": report_roles,
                    "department_distribution": report_departments,
                }
            )
    checks = {
        "departments": report["departments"] >= 6,
        "members": report["members"] >= 50,
        "all_required_roles": all(report["role_distribution"].get(role, 0) > 0 for role in ("student", "faculty", "researcher", "admin")),
        "all_departments_populated": len(report["department_distribution"]) >= 6,
        "papers_with_abstracts": report["papers"] >= args.papers,
        "authors": report["authors"] >= 80,
        "posts_plus_comments": report["posts"] + report["comments"] >= 2000,
        "activity_events": report["activity_events"] >= 10000,
        "six_month_activity": report["event_span_days"] >= 182,
        "all_ground_truth_cases": all(value > 0 for value in csv_counts.values()),
        "foreign_keys_validated": report["unvalidated_foreign_keys"] == 0,
        "synthetic_social_and_library_links": all(report[key] > 0 for key in ("user_interests", "user_follows", "topic_follows", "collections", "saved_items", "post_topics", "post_items", "post_votes")),
        "author_topic_citation_links": all(report[key] > 0 for key in ("item_authors", "item_topics", "citations")),
        "cross_department_collaboration": report["cross_department_edges"] > 0,
        "planted_monitoring_cases": all(report[key] > 0 for key in ("topic_spikes", "monitoring_alerts", "spam_flags")),
        "schema_unchanged": report["application_tables"] == 33,
    }
    report["checks"] = checks
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise RuntimeError("Synthetic data validation failed: " + ", ".join(failed))
    return report


def print_report(report: dict[str, Any], elapsed: float) -> None:
    print("\nSynthetic dataset validation")
    print("============================")
    for key in (
        "departments",
        "members",
        "authors",
        "papers",
        "user_interests",
        "user_follows",
        "topic_follows",
        "collections",
        "saved_items",
        "posts",
        "comments",
        "post_topics",
        "post_items",
        "post_votes",
        "activity_events",
        "save_events",
        "view_events",
        "search_events",
        "duplicate_candidates",
        "item_authors",
        "item_topics",
        "citations",
        "cross_department_edges",
        "community_assignments",
        "topic_spikes",
        "monitoring_alerts",
        "spam_flags",
        "unvalidated_foreign_keys",
        "application_tables",
    ):
        print(f"{key}: {report[key]}")
    print(f"activity range: {report['activity_start']} through {report['activity_end']} ({report['event_span_days']} days)")
    print(f"role distribution: {report['role_distribution']}")
    print(f"department distribution: {report['department_distribution']}")
    for filename, count in report["ground_truth_csv_rows"].items():
        print(f"ground truth {filename}: {count} cases")
    for name, passed in report["checks"].items():
        print(f"check {name}: {'PASS' if passed else 'FAIL'}")
    print(f"elapsed seconds: {elapsed:.2f}")


def main() -> int:
    args = parse_args()
    if args.db_host:
        os.environ["SYNTHETIC_DB_HOST"] = args.db_host
    started = time.perf_counter()
    records = create_records(args)
    print(
        f"Generating deterministic fixture with seed={args.seed}, as_of={args.as_of}; "
        "all paper records are synthetic and use .invalid URLs."
    )
    persist_records(records)
    csv_counts = write_ground_truth(records)
    report = validate(records, args, csv_counts)
    print_report(report, time.perf_counter() - started)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"synthetic generation failed: {exc}", file=sys.stderr)
        raise
