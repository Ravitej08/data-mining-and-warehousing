# Database Migrations

Apply numbered migrations in order to an existing database after taking a current backup. Each migration should be safe to run more than once.

- `002_post_links.sql` adds the link-attachment table required by community posts.

For the local Compose database, apply a migration with:

```powershell
Get-Content -Raw database/migrations/002_post_links.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

