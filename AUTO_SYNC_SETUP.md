# JurnalScope V6 — Auto Sync

## What this adds
- GitHub Actions scheduled run every 6 hours, plus manual `workflow_dispatch`.
- Bounded catalog discovery: up to 3 GARUDA pages and 2 OpenAlex pages per run.
- Bounded Crossref continuation: up to 3 journal sources / 100 records per source per run.
- OAI-PMH continuation: up to 2 configured repositories / 100 records per repository per run.
- Provider isolation, stored run summary, and a PostgreSQL advisory lock to avoid overlapping workers.
- Existing Neon tables and records are retained; no database reset or delete is performed.

## Required GitHub secret
Repository → Settings → Secrets and variables → Actions → New repository secret:

- `DATABASE_URL`: the same Neon PostgreSQL connection string used by Streamlit. Prefer Neon pooled connection string for serverless clients if required by your setup.
- `CROSSREF_MAILTO` (optional): a contact email for polite Crossref API identification.

Never commit `.streamlit/secrets.toml`, `.env`, passwords, or API keys.

## Enable it
Push the complete repository including `.github/workflows/journalscope-auto-sync.yml` and `scripts/auto_sync.py`. In GitHub Actions, run **JurnalScope Auto Sync** manually once using **Run workflow** to verify the secret and database connection. Scheduled workflows may take time to start after enabling or pushing the workflow.

## Important behavior / limits
- This job only harvests sources already implemented and repositories whose `oai_endpoint` is present in `journal_sources`.
- OpenAlex journal-source discovery is capped by the current scraper's supported page-based pagination; it explicitly stops when its existing limit is reached.
- GARUDA and Crossref availability, rate limits, source coverage, and metadata quality depend on the upstream providers.
- This is periodic polling, not an instant push notification from providers. New records appear after a successful scheduled run.
- A failed provider is recorded and does not block other providers. Failed provider runs are visible in GitHub Actions logs; retry state remains in the database where the scraper supports checkpoints.
- The job does not create fabricated metadata, delete existing articles, or reset checkpoints.
- Verify `auto_sync_last_status` and `auto_sync_last_run` in `sync_state` after the first run. Check the GitHub Actions log for provider-specific counts/errors.
