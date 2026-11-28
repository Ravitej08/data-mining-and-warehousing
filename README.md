# Chanakya Research Commons

Chanakya Research Commons is a university research platform that brings together scholarly discovery, a shared research library, researcher profiles, academic discussions, recommendations, an abstract-grounded research assistant, institutional analytics, and ingestion operations.

The project combines a transactional PostgreSQL application with a Python data and machine-learning service. Raw source responses are retained in MinIO, normalized/catalogue data is stored in PostgreSQL and source Parquet snapshots, and a Kimball-style Parquet warehouse is queried by DuckDB.

> **Implementation status:** This README describes the repository implementation. Features marked partial have known scope or data limitations. Algorithm names listed as not implemented were not found in executable project code and must not be presented as delivered functionality.

## Contents

- [Problem and objectives](#problem-and-objectives)
- [Functional modules F1–F9](#functional-modules-f1f9)
- [Architecture and technology stack](#architecture-and-technology-stack)
- [Data ingestion and medallion layers](#data-ingestion-and-medallion-layers)
- [PostgreSQL and warehouse design](#postgresql-and-warehouse-design)
- [Search, embeddings, and deduplication](#search-embeddings-and-deduplication)
- [Recommendations and graph analysis](#recommendations-and-graph-analysis)
- [Research assistant](#research-assistant)
- [Analytics, trends, and monitoring](#analytics-trends-and-monitoring)
- [Algorithms: implemented and not implemented](#algorithms-implemented-and-not-implemented)
- [Synthetic data and known limitations](#synthetic-data-and-known-limitations)
- [Local setup and execution](#local-setup-and-execution)
- [Testing and evaluation evidence](#testing-and-evaluation-evidence)
- [Repository map](#repository-map)
- [Application URLs](#application-urls)

## Problem and objectives

Research communities often keep papers, researcher expertise, discussions, and activity data in separate tools. That separation makes it harder to find relevant publications, understand who is working on related topics, preserve shared reading lists, and assess research activity.

The project objectives are to:

1. Provide authenticated member profiles and a searchable university researcher directory.
2. Ingest and normalize research metadata from external scholarly sources.
3. Support keyword, semantic, and hybrid research-paper retrieval.
4. Connect papers with saves, collections, notes, discussions, and researcher interests.
5. Recommend relevant papers and researchers from available profile, graph, and activity signals.
6. Expose institutional activity analytics over a reproducible analytical warehouse.
7. Provide a research assistant that answers from retrieved catalogue abstracts and returns verifiable paper citations.
8. Demonstrate trends and basic abnormal-activity rules while distinguishing synthetic fixtures from real records.

## Functional modules F1–F9

| **Module**                                       | **Functionality**                                                                                                                                     | **Status and scope**                                                                                                                                                                                              |
| ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **F1 – Accounts and researcher profiles**      | Registration, login/logout, profile editing, research interests, directory search, member/topic follows, role-aware administration.                   | **Implemented.** Authentication uses signed JWTs in HttpOnly cookies; institutional email verification is not implemented.                                                                                        |
| **F2 – Community and discussions**             | Topic-tagged posts, paper/link attachments, comments/replies, votes, feed filters and followed-topic/member feed.                                     | **Implemented.** Uses the existing posts, comments, votes, and activity tables.                                                                                                                                   |
| **F3 – Shared research library**               | Research catalogue and item details, personal saves, private notes and collections, save counts, co-saved-paper signals.                              | **Implemented.** A saved item has one personal collection assignment; it is not a general multi-collection tagging model.                                                                                         |
| **F4 – Research ingestion and curation**       | OpenAlex, arXiv and curated RSS connectors, run/source status, raw response retention, normalized records, Parquet exports, deduplication candidates. | **Implemented with operational limits.** The admin page exposes status; protected backend refresh is available to admins. No PDF download or ingestion-time embedding generation.                                 |
| **F5 – Research search and discovery**         | Keyword, semantic and hybrid paper search; unified scholarly paper, university library, member and discussion search; related items and identifiers.  | **Implemented.** Hybrid paper search uses reciprocal rank fusion plus exact-match and metadata signals. Duplicate suggestions require review; automatic merge is not used.                                        |
| **F6 – Recommendations and graph analysis**    | Paper and researcher recommendations with reasons, graph snapshots, communities and citation influence.                                               | **Implemented with evaluation limits.** Ranking uses profile interests, embeddings, saves, graph and popularity features. There is no independent held-out relevance dataset for recommendation precision/recall. |
| **F7 – Trends and activity monitoring**        | Topic/activity series and rule-based repeated-search and repeated-post alerts; synthetic records are excluded from these views.                       | **Partially implemented.** Rules are threshold-based, not a trained anomaly model. If a dataset contains only synthetic activity, it does not produce real-world trend evidence.                                  |
| **F8 – Research assistant**                    | Ask, summarize and compare research items with retrieved evidence and citations, using Groq when configured.                                          | **Partially implemented.** Grounding is limited to retrieved catalogue abstracts; there is no indexed full text or PDF corpus. A working Groq configuration and network access are required for generation.       |
| **F9 – Institutional analytics and warehouse** | Filterable dashboard, KPI/department/topic/publication/activity charts and drill-down over the exported star schema.                                  | **Implemented.** The analytics API reads Parquet through DuckDB; results depend on refreshing the warehouse after source data changes.                                                                            |

## Architecture and technology stack

```
React + TypeScript + Vite
          │ same-origin REST (/api)
          ▼
Fastify + TypeScript ─────────── PostgreSQL (pgvector, pg_trgm)
          │                             │
          │ REST proxy                   ├── MinIO raw-object metadata
          ▼                             └── operational accounts, papers,
FastAPI + Python                           activity, ingestion, evaluations
   ├── search / recommendations
   ├── assistant / trends
   └── warehouse ETL + analytics
          │                          ┌── Parquet snapshots / star schema
          └── MinIO object storage   └── DuckDB analytics queries

```

| **Layer**                 | **Technology used in the repository**                                                                                   |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Web application           | React, TypeScript, Vite, React Router, TanStack Query                                                                   |
| Main API                  | Node.js, TypeScript, Fastify, JWT plugin, Zod, PostgreSQL client                                                        |
| Data/ML API               | Python 3.12, FastAPI, Uvicorn, Pydantic, psycopg                                                                        |
| Database                  | PostgreSQL with `pgvector` for vector similarity and `pg_trgm` for trigram similarity                                   |
| Object storage            | MinIO, S3-compatible client                                                                                             |
| Embeddings / graph / data | `sentence-transformers` (`all-MiniLM-L6-v2`, 384 dimensions), NetworkX, NumPy, Pandas, PyArrow, scikit-learn dependency |
| Analytics                 | Parquet and DuckDB                                                                                                      |
| Runtime                   | Docker Compose; CPU-only PyTorch in the Data/ML image                                                                   |

The browser calls Fastify. Fastify owns application authentication and operational routes and proxies data-intensive functions to FastAPI. Both services use PostgreSQL; the data service also writes raw source objects to MinIO and Parquet outputs to the mounted `data/parquet` directory. The frontend does not connect directly to the database or receive the Groq API key.

## Data ingestion and medallion layers

### Sources and pipeline

- **OpenAlex:** Works metadata is fetched from the public Works API. The free publication-date filter is used with a two-day overlap; older corrections outside that overlap are not guaranteed to be polled. An API key is optional for basic paging.
- **arXiv:** Metadata is fetched from the Atom API, serialized with a minimum request delay, and incrementally refreshed using submitted-date watermarks. The free API does not provide a separate update-date filter for all older version changes.
- **Curated RSS:** Configured feeds are parsed as a metadata source. Feed entries are not treated as full papers or PDFs.

The ingestion pipeline records runs and source watermarks in PostgreSQL, stores original HTTP response bytes in the existing MinIO `research-raw` bucket, normalizes/deduplicates catalogue records, and writes source-specific Parquet snapshots. PostgreSQL stores object keys and checksums for raw objects rather than duplicating their bodies. The current connectors do not download article PDFs or generate embeddings as part of ingestion.

Ingestion counters describe different stages: a **raw response page** is one API page/payload; a **fetched record** is a source entry in those pages; **inserted/updated** counts are normalized database write outcomes; and a **research item** is a distinct catalogue row after source linking and deduplication. Raw objects may be reused when their checksums already exist, so page, upload, fetched, insert/update, and distinct-item counts are not interchangeable and should not be added together as a paper total. The status API exposes raw-record lifecycle counts separately from the run write counters.

### Medallion interpretation

The project follows the medallion pattern across existing storage components; it does not have separate Spark jobs or a single `bronze/`, `silver/`, `gold/` directory hierarchy.

| **Layer**  | **Implemented representation**                                                  | **Contents**                                                                                                                                                             |
| ---------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Bronze** | MinIO objects plus `raw_ingestion_records` metadata in PostgreSQL               | Original source response bytes, object key, checksum, source and run lineage.                                                                                            |
| **Silver** | Normalized PostgreSQL tables plus source-specific Parquet snapshots             | Canonical research records, authors, topics, source links and validated source metadata. Duplicate candidates are recorded for human review rather than silently merged. |
| **Gold**   | Kimball-style Parquet tables under `data/parquet/warehouse/`, queried by DuckDB | Dimension, fact and bridge datasets for dashboard analytics and drill-down.                                                                                              |

`GET /ingestion/status` reports source/run status and processing counters. It is a read-only status view. The authenticated administrator refresh flow exists in the backend; whether a refresh button is exposed in the admin interface depends on the current UI and should not be inferred from status visibility alone.

## PostgreSQL and warehouse design

`database/schema.sql` defines the operational relational schema. It includes accounts/profiles and departments, programmes and topics; research items, authors, references, topics and source provenance; collections and saves; posts, links, comments and votes; ingestion sources/runs/raw-object records; activity events and flags; recommendation graph snapshots; and evaluation runs/metrics. `database/init/001_extensions.sql` enables database extensions for a newly initialized PostgreSQL data directory. Additional schema changes are documented under `database/migrations/`.

The analytical export in `services/data-ml/warehouse/etl.py` creates a Kimball-style star schema. It currently exports dimensions `dim_departments`, `dim_programmes`, `dim_users`, `dim_topics`, `dim_research_items`, and `dim_date`; facts `fact_activity`, `fact_saves`, `fact_posts`, `fact_comments`, and `fact_collaborations`; and bridges `bridge_item_topics`, `bridge_post_topics`, `bridge_post_items`, and `bridge_user_interests`.

The ETL writes Parquet files through temporary files before replacing targets, checks written row counts by reading each file back with DuckDB, and records a `warehouse_export` run in `ingestion_runs`. Analytics registers those Parquet files as DuckDB views, applies supported date/member/department/topic/source filters, and serves overview and drill-down responses. Since it is a snapshot, refresh the warehouse after changes that should be reflected in charts.

## Search, embeddings, and deduplication

The paper search API supports three modes:

1. **Keyword:** PostgreSQL full-text search over indexed paper metadata.
2. **Semantic:** cosine similarity against stored 384-dimensional `all-MiniLM-L6-v2` embeddings using pgvector.
3. **Hybrid:** combines keyword and semantic ranked lists using Reciprocal Rank Fusion (RRF, `k = 60`) and adds exact identifier/title and metadata-quality signals.

Embeddings are generated by the Data/ML service's explicit embedding pipeline, not automatically by ingestion. The model is CPU-only in the Compose image and is cached in the `model_cache` volume. Semantic retrieval can therefore have limited coverage until records have embeddings.

Duplicate-paper candidates use exact DOI/identifier handling, `pg_trgm` title similarity, and corroborating author/year/topic signals. Candidate rows are reviewable and merge operations are explicit. The implementation does **not** use MinHash or LSH. Author matching is a diagnostic candidate process; there is no normalized affiliation field or automatic identity merge.

The frontend search also connects library, people, and discussion result types through their existing API functionality; these are not all paper-search modes and can have separate filters and result shapes.

## Recommendations and graph analysis

Paper ranking combines available signals: profile/topic interest overlap, user-to-paper embedding similarity, collaborative co-saves, saves by Louvain community peers, citation PageRank and catalogue popularity. Previously saved items and synthetic fixture papers are excluded. Paper cards include reason text based on matched interests or collaborative/popularity signals.

Researcher ranking uses member/profile embeddings, shared topics, graph neighborhood/community information, and available affiliation or activity signals. Reasons are derived from shared interests or related profile/graph signals. A new or inactive member falls back to popularity/citation and department/role signals when personalization evidence is absent. Recommendations are computed for the authenticated session identity; the client does not select an arbitrary user ID.

NetworkX builds a member graph from shared interests, saves/interactions and coauthorship-related signals; Louvain community detection labels groups. Citation edges feed a PageRank calculation. These features depend on the current catalogue and activity and should not be interpreted as causal measures of research quality.

## Research assistant

The assistant provides Fastify-proxied `POST /assistant/ask`, `/assistant/summarize`, and `/assistant/compare` routes. For questions, it reuses hybrid paper retrieval, excludes synthetic fixture papers, and sends up to five retrieved records to Groq Chat Completions. Responses return citations validated against retrieved item IDs and the retrieved abstract evidence displayed by the UI. Summarize/compare operations require sufficiently long abstracts (at least 120 characters).

**Known limitations:** the ingested catalogue contains metadata and abstracts, not downloaded PDFs or indexed full-text passages. Answers are abstract-grounded, so they may omit evidence only present in the full paper. Generation requires a valid locally configured Groq API credential and external connectivity; when unavailable, generation fails rather than substituting a fabricated answer. Prompts/conversation history are not persisted by this service; browser conversation state is transient. No quality score or benchmark is claimed here.

## Analytics, trends, and monitoring

The analytics dashboard calls Fastify's `/analytics/overview` and `/analytics/drilldown` routes, which proxy to DuckDB-backed warehouse queries. Implemented views include summary indicators, department/topic/publication and activity series, saved/discussed item signals, collaboration data, supported filters, and drill-downs. Exact values reflect the last exported Parquet snapshot, not necessarily the latest PostgreSQL transaction.

The trends endpoint aggregates real, non-synthetic searches, saves, views, clicks, posts and comments. Topic association uses normalized full-phrase matching. Topic growth is emitted only when both equal-length comparison windows have at least ten relevant actions; a sudden-growth flag requires at least 100% growth after that minimum. Monitoring flags repeated identical searches (at least 20 by an account/day) and identical non-deleted posts (at least three by an account/day). Flags are informational and do not automatically take action on an account.

These are explicit rules, not Isolation Forest or Z-score detectors. Synthetic users/events are filtered from live trends and monitoring. Where only synthetic fixtures exist, empty live trend/flag results are expected and should not be described as evidence of real activity.

## Algorithms: implemented and not implemented

| **Method**                            | **Repository status** | **Actual use**                                                                                                                     |
| ------------------------------------- | --------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Keyword full-text search              | **Implemented**       | PostgreSQL full-text ranking for paper retrieval.                                                                                  |
| Vector embeddings / cosine similarity | **Implemented**       | pgvector paper/member similarity with `all-MiniLM-L6-v2`; corpus coverage depends on embedding jobs.                               |
| RRF                                   | **Implemented**       | Hybrid keyword + vector paper ranking (`k=60`), with additional exact/quality signals.                                             |
| MinHash / LSH                         | **Not implemented**   | Not found in executable source; duplicate candidate generation uses identifier/title trigram and corroborating metadata instead.   |
| PageRank                              | **Implemented**       | Citation-graph signal for paper ranking and cold-start recommendations.                                                            |
| Louvain communities                   | **Implemented**       | NetworkX researcher graph communities, used in graph and recommendation signals.                                                   |
| FP-Growth                             | **Not implemented**   | No executable FP-Growth association-rule pipeline found. Co-saved recommendation logic is direct collaborative SQL, not FP-Growth. |
| Isolation Forest                      | **Not implemented**   | No executable Isolation Forest detector found. Monitoring uses deterministic count/duplicate rules.                                |
| Z-score anomaly detection             | **Not implemented**   | No executable Z-score detector found. Trend rules use minimum counts and growth thresholds.                                        |
| Ward hierarchical clustering          | **Not implemented**   | No executable Ward/Agglomerative clustering step found.                                                                            |

`scikit-learn` is present in the Python dependency set, but a dependency alone is not evidence that any of these algorithms is implemented or used.

## Synthetic data and known limitations

The deterministic fixture generator creates university members, activity and clearly marked synthetic research records for development/evaluation. Synthetic members use an `is_synthetic` flag; synthetic papers are marked with a fixture publisher; activity carries synthetic metadata. Versioned ground-truth CSVs are fixtures outside PostgreSQL. The generator inserts fixtures with conflict handling and does not replace real members.

The generator's documented course minimums are 6 departments, 50 members, 500 papers, 600 posts, 1,500 comments, and 12,000 save/view/search events. These are target fixture thresholds, not a claim about the current live database counts. Synthetic examples support demonstrations and planted-case tests; they are not real users, papers, or naturally observed behavior. Recommendation and trend conclusions from these records must be labeled as synthetic.

Additional limitations:

- No full-text/PDF corpus is ingested for the assistant.
- OpenAlex's free publication-date synchronization can miss older corrections outside its overlap; arXiv uses submitted-date bounds.
- Source affiliations are retained in source/raw and Parquet data where available, but the frozen normalized schema has no institution-affiliation field.
- Duplicate candidates and author matches are review signals, not automatic merges or verified identities.
- Recommendation evaluation lacks independent held-out user-to-paper judgments.
- Trend ground truth contains planted positive spikes but no negative cases, so it cannot establish balanced precision/recall.
- Search relevance judgments are derived from topic metadata and are a weak proxy for human relevance.

## Local setup and execution

### Prerequisites

- Docker Desktop with Docker Compose.
- For host-side JavaScript commands: Node.js `>=24.22.3` and pnpm `11.5.2` (the Compose API image activates this pnpm version itself).
- Docker Compose builds and runs the Python service. For host-side Python jobs/tests, use Python 3.12 and install the Data/ML requirements into a virtual environment.
- An environment file populated locally from `.env.example`. Keep `.env` out of version control. Compose requires PostgreSQL, MinIO and JWT settings; Groq generation additionally requires a locally configured Groq key. Do not put credentials in shell history or commit them.

### First-time local database setup

1. From the project root, create and locally edit `.env` using the safe example template. Supply unique local values for the required Compose settings; optional integrations can remain unset if you do not use them.
   ```
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   # Edit .env locally; do not print it or commit it.
   ```
2. Start PostgreSQL and MinIO so the initial schema can be applied.
   ```
   docker compose up -d postgres minio
   docker compose ps
   ```
3. **Only for a brand-new empty PostgreSQL database**, apply the base schema and the additive post-link migration. The extension initializer runs when PostgreSQL initializes a new data directory.
   ```
   Get-Content -Raw .\database\schema.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   Get-Content -Raw .\database\migrations\002_post_links.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   ```
   For an existing project database, preserve it and apply only migrations that are not already applied; do not recreate the database or its Compose volumes. See [database/migrations/README.md](database/migrations/README.md).
4. Build and start the application services.
   ```
   docker compose up -d --build
   docker compose ps
   ```
5. Open the web app at [http://localhost:5173](http://localhost:5173/). The API and Data/ML service health endpoints are [http://localhost:4001/health](http://localhost:4001/health) and [http://localhost:8000/health](http://localhost:8000/health).

### Optional fixture, ingestion, embedding, and warehouse jobs

These jobs write application or derived data. Review their source and target before running against a non-disposable environment. They do not require deleting existing data.

```
# Deterministic synthetic fixtures; all fixture rows are marked synthetic.
.\services\data-ml\.venv\Scripts\python.exe .\services\data-ml\scripts\generate_synthetic_data.py --db-host localhost --seed 20261123 --as-of 2026-11-23

# From the Data/ML container, run metadata ingestion (requires configured external access).
docker compose exec data-ml python -m scripts.ingestion.run_ingestion --db-host postgres --minio-endpoint minio --sources OpenAlex arXiv RSS --limit-per-source 250

# Optional reviewed-candidate and embedding jobs (embeddings process missing records in batches).
docker compose exec data-ml python -m scripts.search.run_dedup
docker compose exec data-ml python -m scripts.search.embed_corpus --batch-size 32

# Refresh the analytical Parquet star schema from current PostgreSQL data.
docker compose exec data-ml python -m warehouse.etl
```

Use the admin-authenticated API refresh route for an on-demand ingestion refresh; do not call the Data/ML internal endpoint without its expected signed admin session. Ingestion status is available at `GET /ingestion/status`.

### Host-side development and verification commands

```
pnpm install
# Run the web and API dev commands in separate terminals.
pnpm --filter @chanakya/web run dev
pnpm --filter @chanakya/api run dev

pnpm --filter @chanakya/web run build
pnpm --filter @chanakya/api run build
pnpm --filter @chanakya/api run test

# Optional host Python environment (the ML package install downloads the CPU model stack).
py -3.12 -m venv .\services\data-ml\.venv
.\services\data-ml\.venv\Scripts\python.exe -m pip install -r .\services\data-ml\requirements-base.txt
.\services\data-ml\.venv\Scripts\python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -r .\services\data-ml\requirements-ml.txt
.\services\data-ml\.venv\Scripts\python.exe -m pip install pytest
Set-Location .\services\data-ml
.\.venv\Scripts\python.exe -m pytest .\tests -q
```

The API uses port `4001` on the host in Compose; Vite proxies `/api` to it. Python tests require the Data/ML Python dependencies. The host-side Python command above assumes a suitable Python environment; the same suite can be run inside a built Data/ML container with `docker compose exec data-ml python -m pytest tests -q` if pytest is installed there.

## Testing and evaluation evidence

The repository contains API tests for accounts, admin access, discussions and library flows, and Python tests for search, recommendations, assistant, trends and security. The recorded project verification before this documentation-only edit reported:

| **Check**                 | **Observed result**                                                                      |
| ------------------------- | ---------------------------------------------------------------------------------------- |
| Frontend production build | Passed.                                                                                  |
| Fastify API test suite    | 13 tests passed.                                                                         |
| Data/ML Python suite      | 32 tests passed; two FastAPI deprecation warnings were reported.                         |
| Compose service health    | PostgreSQL, MinIO, API, Data/ML, and web reported healthy in the observed running stack. |

These are project test/build results, not model benchmark scores. Search evaluation code computes standard ranking measures (including MRR and recall/nDCG-style measures) from topic-link judgments; dedup evaluation uses planted ground-truth CSV cases. Recommendation ranking has no independent held-out judgments, and trend fixtures contain positives only, so recommendation precision/recall and balanced trend-detection scores are not claimed. The optional search evaluation command writes evaluation rows to PostgreSQL; run it only when you intend to record a new evaluation run:

```
docker compose exec data-ml python -m scripts.search.evaluate --query-limit 20
```

## Repository map

| **Path**               | **Purpose**                                                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `apps/web/`            | React application, route pages, API client and styles.                                                                   |
| `apps/api/`            | Fastify application, authentication, library/discussion/admin routes and Data/ML proxy.                                  |
| `services/data-ml/`    | FastAPI, ingestion, retrieval, embeddings, recommendations, trends, assistant and DuckDB warehouse code.                 |
| `database/schema.sql`  | PostgreSQL schema.                                                                                                       |
| `database/migrations/` | Additive database migration instructions and SQL.                                                                        |
| `database/init/`       | PostgreSQL initialization SQL for a new data directory.                                                                  |
| `data/ground-truth/`   | Versioned synthetic evaluation fixtures.                                                                                 |
| `data/parquet/`        | Source snapshots and exported analytics warehouse files.                                                                 |
| `pipelines/`           | Supporting ingestion, Parquet, and warehouse documentation.                                                              |
| `evaluation/`          | Evaluation documentation and result artifacts; the scripts directory is reserved and has no standalone evaluation suite. |
| `docs/report/`         | Project report and supporting material.                                                                                  |
| `docker-compose.yml`   | Local multi-service orchestration and persistent volume declarations.                                                    |

## Application URLs

| **Module**         | **URL**                                                                          |
| ------------------ | -------------------------------------------------------------------------------- |
| Web application    | [http://localhost:5173](http://localhost:5173/)                                  |
| Search             | [http://localhost:5173/search](http://localhost:5173/search)                     |
| Community          | [http://localhost:5173/community](http://localhost:5173/community)               |
| Library            | [http://localhost:5173/library](http://localhost:5173/library)                   |
| People directory   | [http://localhost:5173/people](http://localhost:5173/people)                     |
| Recommendations    | [http://localhost:5173/recommendations](http://localhost:5173/recommendations)   |
| Trends             | [http://localhost:5173/trends](http://localhost:5173/trends)                     |
| Research assistant | [http://localhost:5173/assistant](http://localhost:5173/assistant)               |
| Admin ingestion    | [http://localhost:5173/admin/ingestion](http://localhost:5173/admin/ingestion)   |
| Admin monitoring   | [http://localhost:5173/admin/monitoring](http://localhost:5173/admin/monitoring) |
| Admin analytics    | [http://localhost:5173/admin/analytics](http://localhost:5173/admin/analytics)   |
| Fastify API health | [http://localhost:4001/health](http://localhost:4001/health)                     |
| Data/ML API health | [http://localhost:8000/health](http://localhost:8000/health)                     |
| MinIO console      | [http://localhost:9002](http://localhost:9002/)                                  |
