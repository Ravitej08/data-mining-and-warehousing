from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import networkx as nx
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from search.database import connect_postgres
from search.embedding_model import MODEL_NAME, encode_texts

GRAPH_SNAPSHOT_LABEL = "current_louvain"
SYNTHETIC_PUBLISHER = "Chanakya Synthetic Fixture (not a real publication)"


def populate_user_embeddings(user_ids: list[str] | None = None, force: bool = False) -> int:
    with connect_postgres() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if user_ids:
                cur.execute(
                    """
                    SELECT u.user_id::text AS user_id, u.full_name, u.role,
                           d.name AS department_name, p.name AS programme_name,
                           u.bio, u.research_interests_text,
                           coalesce(string_agg(t.name, ', ' ORDER BY t.name), '') AS topic_names
                    FROM users u
                    LEFT JOIN departments d ON d.department_id = u.department_id
                    LEFT JOIN programmes p ON p.programme_id = u.programme_id
                    LEFT JOIN user_interests ui ON ui.user_id = u.user_id
                    LEFT JOIN topics t ON t.topic_id = ui.topic_id
                    WHERE u.is_active = true AND u.user_id = ANY(%s::uuid[])
                    GROUP BY u.user_id, d.name, p.name
                    """,
                    ([UUID(uid) for uid in user_ids],),
                )
            elif force:
                cur.execute(
                    """
                    SELECT u.user_id::text AS user_id, u.full_name, u.role,
                           d.name AS department_name, p.name AS programme_name,
                           u.bio, u.research_interests_text,
                           coalesce(string_agg(t.name, ', ' ORDER BY t.name), '') AS topic_names
                    FROM users u
                    LEFT JOIN departments d ON d.department_id = u.department_id
                    LEFT JOIN programmes p ON p.programme_id = u.programme_id
                    LEFT JOIN user_interests ui ON ui.user_id = u.user_id
                    LEFT JOIN topics t ON t.topic_id = ui.topic_id
                    WHERE u.is_active = true
                    GROUP BY u.user_id, d.name, p.name
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT u.user_id::text AS user_id, u.full_name, u.role,
                           d.name AS department_name, p.name AS programme_name,
                           u.bio, u.research_interests_text,
                           coalesce(string_agg(t.name, ', ' ORDER BY t.name), '') AS topic_names
                    FROM users u
                    LEFT JOIN departments d ON d.department_id = u.department_id
                    LEFT JOIN programmes p ON p.programme_id = u.programme_id
                    LEFT JOIN user_interests ui ON ui.user_id = u.user_id
                    LEFT JOIN topics t ON t.topic_id = ui.topic_id
                    WHERE u.is_active = true AND u.embedding IS NULL
                    GROUP BY u.user_id, d.name, p.name
                    """
                )
            rows = cur.fetchall()

        if not rows:
            return 0

        texts: list[str] = []
        ids: list[str] = []
        for row in rows:
            parts = [
                row["full_name"],
                row["role"],
                row["department_name"] or "",
                row["programme_name"] or "",
                row["topic_names"] or "",
                row["research_interests_text"] or "",
                row["bio"] or "",
            ]
            combined = " | ".join(part.strip() for part in parts if part and part.strip())
            texts.append(combined or row["full_name"])
            ids.append(row["user_id"])

        embeddings = encode_texts(texts, batch_size=32)
        with conn.cursor() as cur:
            for uid, vec in zip(ids, embeddings, strict=True):
                literal = "[" + ",".join(f"{float(v):.8f}" for v in vec.tolist()) + "]"
                cur.execute(
                    """
                    UPDATE users
                    SET embedding = %s::vector, embedding_model = %s
                    WHERE user_id = %s::uuid
                    """,
                    (literal, MODEL_NAME, uid),
                )
        conn.commit()
        return len(ids)


def compute_citation_pagerank(conn) -> dict[str, float]:
    rows = conn.execute(
        """
        SELECT citing_item_id::text, cited_item_id::text
        FROM item_references
        WHERE cited_item_id IS NOT NULL
        """
    ).fetchall()
    if not rows:
        return {}
    graph = nx.DiGraph()
    for citing_id, cited_id in rows:
        graph.add_edge(citing_id, cited_id)
    return nx.pagerank(graph, alpha=0.85)


