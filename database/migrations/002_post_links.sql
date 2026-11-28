CREATE TABLE IF NOT EXISTS post_links (
  post_link_id  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  post_id       UUID NOT NULL REFERENCES posts(post_id) ON DELETE CASCADE,
  url           TEXT NOT NULL CHECK (url ~* '^https?://'),
  label         VARCHAR(200),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (post_id, url)
);

CREATE INDEX IF NOT EXISTS idx_post_links_post ON post_links(post_id);
