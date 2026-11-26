from __future__ import annotations

import json
from collections import Counter

from search.database import connect_postgres
from search.deduplication import (
    find_author_candidates,
    generate_paper_candidates,
    paper_candidate_summary,
)


def main() -> None:
    with connect_postgres() as conn:
        with conn.transaction():
            paper_counts = generate_paper_candidates(conn)
            confidence_counts = paper_candidate_summary(conn)
            author_candidates = find_author_candidates(conn)

    ambiguous_authors = sum(
        candidate.similarity < 0.90
        for candidate in author_candidates
    )
    author_methods = dict(Counter(candidate.method for candidate in author_candidates))
    print(
        json.dumps(
            {
                "paper_candidates_by_method": paper_counts,
                "paper_candidates_by_confidence": confidence_counts,
                "author_candidate_matches": len(author_candidates),
                "author_candidates_by_method": author_methods,
                "lower_confidence_author_candidates": ambiguous_authors,
                "automatic_paper_merges": 0,
                "automatic_author_merges": 0,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
