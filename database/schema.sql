-- =====================================================================
-- Chanakya Research Commons: PostgreSQL schema (trimmed v2.0)
-- Requires PostgreSQL 15+ with the pgvector extension.
-- Run:  psql "$DATABASE_URL" -f schema.sql
-- RULE: do not change this file without the project owner's approval.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Generic updated_at trigger ------------------------------------------
CREATE OR REPLACE FUNCTION touch_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END $$;

-- =====================================================================
-- A. IDENTITY AND PROFILES (F1)
-- =====================================================================

CREATE TABLE departments (
  department_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name          VARCHAR(120) NOT NULL UNIQUE,
  code          VARCHAR(30)  UNIQUE,
  description   TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Topics are reusable across profiles, posts, papers and trends.
-- parent_topic_id gives the hierarchy needed for F9 drill-down.
CREATE TABLE topics (
  topic_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name             VARCHAR(150) NOT NULL UNIQUE,
  normalized_name  VARCHAR(150) NOT NULL UNIQUE,
  parent_topic_id  UUID REFERENCES topics(topic_id) ON DELETE SET NULL,
  description      TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (parent_topic_id IS NULL OR parent_topic_id <> topic_id)
);
CREATE INDEX idx_topics_parent ON topics(parent_topic_id);

-- users = account + profile merged (1:1 data, one less join)
CREATE TABLE users (
  user_id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email                    VARCHAR(255) NOT NULL UNIQUE,
  password_hash            TEXT NOT NULL,
  role                     VARCHAR(20) NOT NULL
                             CHECK (role IN ('student','faculty','researcher','admin')),
  department_id            UUID REFERENCES departments(department_id),
  full_name                VARCHAR(150) NOT NULL,
  bio                      TEXT,
  profile_image_url        TEXT,
  personal_website         TEXT,
  publication_url          TEXT,
  research_interests_text  TEXT,
  is_active                BOOLEAN NOT NULL DEFAULT true,
  email_verified           BOOLEAN NOT NULL DEFAULT false,
  is_synthetic             BOOLEAN NOT NULL DEFAULT false,  -- lets real users replace synthetic ones, no schema change
  embedding                vector(384),                     -- F5 people search, F6 matching
  embedding_model          VARCHAR(150),
  search_vector            tsvector GENERATED ALWAYS AS (
                             to_tsvector('english',
                               coalesce(full_name,'') || ' ' ||
                               coalesce(bio,'') || ' ' ||
                               coalesce(research_interests_text,''))
                           ) STORED,
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_users_department ON users(department_id);
CREATE INDEX idx_users_search     ON users USING GIN (search_vector);
CREATE INDEX idx_users_embedding  ON users USING hnsw (embedding vector_cosine_ops);
CREATE TRIGGER trg_users_touch BEFORE UPDATE ON users
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE user_interests (
  user_id            UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  topic_id           UUID NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
  proficiency_level  VARCHAR(30),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, topic_id)
);
CREATE INDEX idx_user_interests_topic ON user_interests(topic_id);

-- =====================================================================
-- B. SOCIAL AND COMMUNITY (F1, F2)
-- =====================================================================

CREATE TABLE user_follows (
  follower_id  UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  followed_id  UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (follower_id, followed_id),
  CHECK (follower_id <> followed_id)
);
CREATE INDEX idx_user_follows_followed ON user_follows(followed_id);

CREATE TABLE topic_follows (
  user_id     UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  topic_id    UUID NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, topic_id)
);
CREATE INDEX idx_topic_follows_topic ON topic_follows(topic_id);

-- =====================================================================
-- C. RESEARCH LIBRARY AND INGESTION (F3, F4)
--    (defined before posts so post_items can reference research_items)
-- =====================================================================

