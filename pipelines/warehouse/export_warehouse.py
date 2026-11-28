"""CLI wrapper for exporting the DuckDB/Parquet institutional star schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_ML = ROOT / "services" / "data-ml"
if str(DATA_ML) not in sys.path:
    sys.path.insert(0, str(DATA_ML))

from warehouse.etl import export_star_schema  # noqa: E402


def main() -> int:
    report = export_star_schema()
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
