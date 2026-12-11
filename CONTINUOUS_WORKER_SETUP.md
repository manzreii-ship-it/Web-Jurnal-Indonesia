# JurnalScope V10 — 24/7 Continuous Worker

## What this adds

- A persistent background process repeatedly runs the existing checkpointed `scripts/auto_sync.py` job.
- Default pause between successful cycles: 300 seconds (5 minutes).
- Default retry pause after a failed cycle: 90 seconds.
- The existing PostgreSQL advisory lock prevents two harvest cycles from writing concurrently.
- PostgreSQL `sync_state` records worker status, heartbeat, cycle number, and last exit code.
- The Streamlit dashboard remains a separate web service. The worker does not depend on a browser being open.

## Important hosting requirement

A 24/7 process requires an **always-on background worker or VPS**. Streamlit Community Cloud is for the dashboard, and GitHub Actions is finite-duration automation; neither should be treated as a permanent process. The included `render.yaml` defines a paid Render background worker. Select an always-on worker instance; do not use a sleeping/free web-service plan for the harvester. Pricing and plan availability are controlled by the host and can change.

## Deploy using Render Blueprint

1. Push the complete repository, including `Dockerfile.worker`, `render.yaml`, and `scripts/continuous_worker.py`, to GitHub.
2. In Render, create a new Blueprint and select this repository.
3. Review the `jurnalscope-continuous-harvester` background worker.
4. Add `DATABASE_URL` using the same PostgreSQL/Neon connection string used by the dashboard. Add `CROSSREF_MAILTO` and `OPENALEX_MAILTO` if configured.
5. Deploy and wait for the worker logs to show `JurnalScope always-on worker started`.
6. Keep the Streamlit dashboard deployed separately as before.

## Tuning

- `HARVEST_INTERVAL_SECONDS`: pause after a successful cycle; default 300, minimum 60, maximum 3600.
- `WORKER_RETRY_SECONDS`: pause after a failed cycle; default 90, minimum 30, maximum 900.

Do not set these extremely low. Respect provider rate limits and `Retry-After` responses.

## GitHub Actions

The GitHub Actions workflow is now manual-only, for emergency/manual one-off runs. The always-on background worker is the regular harvester. Both use the same PostgreSQL advisory lock, so a manual run exits safely if the background worker currently holds the lock.

## Safety and verification

- Keep all credentials in host environment variables/secrets; never commit `.env` or Streamlit secrets.
- Do not delete `articles`, `journal_sources`, or `sync_state`.
- A continuously running process does not guarantee new rows every minute: if upstream sources have no new records, all returned records are already known, or an API is rate-limited/unavailable, the database count may remain unchanged.
- Verify worker logs, `continuous_worker_status`, `continuous_worker_heartbeat`, `auto_sync_last_status`, and provider-specific result counts.
- The worker can restart after a deploy or host restart; harvesting resumes from existing database checkpoints.
