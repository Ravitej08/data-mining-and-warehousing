# Chanakya Research Commons — Project Completion Progress Report

Started: 2026-11-27
Baseline verified DB counts (preserved):
- Users: 53 (50 synthetic, 3 real)
- Research items: 1,110 (610 real: 354 arXiv + 256 OpenAlex; 500 synthetic fixtures)
- Embeddings: 1,110 / 1,110 populated (`all-MiniLM-L6-v2`, 384-d)
- Posts: 600 | Comments: 1,500 | Saved items: 1,500 | Activity events: 12,002 (2026-05-07 to 2026-11-26)
- Backup created: `database/backups/pre-completion-20261127.dump`

## Phase Checklist
- [x] PHASE 1: Read entire official question paper (`DMW-CourseProject (1).pdf`) and audit repository
- [x] PHASE 2: Inspect live Docker services, PostgreSQL schema/counts, create verified backup (`pre-completion-20261127.dump`)
- [x] PHASE 3: Data pipeline export‑only workflow completed (Parquet files generated and DuckDB validation passed). Remaining: mount `./data/parquet:/app/data/parquet` in Docker, curated RSS ingestion, full warehouse ETL.
- [ ] PHASE 4: Verify & complete F1–F4 (fix `GET /people` `programme_id`/`programme_name`, registration programme picker, user embeddings, F2 post/comment delete & feed recommendations, F3 viewer `is_saved`/`also-saved`/`view` tracking/collection edit, F4 RSS + export-only + scheduled batch refresh + admin RBAC)
- [ ] PHASE 5: Complete & evaluate F5–F8 (F5 4-panel unified search + topbar global search + dup merge workflow + click tracking; F6 NetworkX graph + Louvain communities + PageRank + personalized/cold-start recs + evaluation; F7 spam/spike eval + admin flag/alert review + snapshot persistence; F8 persist/show passages & inspectable sources + direct summarize/compare)
- [ ] PHASE 6: Complete F9 Institutional Analytics Dashboard (DuckDB over star-schema Parquet, overview/department/research KPIs, charts, collaboration network, University -> School -> Topic -> Member drill-down, 5 filters)
- [ ] PHASE 7: Ensure synthetic activity spans all 6 active schools (`LAW` & `MANAGEMENT` participation) while preserving all 53 existing users & 610 real papers
- [ ] PHASE 8: Run full static, unit, integration, ML evaluation, DuckDB reconciliation, and live browser UI verification
- [ ] PHASE 9: Update `README.md`, technical report, evaluation report, and viva preparation guide