CREATE TABLE research_items (
  item_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_type          VARCHAR(20) NOT NULL CHECK (item_type IN ('paper','article','link')),
  title              TEXT NOT NULL,
  abstract           TEXT,
  doi                VARCHAR(255),   -- store NORMALIZED (lowercase, no URL prefix)
  arxiv_id           VARCHAR(100),   -- store NORMALIZED (no version suffix)
  canonical_url      TEXT,           -- store NORMALIZED
  publication_date   DATE,
  publisher          VARCHAR(255),
  journal_name       VARCHAR(255),
  language           VARCHAR(20),
  citation_count     INTEGER NOT NULL DEFAULT 0,
  merged_into_item_id UUID REFERENCES research_items(item_id),  -- reversible dedup merge
  embedding          vector(384),    -- all-MiniLM-L6-v2 (locked)
  embedding_model    VARCHAR(150),
  search_vector      tsvector GENERATED ALWAYS AS (
                       to_tsvector('english',
                         coalesce(title,'') || ' ' || coalesce(abstract,''))
                     ) STORED,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (merged_into_item_id IS NULL OR merged_into_item_id <> item_id)
);
-- Partial unique indexes: nullable identifiers, unique only when present
CREATE UNIQUE INDEX uq_items_doi   ON research_items(doi)           WHERE doi IS NOT NULL AND merged_into_item_id IS NULL;
CREATE UNIQUE INDEX uq_items_arxiv ON research_items(arxiv_id)      WHERE arxiv_id IS NOT NULL AND merged_into_item_id IS NULL;
CREATE UNIQUE INDEX uq_items_url   ON research_items(canonical_url) WHERE canonical_url IS NOT NULL AND merged_into_item_id IS NULL;
CREATE INDEX idx_items_pubdate   ON research_items(publication_date);
CREATE INDEX idx_items_merged    ON research_items(merged_into_item_id);
CREATE INDEX idx_items_search    ON research_items USING GIN (search_vector);
CREATE INDEX idx_items_embedding ON research_items USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_items_title_trgm ON research_items USING GIN (title gin_trgm_ops);
CREATE TRIGGER trg_items_touch BEFORE UPDATE ON research_items
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE authors (
  author_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  full_name            VARCHAR(255) NOT NULL,
  normalized_name      VARCHAR(255) NOT NULL,
  external_author_id   VARCHAR(255),                                  -- e.g. OpenAlex author ID
  canonical_author_id  UUID REFERENCES authors(author_id),            -- NULL = this row is canonical; else it is a name variant
  user_id              UUID REFERENCES users(user_id) ON DELETE SET NULL, -- link paper authors to members
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (canonical_author_id IS NULL OR canonical_author_id <> author_id)
);
CREATE INDEX idx_authors_norm_trgm ON authors USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX idx_authors_canonical ON authors(canonical_author_id);
CREATE INDEX idx_authors_user      ON authors(user_id);
CREATE UNIQUE INDEX uq_authors_external ON authors(external_author_id) WHERE external_author_id IS NOT NULL;

CREATE TABLE item_authors (
  item_id       UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  author_id     UUID NOT NULL REFERENCES authors(author_id) ON DELETE CASCADE,
  author_order  INTEGER NOT NULL,
  author_role   VARCHAR(50),
  PRIMARY KEY (item_id, author_id)
);
CREATE INDEX idx_item_authors_author ON item_authors(author_id);

-- Citation graph (PageRank). cited_item_id is NULL while the cited paper
-- is not ingested; the external ID keeps the edge so it can be resolved later.
CREATE TABLE item_references (
  reference_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  citing_item_id     UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  cited_item_id      UUID REFERENCES research_items(item_id) ON DELETE CASCADE,
  cited_external_id  VARCHAR(255),
  source             VARCHAR(50) NOT NULL,
  CHECK (cited_item_id IS NOT NULL OR cited_external_id IS NOT NULL),
  CHECK (cited_item_id IS NULL OR cited_item_id <> citing_item_id)
);
CREATE UNIQUE INDEX uq_refs_resolved   ON item_references(citing_item_id, cited_item_id)     WHERE cited_item_id IS NOT NULL;
CREATE UNIQUE INDEX uq_refs_unresolved ON item_references(citing_item_id, cited_external_id) WHERE cited_item_id IS NULL;
CREATE INDEX idx_refs_cited ON item_references(cited_item_id);

CREATE TABLE item_topics (
  item_id            UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  topic_id           UUID NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
  assignment_method  VARCHAR(30) NOT NULL CHECK (assignment_method IN ('source','manual','clustering','keyword','embedding')),
  confidence         NUMERIC(5,4),
  PRIMARY KEY (item_id, topic_id)
);
CREATE INDEX idx_item_topics_topic ON item_topics(topic_id, item_id);

CREATE TABLE collections (
  collection_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  name           VARCHAR(150) NOT NULL,
  description    TEXT,
  is_private     BOOLEAN NOT NULL DEFAULT true,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (collection_id, user_id)   -- target of the ownership FK below
);

-- Every save also feeds the university-wide library (save count = COUNT here).
-- Trimmed model: one saved item sits in at most one collection.
-- Ownership is enforced by the composite FK: the collection must belong to the same user.
CREATE TABLE saved_items (
  saved_item_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  item_id        UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  collection_id  UUID,
  private_note   TEXT,
  saved_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, item_id),
  FOREIGN KEY (collection_id, user_id) REFERENCES collections(collection_id, user_id)
);
CREATE INDEX idx_saved_item ON saved_items(item_id);
CREATE INDEX idx_saved_collection ON saved_items(collection_id);

