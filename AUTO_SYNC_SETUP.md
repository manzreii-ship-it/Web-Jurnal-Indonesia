# Auto Sync — V9 Continuous Harvesting

The GitHub Actions workflow runs hourly and supports manual dispatch. Each run uses PostgreSQL checkpoints and processes bounded batches. Later runs continue where previous runs stopped.

Required secret: `DATABASE_URL`.
Optional secrets: `CROSSREF_MAILTO`, `OPENALEX_MAILTO`.

Do not delete `sync_state`, `articles`, or `journal_sources`. These contain harvested data and continuation checkpoints. The workflow uses a PostgreSQL advisory lock to avoid overlapping workers.

A run may report zero newly inserted rows when the provider returns only metadata already present in PostgreSQL. Review fetched counts, saved/upserted counts, provider errors, and the database totals together.

No fixed total article/journal ceiling is configured. Provider API quotas, endpoint availability, pagination restrictions, and GitHub Actions job duration still apply.
