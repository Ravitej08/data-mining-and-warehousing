# Data and ML Service

This directory contains the Python FastAPI service for data processing, embeddings, and NetworkX graph analysis.

## Synthetic university dataset

The deterministic fixture generator creates synthetic university members and activity, plus clearly labelled synthetic research-item fixtures. It does not create ingestion sources or claim fabricated papers are real scholarly records. The versioned ground-truth CSV files are separate from PostgreSQL records.

From the project root, run:

```powershell
.\services\data-ml\.venv\Scripts\python.exe .\services\data-ml\scripts\generate_synthetic_data.py --db-host localhost --seed 20261123 --as-of 2026-11-23
```

The host virtual environment connects to the Compose database through port `5434`; database credentials are loaded from the project `.env` and are never printed. The command is idempotent for the same seed and date. It inserts with conflict handling and never deletes or updates real users. Defaults meet the course minimums: 6 departments, 50 members, 500 papers, 600 posts, 1,500 comments, and 12,000 save/view/search events. Counts can be increased with `--members`, `--papers`, `--posts`, `--comments`, and `--events`; minimum course thresholds are enforced.

No embedding model or external API is used by this generator.

## OpenAlex and arXiv ingestion

The ingestion package reads public metadata from the official OpenAlex Works API and arXiv Atom API. It writes the original HTTP response bytes to the existing `research-raw` MinIO bucket, loads normalized records into the approved ingestion/research tables, and exports one source-partitioned Parquet snapshot per API. It never downloads paper PDFs or creates embeddings.

From the project root, run in PowerShell:

```powershell
Set-Location .\services\data-ml
.\.venv\Scripts\python.exe -m scripts.ingestion.run_ingestion --db-host localhost --minio-endpoint localhost --limit-per-source 250
```

The default limit targets 250 normalized records per source. Increase or reduce it with `--limit-per-source` (maximum 2,000). PostgreSQL credentials, MinIO credentials, optional `OPENALEX_API_KEY`, and optional contact `INGESTION_MAILTO` are read from the project `.env`; do not put credentials in command-line arguments. A key is optional for OpenAlex basic paging (100 results per page maximum); arXiv requests are serialized with a minimum three-second gap. Later runs use per-pipeline watermarks with a two-day overlap and database uniqueness constraints for safe incremental refresh. OpenAlex uses its free publication-date filter because updated-date sync filters require a paid plan; older corrections outside the overlap are not polled. The arXiv API exposes a free `submittedDate` range filter, so its watermark follows submission dates; older version updates are refreshed when encountered, but the API does not provide a separate free incremental update-date filter.

Raw API response objects are immutable and keyed by source, ingestion date, run ID and SHA-256. PostgreSQL retains only object keys and checksums, not the response bodies. Parquet snapshots are written to `data/parquet/openalex_research_items.parquet` and `data/parquet/arxiv_research_items.parquet`; they include available source affiliations parsed from the raw objects, and DuckDB validates each file after export. Re-running replaces these snapshots from deduplicated PostgreSQL records.

The frozen schema has no normalized institution-affiliation field. OpenAlex institution details and arXiv author affiliations are therefore retained in MinIO and the Parquet affiliation column, not forced into unrelated PostgreSQL columns.

The read-only `GET /ingestion/status` endpoint reports registered sources, the latest 25 pipeline runs, fetched/inserted/updated counts, watermarks, run errors, and raw-response processing counts from the existing PostgreSQL tables. Fastify proxies the same endpoint at `http://localhost:4001/ingestion/status`. Error messages and source URLs are redacted before returning. Ingestion refresh is restricted to an authenticated administrator at both Fastify and Data/ML; Data/ML verifies the signed session and checks the current active role in PostgreSQL. `JWT_SECRET` must be shared by both services and is required by Compose.

## Stage 10: deduplication, embeddings, and research search

The Stage 10 pipeline uses the existing schema only. Duplicate-paper candidates are persisted as pending review rows; fuzzy title matches require author/year or shared-topic corroboration and are never merged automatically. Author candidates are diagnostic only because the schema has no author-candidate table and no normalized affiliation field. Embeddings use the pinned `sentence-transformers/all-MiniLM-L6-v2` model on CPU and are written only to `research_items.embedding`.

Run the reproducible steps from the project root:

