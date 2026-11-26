from __future__ import annotations

import argparse
import json

from search.database import connect_postgres
from search.evaluation import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate Stage 10 retrieval and deduplication against versioned ground truth."
    )
    parser.add_argument("--query-limit", type=int, default=20, choices=range(1, 101))
    args = parser.parse_args()
    with connect_postgres() as conn:
        report = run_evaluation(conn, query_limit=args.query_limit)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
