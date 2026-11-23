# Chanakya Research Commons

Chanakya Research Commons is a university research social and library platform.

## Approved technology stack

- Frontend: React with TypeScript
- Main backend: Node.js with TypeScript and Fastify
- Data/ML service: Python with FastAPI
- Operational database: PostgreSQL with pgvector and pg_trgm
- Object storage: MinIO
- Analytical storage: Parquet
- Analytical database: DuckDB
- Graph analysis: NetworkX
- Embeddings: sentence-transformers `all-MiniLM-L6-v2` (384 dimensions)
- Deployment: Docker Compose
- API communication: REST

## High-level architecture

The React frontend communicates with the Fastify backend through REST APIs. The backend coordinates operational data in PostgreSQL and object storage workflows in MinIO. The FastAPI service provides data, embedding, and graph-analysis capabilities. Analytical datasets are exported to Parquet and queried through DuckDB.

## Directory overview

- `apps/web/`: React frontend.
- `apps/api/`: Node.js and Fastify backend.
- `services/data-ml/`: Python and FastAPI data/ML service.
- `database/`: PostgreSQL schema and migration documentation.
- `data/`: Raw, processed, synthetic, ground-truth, and Parquet data areas.
- `pipelines/`: MinIO ingestion, Parquet, and DuckDB warehouse workflows.
- `evaluation/`: Evaluation scripts and generated results.
- `docs/report/`: Project report and supporting documentation.
- `docker/`: Docker-related documentation.

## Development stages

Implementation is staged to establish project structure, environment configuration, database design, application services, data pipelines, evaluation, and deployment. Setup instructions and feature implementation will be completed in later steps.