```powershell
docker compose exec data-ml python -m scripts.search.run_dedup
docker compose exec data-ml python -m scripts.search.embed_corpus --max-records 8
docker compose exec data-ml python -m scripts.search.embed_corpus --batch-size 32
docker compose exec data-ml python -m scripts.search.evaluate --query-limit 20
```

The embedding command processes only rows whose embedding is still `NULL`, in committed batches, so it is safe to rerun. The model is loaded once per Python process; Docker stores the downloaded model in the `model_cache` volume. No alternative model is selected if the required model is unavailable.

The Python service exposes `POST /search`; the Fastify API proxies the same route at `http://localhost:4001/search`. The request accepts `query`, `mode` (`keyword`, `semantic`, or `hybrid`), `limit`, `offset`, and optional hybrid weights. Hybrid ranking combines reciprocal-rank-normalized keyword and cosine results with exact identifier/title and metadata-quality signals. Search returns stable item IDs, authors, identifiers, source provenance, and a synthetic-fixture flag.

Search evaluation queries are topic names and relevance judgments are existing `item_topics` links, so the metrics are a weak metadata-relevance proxy rather than human judgments. Paper and author deduplication metrics use the versioned CSV ground truth as a closed-world test over the planted records only. Evaluation runs and metrics are recorded in the existing `evaluation_runs` and `evaluation_metrics` tables. Recommendation ranking has no independent held-out user-to-paper relevance judgments, so no recommendation precision/recall result is claimed. The existing trend ground truth contains planted positive topic spikes but no negative cases; it cannot support a balanced precision/recall evaluation of live trend detection. Both remain evaluation-data limitations, not zero-valued model results.

`GET /recommendations` requires a signed active-member session; the identity is taken from the verified session rather than a caller-supplied user ID. Cold-start ranking uses popularity, citation PageRank, and citations for papers, and department/popularity/role signals for researcher suggestions. Synthetic fixture papers are excluded.

## F7: trends and monitoring

The read-only `GET /trends?period=7d` endpoint accepts `7d`, `30d`, or `90d` and aggregates recorded searches, saves, views, clicks, posts, and comments using the existing activity and operational tables. Successful F5 searches are logged to `activity_events` with the schema's existing result-count, panel, shown-item metadata, and authenticated user ID when present. Topic searches are associated with topics by normalized full-phrase matching; saves use `item_topics`, and discussions use `post_topics`. All periods and daily buckets use UTC calendar days. Synthetic accounts and events marked as synthetic fixtures are excluded.

Topic growth is reported only when both the selected and preceding equal-length windows contain at least 10 topic actions. A sudden increase requires at least 100% growth after both minimums are met. The read-only `GET /monitoring?period=7d` endpoint detects repeated searches (20 or more identical searches by one account on a UTC day) and identical non-deleted posts (3 or more by one account on a UTC day), and returns eligible existing `activity_flags`. Account references are pseudonymous; query text and post content are not returned. Flags are informational and do not trigger account actions.

Fastify proxies these endpoints at `http://localhost:4001/trends` and `http://localhost:4001/monitoring`. The current seeded database contains only synthetic activity and synthetic monitoring fixtures, so these endpoints intentionally return empty trend and flag collections until non-synthetic platform activity is recorded. The frontend is not required to manufacture test activity; real successful searches will become eligible for search-topic trends.

## F8: Groq-powered research assistant

The read-only Fastify routes `POST /assistant/ask`, `/assistant/summarize`, and `/assistant/compare` proxy to the separate Python assistant service. The service calls Groq's Chat Completions API directly through the existing `httpx` dependency, reads `GROQ_API_KEY`, and accepts `GROQ_MODEL` (default: `openai/gpt-oss-20b`). Docker Compose forwards these variables only to `data-ml`; the browser and Fastify process do not receive the API key.

Questions reuse F5 hybrid ranking without writing assistant prompts into the activity log, exclude synthetic fixture papers, and send at most five non-synthetic records to Groq. Current ingestion stores metadata and abstracts, not PDFs, and there are no indexed full-text passages; responses are explicitly labeled as abstract-grounded. Generated citation references are checked against the exact retrieved item IDs before returning. Summaries and comparisons require abstracts of at least 120 characters and identify unavailable source information. Groq requests use stateless Chat Completions; conversation history remains in browser memory and is not written to `assistant_queries` or another database table.