def rebuild_researcher_graph(snapshot_label: str = GRAPH_SNAPSHOT_LABEL) -> dict[str, Any]:
    with connect_postgres() as conn:
        active_users = [
            row[0]
            for row in conn.execute(
                "SELECT user_id::text FROM users WHERE is_active = true ORDER BY user_id"
            ).fetchall()
        ]
        user_set = set(active_users)
        if not active_users:
            return {"snapshot_label": snapshot_label, "edges": 0, "communities": 0}

        # 1. Shared topic interests
        shared_interest_rows = conn.execute(
            """
            SELECT a.user_id::text AS src, b.user_id::text AS tgt, count(*)::int AS cnt
            FROM user_interests a
            JOIN user_interests b ON a.topic_id = b.topic_id AND a.user_id < b.user_id
            JOIN users ua ON ua.user_id = a.user_id AND ua.is_active = true
            JOIN users ub ON ub.user_id = b.user_id AND ub.is_active = true
            GROUP BY a.user_id, b.user_id
            """
        ).fetchall()

        # 2. Shared saved items
        shared_save_rows = conn.execute(
            """
            SELECT a.user_id::text AS src, b.user_id::text AS tgt, count(*)::int AS cnt
            FROM saved_items a
            JOIN saved_items b ON a.item_id = b.item_id AND a.user_id < b.user_id
            JOIN users ua ON ua.user_id = a.user_id AND ua.is_active = true
            JOIN users ub ON ub.user_id = b.user_id AND ub.is_active = true
            GROUP BY a.user_id, b.user_id
            """
        ).fetchall()

        # 3. Direct community interactions (comments on posts, follows)
        interaction_rows = conn.execute(
            """
            WITH pairs AS (
                SELECT LEAST(p.author_id, c.author_id)::text AS src,
                       GREATEST(p.author_id, c.author_id)::text AS tgt
                FROM comments c
                JOIN posts p ON p.post_id = c.post_id
                WHERE NOT c.is_deleted AND NOT p.is_deleted AND p.author_id <> c.author_id
                UNION ALL
                SELECT LEAST(follower_id, followed_id)::text AS src,
                       GREATEST(follower_id, followed_id)::text AS tgt
                FROM user_follows
            )
            SELECT src, tgt, count(*)::int AS cnt
            FROM pairs
            GROUP BY src, tgt
            """
        ).fetchall()

        # 4. Co-authorship (where authors.user_id is linked)
        coauthor_rows = conn.execute(
            """
            SELECT LEAST(aa.user_id, ab.user_id)::text AS src,
                   GREATEST(aa.user_id, ab.user_id)::text AS tgt,
                   count(*)::int AS cnt
            FROM item_authors a
            JOIN item_authors b ON a.item_id = b.item_id AND a.author_id < b.author_id
            JOIN authors aa ON aa.author_id = a.author_id AND aa.user_id IS NOT NULL
            JOIN authors ab ON ab.author_id = b.author_id AND ab.user_id IS NOT NULL
            WHERE aa.user_id <> ab.user_id
            GROUP BY LEAST(aa.user_id, ab.user_id), GREATEST(aa.user_id, ab.user_id)
            """
        ).fetchall()

        edge_records: list[tuple[str, str, str, str, float, int, Jsonb]] = []
        graph = nx.Graph()
        graph.add_nodes_from(active_users)

        def add_edges(rows: list[tuple[str, str, int]], rel_type: str, base_weight: float) -> None:
            for src, tgt, cnt in rows:
                if src not in user_set or tgt not in user_set or src == tgt:
                    continue
                if src > tgt:
                    src, tgt = tgt, src
                weight = round(min(1.0, base_weight * math.log1p(cnt)), 6)
                edge_records.append(
                    (snapshot_label, src, tgt, rel_type, weight, cnt, Jsonb({"count": cnt}))
                )
                prev = graph[src][tgt]["weight"] if graph.has_edge(src, tgt) else 0.0
                graph.add_edge(src, tgt, weight=prev + weight)

        add_edges(shared_interest_rows, "shared_interest", 0.45)
        add_edges(shared_save_rows, "shared_saves", 0.40)
        add_edges(interaction_rows, "interaction", 0.35)
        add_edges(coauthor_rows, "coauthor", 0.80)

        communities = nx.community.louvain_communities(graph, weight="weight", seed=42)
        community_rows: list[tuple[str, str, int]] = []
        for community_idx, members in enumerate(sorted(communities, key=lambda c: (-len(c), min(c)))):
            for uid in members:
                community_rows.append((snapshot_label, uid, community_idx))

        with conn.transaction():
            conn.execute("DELETE FROM graph_edges WHERE snapshot_label = %s", (snapshot_label,))
            conn.execute("DELETE FROM user_communities WHERE snapshot_label = %s", (snapshot_label,))
            with conn.cursor() as cur:
                if edge_records:
                    cur.executemany(
                        """
                        INSERT INTO graph_edges
                            (snapshot_label, source_user_id, target_user_id, relationship_type,
                             weight, evidence_count, evidence)
                        VALUES (%s, %s::uuid, %s::uuid, %s, %s, %s, %s)
                        ON CONFLICT (snapshot_label, source_user_id, target_user_id, relationship_type)
                        DO UPDATE SET weight = EXCLUDED.weight,
                                      evidence_count = EXCLUDED.evidence_count,
                                      evidence = EXCLUDED.evidence,
                                      generated_at = now()
                        """,
                        edge_records,
                    )
                cur.executemany(
                    """
                    INSERT INTO user_communities (snapshot_label, user_id, community_id)
                    VALUES (%s, %s::uuid, %s)
                    """,
                    community_rows,
                )

        return {
            "snapshot_label": snapshot_label,
            "nodes": len(active_users),
            "edges": len(edge_records),
            "communities": len(communities),
        }