CREATE MATERIALIZED VIEW mv_item_save_counts AS
  SELECT item_id, COUNT(*)::int AS save_count
  FROM saved_items GROUP BY item_id;
CREATE UNIQUE INDEX uq_mv_item_save_counts ON mv_item_save_counts(item_id);
-- Refresh with: REFRESH MATERIALIZED VIEW CONCURRENTLY mv_item_save_counts;

-- ---- Ingestion (F4) -------------------------------------------------

CREATE TABLE ingestion_sources (
  source_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source_name  VARCHAR(100) NOT NULL UNIQUE,        -- OpenAlex, arXiv, Semantic Scholar, RSS:<feed>
  source_type  VARCHAR(30) NOT NULL CHECK (source_type IN ('api','rss','manual')),
  base_url     TEXT,
  is_active    BOOLEAN NOT NULL DEFAULT true,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Also logs transform and warehouse-export steps (cheap pipeline evidence).
CREATE TABLE ingestion_runs (
  run_id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_type          VARCHAR(30) NOT NULL DEFAULT 'ingest'
                      CHECK (run_type IN ('ingest','transform','warehouse_export')),
  pipeline_name     VARCHAR(60),                   -- e.g. 'openalex_papers', 'export_fact_activity'; watermark is tracked per pipeline
  source_id         UUID REFERENCES ingestion_sources(source_id),   -- NULL for non-source steps
  started_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at      TIMESTAMPTZ,
  status            VARCHAR(20) NOT NULL CHECK (status IN ('running','success','failed','partial')),
  watermark         TEXT,                          -- last updated date / cursor, for incremental refresh
  records_fetched   INTEGER NOT NULL DEFAULT 0,
  records_inserted  INTEGER NOT NULL DEFAULT 0,
  records_updated   INTEGER NOT NULL DEFAULT 0,
  error_message     TEXT
);
CREATE INDEX idx_runs_source ON ingestion_runs(source_id, started_at);

-- Raw bytes live in MinIO (immutable). Postgres keeps only the pointer + checksum.
CREATE TABLE raw_ingestion_records (
  raw_record_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id              UUID NOT NULL REFERENCES ingestion_runs(run_id),
  source_id           UUID NOT NULL REFERENCES ingestion_sources(source_id),
  external_record_id  TEXT,
  object_key          TEXT NOT NULL,               -- e.g. raw/openalex/2026-11-24/<sha256>.json
  content_type        VARCHAR(100),
  checksum_sha256     VARCHAR(64) NOT NULL,
  fetched_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  processing_status   VARCHAR(20) NOT NULL DEFAULT 'pending'
                        CHECK (processing_status IN ('pending','processed','failed','skipped')),
  processed_at        TIMESTAMPTZ,
  UNIQUE (source_id, checksum_sha256)              -- same response is never stored or reprocessed twice
);
CREATE INDEX idx_raw_pending ON raw_ingestion_records(processing_status) WHERE processing_status = 'pending';

-- Same paper from several sources = one research_items row, many rows here.
CREATE TABLE research_item_sources (
  item_source_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id             UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  source_id           UUID NOT NULL REFERENCES ingestion_sources(source_id),
  external_record_id  TEXT NOT NULL,
  raw_record_id       UUID REFERENCES raw_ingestion_records(raw_record_id),
  source_url          TEXT,
  last_seen_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (source_id, external_record_id)
);
CREATE INDEX idx_item_sources_item ON research_item_sources(item_id);

-- Near-duplicate detection output (MinHash/LSH, embeddings, title similarity)
CREATE TABLE duplicate_candidates (
  candidate_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_a_id     UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  item_b_id     UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  similarity    NUMERIC(6,5) NOT NULL,
  method        VARCHAR(40) NOT NULL,
  status        VARCHAR(20) NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','merged','rejected')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (item_a_id < item_b_id),                  -- one consistent order per pair
  UNIQUE (item_a_id, item_b_id, method)
);

-- =====================================================================
-- B (cont). POSTS AND DISCUSSIONS (F2)
-- =====================================================================

CREATE TABLE posts (
  post_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  author_id      UUID NOT NULL REFERENCES users(user_id),
  content        TEXT NOT NULL,
  visibility     VARCHAR(20) NOT NULL DEFAULT 'public' CHECK (visibility IN ('public','university','followers')),
  is_deleted     BOOLEAN NOT NULL DEFAULT false,
  search_vector  tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(content,''))) STORED,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_posts_author  ON posts(author_id, created_at);
