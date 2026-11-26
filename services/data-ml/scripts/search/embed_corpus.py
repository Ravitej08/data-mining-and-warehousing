from __future__ import annotations

import argparse
from uuid import UUID

from search.database import connect_postgres
from search.embedding_model import EMBEDDING_DIMENSION, MODEL_NAME, encode_texts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate missing 384-dimensional research-item embeddings with all-MiniLM-L6-v2."
    )
    parser.add_argument("--batch-size", type=int, default=32, choices=range(1, 65))
    parser.add_argument("--max-records", type=int)
    args = parser.parse_args()
    if args.max_records is not None and args.max_records < 1:
        parser.error("--max-records must be positive")

    updated = 0
    processed = 0
    conn = connect_postgres()
    try:
        missing_count = conn.execute(
            "SELECT count(*) FROM research_items WHERE embedding IS NULL"
        ).fetchone()[0]
        target_count = min(missing_count, args.max_records) if args.max_records else missing_count
        conn.commit()
        last_id: UUID | None = None
        while processed < target_count:
            batch_size = min(args.batch_size, target_count - processed)
            if last_id is None:
                rows = conn.execute(
                    """
                    SELECT item_id, title, abstract
                    FROM research_items
                    WHERE embedding IS NULL
                    ORDER BY item_id
                    LIMIT %s
                    """,
                    (batch_size,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT item_id, title, abstract
                    FROM research_items
                    WHERE embedding IS NULL AND item_id > %s
                    ORDER BY item_id
                    LIMIT %s
                    """,
                    (last_id, batch_size),
                ).fetchall()
            conn.commit()
            if not rows:
                break

            texts = [
                f"{row[1]}\n{row[2] or ''}".strip()
                for row in rows
            ]
            embeddings = encode_texts(texts, batch_size=min(batch_size, 16))
            if embeddings.shape != (len(rows), EMBEDDING_DIMENSION):
                raise RuntimeError(
                    f"Embedding batch shape {embeddings.shape} does not match "
                    f"({len(rows)}, {EMBEDDING_DIMENSION})"
                )
            ids = [row[0] for row in rows]
            vectors = [
                "[" + ",".join(f"{float(value):.8f}" for value in embedding) + "]"
                for embedding in embeddings
            ]
            with conn.transaction():
                cursor = conn.execute(
                    """
                    UPDATE research_items AS item
                    SET embedding = batch.embedding::vector,
                        embedding_model = batch.model_name
                    FROM unnest(%s::uuid[], %s::text[], %s::text[])
                         AS batch(item_id, embedding, model_name)
                    WHERE item.item_id = batch.item_id
                      AND item.embedding IS NULL
                    """,
                    (ids, vectors, [MODEL_NAME] * len(ids)),
                )
                updated += cursor.rowcount
            processed += len(rows)
            last_id = rows[-1][0]
            print(
                f"Embedded batch: {len(rows)} records; "
                f"total processed: {processed}; total updated: {updated}"
            )

        remaining = conn.execute(
            "SELECT count(*) FROM research_items WHERE embedding IS NULL"
        ).fetchone()[0]
        dimensions = conn.execute(
            """
            SELECT count(*)
            FROM research_items
            WHERE embedding IS NOT NULL AND vector_dims(embedding) <> %s
            """,
            (EMBEDDING_DIMENSION,),
        ).fetchone()[0]
        conn.commit()
    finally:
        conn.close()
    print(
        f"Embedding report: requested={target_count}, processed={processed}, updated={updated}, "
        f"remaining_missing={remaining}, invalid_dimensions={dimensions}, model={MODEL_NAME}"
    )
    if dimensions:
        raise RuntimeError(f"Found {dimensions} embeddings with an unexpected dimension")


if __name__ == "__main__":
    main()