def recommend_papers_for_user(
    conn,
    user_id: str,
    limit: int = 10,
    pagerank_scores: dict[str, float] | None = None,
) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT u.user_id::text AS user_id,
                   u.department_id::text AS department_id,
                   d.name AS department_name,
                   u.embedding IS NOT NULL AS has_embedding,
                   u.embedding::text AS embedding_text
            FROM users u
            LEFT JOIN departments d ON d.department_id = u.department_id
            WHERE u.user_id = %s::uuid AND u.is_active = true
            """,
            (user_id,),
        )
        user_row = cur.fetchone()
        if not user_row:
            return {"mode": "unknown", "items": []}

        cur.execute(
            "SELECT item_id::text FROM saved_items WHERE user_id = %s::uuid",
            (user_id,),
        )
        saved_ids = {r["item_id"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT ui.topic_id::text AS topic_id, t.name
            FROM user_interests ui
            JOIN topics t ON t.topic_id = ui.topic_id
            WHERE ui.user_id = %s::uuid
            UNION
            SELECT tf.topic_id::text AS topic_id, t.name
            FROM topic_follows tf
            JOIN topics t ON t.topic_id = tf.topic_id
            WHERE tf.user_id = %s::uuid
            """,
            (user_id, user_id),
        )
        interest_topics = {r["topic_id"]: r["name"] for r in cur.fetchall()}

        # Collaborative filtering via co-saved items & Louvain community peers
        cur.execute(
            """
            SELECT co.item_id::text AS item_id,
                   count(DISTINCT co.user_id)::int AS peer_saves
            FROM saved_items mine
            JOIN saved_items peer ON peer.item_id = mine.item_id AND peer.user_id <> mine.user_id
            JOIN saved_items co ON co.user_id = peer.user_id AND co.item_id <> mine.item_id
            WHERE mine.user_id = %s::uuid
            GROUP BY co.item_id
            """,
            (user_id,),
        )
        cf_scores = {r["item_id"]: int(r["peer_saves"]) for r in cur.fetchall()}

        # Community peer saves
        cur.execute(
            """
            SELECT si.item_id::text AS item_id, count(DISTINCT si.user_id)::int AS comm_saves
            FROM user_communities uc_me
            JOIN user_communities uc_peer
              ON uc_peer.snapshot_label = uc_me.snapshot_label
             AND uc_peer.community_id = uc_me.community_id
             AND uc_peer.user_id <> uc_me.user_id
            JOIN saved_items si ON si.user_id = uc_peer.user_id
            WHERE uc_me.user_id = %s::uuid AND uc_me.snapshot_label = %s
            GROUP BY si.item_id
            """,
            (user_id, GRAPH_SNAPSHOT_LABEL),
        )
        comm_scores = {r["item_id"]: int(r["comm_saves"]) for r in cur.fetchall()}

        # Candidate items: combine content embedding similarity + topic overlap + global popularity
        cur.execute(
            """
            SELECT ri.item_id::text AS item_id,
                   ri.title,
                   ri.abstract,
                   ri.doi,
                   ri.arxiv_id,
                   ri.canonical_url,
                   ri.publication_date,
                   ri.publisher,
                   ri.citation_count,
                   (ri.publisher = %s) AS is_synthetic,
                   CASE WHEN %s::text IS NOT NULL AND ri.embedding IS NOT NULL
                        THEN 1.0 - (ri.embedding <=> %s::vector)
                        ELSE 0.0
                   END AS content_sim,
                   (SELECT count(*)::int FROM saved_items si WHERE si.item_id = ri.item_id) AS save_count,
                   coalesce((
                       SELECT jsonb_agg(jsonb_build_object('author_id', a.author_id, 'full_name', a.full_name)
                                        ORDER BY ia.author_order)
                       FROM item_authors ia JOIN authors a ON a.author_id = ia.author_id
                       WHERE ia.item_id = ri.item_id
                   ), '[]'::jsonb) AS authors,
                   coalesce((
                       SELECT jsonb_agg(jsonb_build_object('topic_id', t.topic_id::text, 'name', t.name))
                       FROM item_topics it JOIN topics t ON t.topic_id = it.topic_id
                       WHERE it.item_id = ri.item_id
                   ), '[]'::jsonb) AS topics
            FROM research_items ri
            WHERE ri.merged_into_item_id IS NULL
              AND ri.publisher IS DISTINCT FROM %s
            """,
            (
                SYNTHETIC_PUBLISHER,
                user_row["embedding_text"],
                user_row["embedding_text"],
                SYNTHETIC_PUBLISHER,
            ),
        )
        candidates = cur.fetchall()

    pr = pagerank_scores if pagerank_scores is not None else compute_citation_pagerank(conn)
    max_pr = max(pr.values()) if pr else 1.0
    max_cf = max(cf_scores.values()) if cf_scores else 1
    max_comm = max(comm_scores.values()) if comm_scores else 1
    max_saves = max((int(c["save_count"]) for c in candidates), default=1) or 1

    is_cold_start = not saved_ids and not interest_topics and not user_row["has_embedding"]
    scored: list[tuple[float, dict[str, Any]]] = []

    for item in candidates:
        iid = item["item_id"]
        if iid in saved_ids:
            continue

        item_topics = {t["topic_id"]: t["name"] for t in (item["topics"] or [])}
        matched_topics = [name for tid, name in item_topics.items() if tid in interest_topics]
        topic_overlap = min(1.0, len(matched_topics) / max(1, len(interest_topics))) if interest_topics else 0.0
        content_sim = max(0.0, float(item["content_sim"] or 0.0))
        cf_norm = cf_scores.get(iid, 0) / max_cf if cf_scores else 0.0
        comm_norm = comm_scores.get(iid, 0) / max_comm if comm_scores else 0.0
        pr_norm = (pr.get(iid, 0.0) / max_pr) if max_pr else 0.0
        pop_norm = (int(item["save_count"]) / max_saves) if max_saves else 0.0
        cite_norm = min(1.0, math.log1p(int(item["citation_count"] or 0)) / 7.0)

        if is_cold_start:
            score = 0.45 * pop_norm + 0.30 * pr_norm + 0.25 * cite_norm
        else:
            score = (
                0.35 * content_sim
                + 0.25 * topic_overlap
                + 0.20 * cf_norm
                + 0.10 * comm_norm
                + 0.05 * pr_norm
                + 0.05 * pop_norm
            )

        reasons: list[str] = []
        if matched_topics:
            reasons.append(f"Matches your interest in {', '.join(matched_topics[:2])}")
        if cf_scores.get(iid, 0) > 0:
            reasons.append(f"Saved by {cf_scores[iid]} researchers with overlapping saves")
        if comm_scores.get(iid, 0) > 0:
            reasons.append(f"Popular in your Louvain research community ({comm_scores[iid]} saves)")
        if content_sim >= 0.35:
            reasons.append("High semantic similarity to your research profile")
        if pr.get(iid, 0.0) > 0 and pr_norm >= 0.25:
            reasons.append("High citation graph centrality")
        if not reasons:
            if item["save_count"] > 0:
                reasons.append(f"Saved by {item['save_count']} Chanakya members")
            else:
                reasons.append("Recommended scholarly paper in the commons")

        scored.append(
            (
                score,
                {
                    "item_id": iid,
                    "title": item["title"],
                    "abstract": item["abstract"],
                    "doi": item["doi"],
                    "arxiv_id": item["arxiv_id"],
                    "canonical_url": item["canonical_url"],
                    "year": item["publication_date"].year if item["publication_date"] else None,
                    "citation_count": int(item["citation_count"] or 0),
                    "save_count": int(item["save_count"] or 0),
                    "authors": item["authors"] or [],
                    "topics": item["topics"] or [],
                    "is_synthetic": bool(item["is_synthetic"]),
                    "score": round(float(score), 4),
                    "reasons": reasons,
                },
            )
        )

    scored.sort(key=lambda pair: (-pair[0], -pair[1]["save_count"], -pair[1]["citation_count"], pair[1]["item_id"]))
    return {
        "mode": "cold_start" if is_cold_start else "hybrid_graph_personalized",
        "items": [entry for _, entry in scored[:limit]],
    }