CREATE INDEX idx_posts_created ON posts(created_at);
CREATE INDEX idx_posts_search  ON posts USING GIN (search_vector);
CREATE TRIGGER trg_posts_touch BEFORE UPDATE ON posts
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE post_topics (
  post_id   UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  topic_id  UUID NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
  PRIMARY KEY (post_id, topic_id)
);
CREATE INDEX idx_post_topics_topic ON post_topics(topic_id);

CREATE TABLE post_items (
  post_id      UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  item_id      UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  attached_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (post_id, item_id)
);
CREATE INDEX idx_post_items_item ON post_items(item_id);

CREATE TABLE post_links (
  post_link_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  post_id       UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  url           TEXT NOT NULL CHECK (url ~* '^https?://'),
  label         VARCHAR(200),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (post_id, url)
);
CREATE INDEX idx_post_links_post ON post_links(post_id);

CREATE TABLE comments (
  comment_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  post_id            UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  author_id          UUID NOT NULL REFERENCES users(user_id),
  parent_comment_id  UUID,
  content            TEXT NOT NULL,
  is_deleted         BOOLEAN NOT NULL DEFAULT false,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (comment_id, post_id),
  -- A reply must be on the same post as its parent (skipped when parent is NULL)
  FOREIGN KEY (parent_comment_id, post_id) REFERENCES comments(comment_id, post_id)
);
CREATE INDEX idx_comments_post   ON comments(post_id, created_at);
CREATE INDEX idx_comments_parent ON comments(parent_comment_id);
CREATE TRIGGER trg_comments_touch BEFORE UPDATE ON comments
  FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

-- Upvotes only for now. comment_votes deferred (add later if time allows).
CREATE TABLE post_votes (
  user_id     UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  post_id     UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  vote_type   SMALLINT NOT NULL DEFAULT 1 CHECK (vote_type = 1),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, post_id)
);
CREATE INDEX idx_post_votes_post ON post_votes(post_id);

-- =====================================================================
-- D. SEARCH AND AI RETRIEVAL (F5, F8)
-- =====================================================================

CREATE TABLE research_item_passages (
  passage_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id          UUID NOT NULL REFERENCES research_items(item_id) ON DELETE CASCADE,
  passage_text     TEXT NOT NULL,
  section_name     VARCHAR(150),
  page_number      INTEGER,
  source_url       TEXT,
  passage_order    INTEGER NOT NULL,
  embedding        vector(384),
  embedding_model  VARCHAR(150),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (item_id, passage_order)
);
CREATE INDEX idx_passages_embedding ON research_item_passages USING hnsw (embedding vector_cosine_ops);

