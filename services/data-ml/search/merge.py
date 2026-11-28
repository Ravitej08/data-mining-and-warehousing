from __future__ import annotations

from typing import Literal
from uuid import UUID

from psycopg.rows import dict_row

from .database import connect_postgres


def list_duplicate_candidates(status: str = "pending", limit: int = 50) -> list[dict]:
    with connect_postgres() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT dc.candidate_id::text AS candidate_id,
                   dc.similarity::float8 AS similarity,
                   dc.method,
                   dc.status,
                   dc.created_at::text AS created_at,
                   a.item_id::text AS item_a_id,
                   a.title AS item_a_title,
                   a.doi AS item_a_doi,
                   a.arxiv_id AS item_a_arxiv_id,
                   b.item_id::text AS item_b_id,
                   b.title AS item_b_title,
                   b.doi AS item_b_doi,
                   b.arxiv_id AS item_b_arxiv_id
            FROM duplicate_candidates dc
            JOIN research_items a ON a.item_id = dc.item_a_id
            JOIN research_items b ON b.item_id = dc.item_b_id
            WHERE dc.status = %s
              AND a.merged_into_item_id IS NULL
              AND b.merged_into_item_id IS NULL
            ORDER BY dc.similarity DESC, dc.created_at DESC
            LIMIT %s
            """,
            (status, limit),
        )
        return cur.fetchall()


def resolve_duplicate_candidate(
    candidate_id: UUID,
    action: Literal["merge", "reject"],
    keep_item_id: UUID | None = None,
) -> dict | None:
    with connect_postgres() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT candidate_id::text AS candidate_id,
                   item_a_id::text AS item_a_id,
                   item_b_id::text AS item_b_id,
                   status
            FROM duplicate_candidates
            WHERE candidate_id = %s
            """,
            (candidate_id,),
        )
        row = cur.fetchone()
        if not row:
            return None

        if action == "reject":
            cur.execute(
                "UPDATE duplicate_candidates SET status = 'rejected' WHERE candidate_id = %s",
                (candidate_id,),
            )
            conn.commit()
            return {"candidate_id": row["candidate_id"], "status": "rejected", "merged_into_item_id": None}

        item_a = row["item_a_id"]
        item_b = row["item_b_id"]
        keep_id = str(keep_item_id) if keep_item_id and str(keep_item_id) in (item_a, item_b) else item_a
        drop_id = item_b if keep_id == item_a else item_a

        # Reversible merge: mark merged_into_item_id and carry over source links safely
        cur.execute(
            """
            UPDATE research_items
            SET merged_into_item_id = %s::uuid
            WHERE item_id = %s::uuid AND merged_into_item_id IS NULL
            """,
            (keep_id, drop_id),
        )
        cur.execute(
            """
            UPDATE research_item_sources
            SET item_id = %s::uuid
            WHERE item_id = %s::uuid
            """,
            (keep_id, drop_id),
        )
        cur.execute(
            """
            INSERT INTO item_topics (item_id, topic_id, assignment_method, confidence)
            SELECT %s::uuid, topic_id, assignment_method, confidence
            FROM item_topics
            WHERE item_id = %s::uuid
            ON CONFLICT DO NOTHING
            """,
            (keep_id, drop_id),
        )
        cur.execute(
            "UPDATE duplicate_candidates SET status = 'merged' WHERE candidate_id = %s",
            (candidate_id,),
        )
        conn.commit()
        return {"candidate_id": row["candidate_id"], "status": "merged", "merged_into_item_id": keep_id}