def recommend_people_for_user(
    conn,
    user_id: str,
    limit: int = 8,
) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT u.user_id::text AS user_id,
                   u.department_id::text AS department_id,
                   u.embedding IS NOT NULL AS has_embedding,
                   u.embedding::text AS embedding_text
            FROM users u
            WHERE u.user_id = %s::uuid AND u.is_active = true
            """,
            (user_id,),
        )
        me = cur.fetchone()
        if not me:
            return {"mode": "unknown", "people": []}

        cur.execute(
            "SELECT followed_id::text FROM user_follows WHERE follower_id = %s::uuid",
            (user_id,),
        )
        following = {r["followed_id"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT topic_id::text
            FROM user_interests
            WHERE user_id = %s::uuid
            UNION
            SELECT topic_id::text
            FROM topic_follows
            WHERE user_id = %s::uuid
            """,
            (user_id, user_id),
        )
        my_topics = {r["topic_id"] for r in cur.fetchall()}

        cur.execute(
            """
            SELECT community_id
            FROM user_communities
            WHERE user_id = %s::uuid AND snapshot_label = %s
            """,
            (user_id, GRAPH_SNAPSHOT_LABEL),
        )
        comm_row = cur.fetchone()
        my_community = comm_row["community_id"] if comm_row else None

        cur.execute(
            """
            SELECT CASE WHEN source_user_id = %s::uuid THEN target_user_id::text ELSE source_user_id::text END AS peer_id,
                   sum(weight)::float8 AS total_weight,
                   array_agg(relationship_type) AS rel_types
            FROM graph_edges
            WHERE snapshot_label = %s
              AND (source_user_id = %s::uuid OR target_user_id = %s::uuid)
            GROUP BY peer_id
            """,
            (user_id, GRAPH_SNAPSHOT_LABEL, user_id, user_id),
        )
        graph_neighbors = {
            r["peer_id"]: {"weight": float(r["total_weight"]), "rels": set(r["rel_types"])}
            for r in cur.fetchall()
        }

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
                   uc.community_id,
                   CASE WHEN %s::text IS NOT NULL AND u.embedding IS NOT NULL
                        THEN 1.0 - (u.embedding <=> %s::vector)
                        ELSE 0.0
                   END AS profile_sim,
                   (SELECT count(*)::int FROM user_follows uf WHERE uf.followed_id = u.user_id) AS follower_count,
                   coalesce((
                       SELECT jsonb_agg(jsonb_build_object('topic_id', t.topic_id::text, 'name', t.name)
                                        ORDER BY t.name)
                       FROM topics t
                       WHERE EXISTS (
                           SELECT 1 FROM user_interests ui
                           WHERE ui.user_id = u.user_id AND ui.topic_id = t.topic_id
                       ) OR EXISTS (
                           SELECT 1 FROM topic_follows tf
                           WHERE tf.user_id = u.user_id AND tf.topic_id = t.topic_id
                       )
                   ), '[]'::jsonb) AS interests
            FROM users u
            LEFT JOIN departments d ON d.department_id = u.department_id
            LEFT JOIN programmes p ON p.programme_id = u.programme_id
            LEFT JOIN user_communities uc
              ON uc.user_id = u.user_id AND uc.snapshot_label = %s
            WHERE u.is_active = true
              AND NOT u.is_synthetic
              AND u.user_id <> %s::uuid
            """,
            (me["embedding_text"], me["embedding_text"], GRAPH_SNAPSHOT_LABEL, user_id),
        )
        candidates = cur.fetchall()

    is_cold_start = not my_topics and not me["has_embedding"] and not graph_neighbors
    max_graph_w = max((v["weight"] for v in graph_neighbors.values()), default=1.0) or 1.0
    max_followers = max((int(c["follower_count"]) for c in candidates), default=1) or 1

    scored: list[tuple[float, dict[str, Any]]] = []
    for person in candidates:
        pid = person["user_id"]
        if pid in following:
            continue
        p_topics = {t["topic_id"]: t["name"] for t in (person["interests"] or [])}
        shared_topics = [name for tid, name in p_topics.items() if tid in my_topics]
        topic_score = min(1.0, len(shared_topics) / max(1, len(my_topics))) if my_topics else 0.0
        same_dept = 1.0 if me["department_id"] and person["department_id"] == me["department_id"] else 0.0
        same_comm = 1.0 if my_community is not None and person["community_id"] == my_community else 0.0
        graph_info = graph_neighbors.get(pid)
        graph_score = (graph_info["weight"] / max_graph_w) if graph_info else 0.0
        sim_score = max(0.0, float(person["profile_sim"] or 0.0))
        pop_score = int(person["follower_count"]) / max_followers

        if is_cold_start:
            score = 0.45 * same_dept + 0.35 * pop_score + (0.20 if person["role"] in {"faculty", "researcher"} else 0.05)
        else:
            score = (
                0.30 * sim_score
                + 0.25 * topic_score
                + 0.25 * graph_score
                + 0.10 * same_comm
                + 0.10 * same_dept
            )

        reasons: list[str] = []
        if shared_topics:
            reasons.append(f"Shared interests: {', '.join(shared_topics[:2])}")
        if graph_info and "shared_saves" in graph_info["rels"]:
            reasons.append("Saved overlapping research papers")
        if same_comm:
            reasons.append("In your Louvain researcher community")
        if same_dept:
            reasons.append(f"Colleague in {person['department_name']}")
        if sim_score >= 0.40:
            reasons.append("Strong semantic alignment in research bio")
        if not reasons:
            reasons.append(f"Active {person['role']} in the commons")

        scored.append(
            (
                score,
                {
                    "user_id": pid,
                    "full_name": person["full_name"],
                    "role": person["role"],
                    "department_id": person["department_id"],
                    "department_name": person["department_name"],
                    "programme_name": person["programme_name"],
                    "research_interests_text": person["research_interests_text"],
                    "interests": person["interests"] or [],
                    "score": round(float(score), 4),
                    "reasons": reasons,
                },
            )
        )

    scored.sort(key=lambda pair: (-pair[0], pair[1]["full_name"]))
    return {
        "mode": "cold_start" if is_cold_start else "graph_community_content",
        "people": [entry for _, entry in scored[:limit]],
    }


def get_recommendations_for_user(user_id: str, limit: int = 10) -> dict[str, Any]:
    with connect_postgres() as conn:
        # Ensure graph snapshot exists if empty
        existing_graph = conn.execute(
            "SELECT count(*) FROM user_communities WHERE snapshot_label = %s",
            (GRAPH_SNAPSHOT_LABEL,),
        ).fetchone()[0]
    if existing_graph == 0:
        rebuild_researcher_graph(GRAPH_SNAPSHOT_LABEL)

    with connect_postgres() as conn:
        pagerank = compute_citation_pagerank(conn)
        papers = recommend_papers_for_user(conn, user_id, limit=limit, pagerank_scores=pagerank)
        people = recommend_people_for_user(conn, user_id, limit=min(limit, 8))
    return {
        "user_id": user_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "paper_mode": papers["mode"],
        "people_mode": people["mode"],
        "papers": papers["items"],
        "people": people["people"],
    }
