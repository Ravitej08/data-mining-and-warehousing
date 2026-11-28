"""Idempotent generator for ~50 synthetic community posts across all 7 departments."""
from __future__ import annotations

import os
import psycopg

TEMPLATES = [
    "Sharing notes from our {dept} seminar on {topic}: how reproducible benchmarks can improve student projects.",
    "Quick question for {dept} researchers working on {topic} — which evaluation metrics are you finding most reliable?",
    "Reading group summary ({dept}): we compared recent approaches in {topic} and highlighted open dataset gaps.",
    "Looking for collaborators in {dept} interested in applying {topic} methods to interdisciplinary campus datasets.",
    "Resource roundup for {dept} members exploring {topic}: key open-access datasets and baseline implementations.",
    "Methodological reflection from {dept}: balancing interpretability and accuracy when modeling {topic} problems.",
    "Workshop announcement ({dept}): informal peer-review session on {topic} drafts next week.",
    "Dataset note ({dept}): documented preprocessing steps for our {topic} experiments.",
]

VISIBILITIES = ["public", "university", "followers"]


def main() -> None:
    dsn = os.environ.get("DATABASE_URL")
    if dsn:
        conn = psycopg.connect(dsn)
    else:
        conn = psycopg.connect(
            host=os.environ.get("POSTGRES_HOST", "postgres"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            dbname=os.environ.get("POSTGRES_DB", "chanakya"),
            user=os.environ.get("POSTGRES_USER", "chanakya"),
            password=os.environ.get("POSTGRES_PASSWORD", ""),
        )
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM posts WHERE content LIKE '[Synthetic]%'")
            existing_count = cur.fetchone()[0]
            if existing_count >= 50:
                print(f"Already have {existing_count} synthetic posts; skipping.")
                return

            cur.execute(
                """
                SELECT u.user_id, d.name
                FROM users u
                JOIN departments d ON d.department_id = u.department_id
                WHERE u.is_active = true
                ORDER BY u.is_synthetic DESC, u.created_at ASC
                """
            )
            users_by_dept: dict[str, list[str]] = {}
            all_users: list[str] = []
            for user_id, dept_name in cur.fetchall():
                users_by_dept.setdefault(dept_name, []).append(str(user_id))
                all_users.append(str(user_id))

            if not users_by_dept:
                raise RuntimeError("No active users with departments found.")

            cur.execute("SELECT topic_id, name FROM topics ORDER BY name LIMIT 30")
            topics = [(str(tid), name) for tid, name in cur.fetchall()]

            cur.execute("SELECT item_id FROM research_items ORDER BY created_at DESC LIMIT 20")
            items = [str(row[0]) for row in cur.fetchall()]

            depts = list(users_by_dept.keys())
            created = 0
            target = 50 - existing_count

            for i in range(target):
                dept = depts[i % len(depts)]
                author_id = users_by_dept[dept][i % len(users_by_dept[dept])]
                topic_id, topic_name = topics[i % len(topics)] if topics else (None, "interdisciplinary research")
                template = TEMPLATES[i % len(TEMPLATES)]
                visibility = VISIBILITIES[i % len(VISIBILITIES)]
                content = f"[Synthetic] ({dept}) {template.format(dept=dept, topic=topic_name)} [#{i + 1}]"

                cur.execute("SELECT post_id FROM posts WHERE content = %s", (content,))
                if cur.fetchone():
                    continue

                cur.execute(
                    """
                    INSERT INTO posts (author_id, content, visibility)
                    VALUES (%s, %s, %s)
                    RETURNING post_id
                    """,
                    (author_id, content, visibility),
                )
                post_id = str(cur.fetchone()[0])

                if topic_id:
                    cur.execute(
                        "INSERT INTO post_topics (post_id, topic_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (post_id, topic_id),
                    )

                if items and i % 2 == 0:
                    cur.execute(
                        "INSERT INTO post_items (post_id, item_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (post_id, items[i % len(items)]),
                    )

                if i % 3 == 0:
                    cur.execute(
                        "INSERT INTO post_links (post_id, url, label) VALUES (%s, %s, %s)",
                        (post_id, "https://openalex.org", "OpenAlex Reference"),
                    )

                if all_users:
                    voter_id = all_users[(i + 1) % len(all_users)]
                    cur.execute(
                        "INSERT INTO post_votes (post_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (post_id, voter_id),
                    )
                    if i % 4 == 0:
                        cur.execute(
                            "INSERT INTO comments (post_id, author_id, content) VALUES (%s, %s, %s)",
                            (post_id, voter_id, "[Synthetic] Thanks for sharing these notes with the department."),
                        )

                created += 1

        conn.commit()
        print(f"Created {created} synthetic posts across {len(depts)} departments.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
