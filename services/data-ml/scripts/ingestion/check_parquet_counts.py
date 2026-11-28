import duckdb, os, json

paths = [
    "/app/data/parquet/arxiv_research_items.parquet",
    "/app/data/parquet/openalex_research_items.parquet",
]
report = {}
con = duckdb.connect()
for p in paths:
    if os.path.exists(p):
        try:
            count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{p}')").fetchone()[0]
        except Exception as e:
            count = f"error: {e}"
        report[p] = count
    else:
        report[p] = None
print(json.dumps(report))
