# JurnalScope V9 — Continuous Harvesting

V9 removes **project-imposed lifetime totals** for journals and articles. The system works in bounded, resumable batches and continues from stored checkpoints on later GitHub Actions runs.

## What changed

- Crossref: ISSN-level cursor checkpoints; a completed catalog pass resets cursors for a later refresh sweep.
- OpenAlex: per-source page checkpoints; the source catalog is re-scanned after a completed pass; completed source sweeps rotate back to the start.
- OAI-PMH: per-endpoint resumption tokens are preserved when a run reaches its local batch budget, preventing a restart from page one.
- OAI-PMH: endpoint processing rotates by local journal ID instead of always selecting the first repositories.
- Catalog discovery: GARUDA page position and OpenAlex source page position are persisted.
- PostgreSQL advisory lock prevents overlapping scheduled sync jobs.
- Provider failures are recorded separately; successful providers can still complete.
- No database tables or article records are deleted by this upgrade.

## Important: “unlimited” means no fixed project collection ceiling

The project does not set a maximum total number of journals or articles. It cannot bypass upstream provider restrictions, unavailable metadata, API quotas, rate limits, or pagination limits. In particular, this version uses OpenAlex public page pagination; OpenAlex may limit deep page access (commonly after 10,000 results for a query). A provider API key/cursor-based integration may be needed to go deeper. GARUDA and OAI-PMH availability depends on their current public endpoints and repository policies.

GitHub Actions also runs each job for a finite time. V9 therefore continues across scheduled/manual runs rather than running one process forever. The workflow is scheduled hourly and can also be started manually.

## Required GitHub Secrets

- `DATABASE_URL` — PostgreSQL/Neon connection string (required).
- `CROSSREF_MAILTO` — optional contact email for polite API usage.
- `OPENALEX_MAILTO` — optional contact email.

Do not commit credentials or `.env` files.

## Deploy

1. Replace the repository files with the contents of this ZIP.
2. Keep the existing GitHub repository Secrets, especially `DATABASE_URL`.
3. Commit and push.
4. Run **JurnalScope Auto Sync** from GitHub Actions once.
5. Check the run summary and dashboard source statuses. A successful workflow run means the steps completed; it does not guarantee that a provider returned new records.

## Data semantics

Article rows are upserted by normalized DOI. Repeated records may update metadata without increasing the row count. OAI-PMH records without DOI use a deterministic fallback key based on title, year, and journal; verify these matches during quality review because non-DOI matching can occasionally merge similar records.


## V11 — harvesting berkala tanpa Render Worker

Workflow `.github/workflows/journalscope-auto-sync.yml` dijadwalkan setiap 15 menit. Lihat `GITHUB_ACTIONS_24_7_ALTERNATIVE.md` untuk setup secret DATABASE_URL, batas kuota, dan cara verifikasi. Ini bukan worker nonstop; jadwal dan durasi tetap tunduk pada batas GitHub Actions.


## V12 — Live Database Statistics

- Dashboard counters query PostgreSQL directly every 5 seconds in a Streamlit fragment.
- Article and journal totals are independent of manual search actions.
- The dashboard shows the latest stored article/catalog timestamps and sync/worker state.
- GitHub Actions scheduled harvesting is configured every 5 minutes, with manual dispatch retained.
- A dashboard refresh updates displayed counts; it does not itself trigger harvesting.
- Collection has no application-defined total target/cap, but availability, pagination, rate limits,
  API policies, and GitHub Actions scheduling/usage limits still apply. Scheduled jobs are not a
  guaranteed 24/7 process; inspect Actions logs and the dashboard status when counts stop changing.