-- One row per assistant question. citations = [{item_id, passage_id, quoted_text, order}]
CREATE TABLE assistant_queries (
  query_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          UUID REFERENCES users(user_id) ON DELETE SET NULL,
  question         TEXT NOT NULL,
  answer           TEXT,
  retrieved        JSONB NOT NULL DEFAULT '[]',   -- passages shown to the user for checking
  citations        JSONB NOT NULL DEFAULT '[]',
  model_name       VARCHAR(100),
  latency_ms       INTEGER,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_assistant_user ON assistant_queries(user_id, created_at);

-- =====================================================================
-- E. ACTIVITY AND INTELLIGENCE (F6, F7, F9)
-- =====================================================================

-- Central mining table. Operational tables stay authoritative for saves/posts/follows.
-- metadata conventions:
--   search: {"result_count": int, "panel": "...", "results_shown": [item_id,...]}
--   click : {"query_event_id": uuid, "rank": int}   (target_item_id = clicked item)
CREATE TABLE activity_events (
  event_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          UUID REFERENCES users(user_id) ON DELETE SET NULL,
  event_type       VARCHAR(30) NOT NULL
                     CHECK (event_type IN ('view','search','click','save','unsave','post','comment','upvote','follow','unfollow')),
  target_item_id   UUID REFERENCES research_items(item_id) ON DELETE SET NULL,
  target_post_id   UUID REFERENCES posts(post_id) ON DELETE SET NULL,
  target_user_id   UUID REFERENCES users(user_id) ON DELETE SET NULL,
  search_query     TEXT,
  metadata         JSONB NOT NULL DEFAULT '{}',
  occurred_at      TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_events_time      ON activity_events(occurred_at);
CREATE INDEX idx_events_user_time ON activity_events(user_id, occurred_at);
CREATE INDEX idx_events_type_time ON activity_events(event_type, occurred_at);
CREATE INDEX idx_events_item      ON activity_events(target_item_id) WHERE target_item_id IS NOT NULL;
-- Future scaling (report only): PARTITION BY RANGE (occurred_at), monthly.

-- Researcher network. Undirected pairs stored once (source < target).
-- snapshot_label replaces a separate snapshot table, e.g. '2026-11-24_louvain'.
CREATE TABLE graph_edges (
  graph_edge_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  snapshot_label     VARCHAR(100) NOT NULL,
  source_user_id     UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  target_user_id     UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  relationship_type  VARCHAR(40) NOT NULL
                       CHECK (relationship_type IN ('shared_interest','shared_saves','interaction','coauthor')),
  weight             NUMERIC(10,6) NOT NULL,
  evidence_count     INTEGER NOT NULL,
  evidence           JSONB NOT NULL DEFAULT '{}',
  generated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (source_user_id < target_user_id),
  UNIQUE (snapshot_label, source_user_id, target_user_id, relationship_type)
);
CREATE INDEX idx_graph_edges_src ON graph_edges(snapshot_label, source_user_id);
CREATE INDEX idx_graph_edges_tgt ON graph_edges(snapshot_label, target_user_id);

CREATE TABLE user_communities (
  snapshot_label  VARCHAR(100) NOT NULL,
  user_id         UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  community_id    INTEGER NOT NULL,
  PRIMARY KEY (snapshot_label, user_id)
);

CREATE TABLE topic_trend_snapshots (
  trend_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic_id        UUID NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
  window_start    TIMESTAMPTZ NOT NULL,
  window_end      TIMESTAMPTZ NOT NULL,
  mention_count   INTEGER NOT NULL,
  previous_count  INTEGER NOT NULL,
  growth_rate     NUMERIC(10,4),
  trend_score     NUMERIC(10,4) NOT NULL,
  calculated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (window_end > window_start)
);
CREATE INDEX idx_trend_topic_window ON topic_trend_snapshots(topic_id, window_start);

CREATE TABLE monitoring_alerts (
  alert_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic_id      UUID REFERENCES topics(topic_id) ON DELETE SET NULL,
  alert_type    VARCHAR(40) NOT NULL CHECK (alert_type IN ('topic_spike','activity_burst','other')),
  severity      VARCHAR(20) NOT NULL CHECK (severity IN ('low','medium','high')),
  title         VARCHAR(255) NOT NULL,
  description   TEXT NOT NULL,
  related_data  JSONB NOT NULL DEFAULT '{}',
  status        VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','resolved')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at   TIMESTAMPTZ
);
CREATE INDEX idx_alerts_status ON monitoring_alerts(status, created_at);

-- Flags go to admin review. Never auto-ban.
CREATE TABLE activity_flags (
  flag_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        UUID REFERENCES users(user_id) ON DELETE CASCADE,
  event_id       UUID REFERENCES activity_events(event_id) ON DELETE SET NULL,
  detector_name  VARCHAR(100) NOT NULL,
  anomaly_score  NUMERIC(10,6),
  reason         TEXT NOT NULL,
  status         VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open','confirmed','dismissed')),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  reviewed_by    UUID REFERENCES users(user_id),
  reviewed_at    TIMESTAMPTZ
);
CREATE INDEX idx_flags_status ON activity_flags(status, created_at);

-- =====================================================================
-- F. EVALUATION
-- Ground truth lives in versioned CSV files (ground_truth/*.csv) with a loader.
-- Recommendations are computed on the fly; evaluate them offline with these tables.
-- =====================================================================

CREATE TABLE evaluation_runs (
  evaluation_run_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  feature_name       VARCHAR(60) NOT NULL,     -- F5_search, F5_dedup, F6_recs, F7_spam, ...
  algorithm_name     VARCHAR(100) NOT NULL,    -- include baselines, e.g. 'bm25_baseline'
  dataset_version    VARCHAR(100) NOT NULL,
  started_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at       TIMESTAMPTZ,
  status             VARCHAR(20) NOT NULL CHECK (status IN ('running','success','failed'))
);

CREATE TABLE evaluation_metrics (
  metric_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluation_run_id  UUID NOT NULL REFERENCES evaluation_runs(evaluation_run_id) ON DELETE CASCADE,
  metric_name        VARCHAR(100) NOT NULL,    -- precision@10, recall@10, ndcg@10, dup_f1, ...
  metric_value       NUMERIC(14,6) NOT NULL,
  metric_details     JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_eval_metrics_run ON evaluation_metrics(evaluation_run_id);


