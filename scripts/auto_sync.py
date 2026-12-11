"""Scheduled, bounded metadata synchronization for JurnalScope.

Requires DATABASE_URL in the environment. Each provider is isolated so a
failure at one provider does not prevent the remaining providers from running.
"""
import json
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

# GitHub Actions executes this file as `python scripts/auto_sync.py`, which
# puts scripts/ (not the repository root) at sys.path[0]. Add the project root
# so imports such as `config` and `modules.*` resolve consistently.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if not os.getenv("DATABASE_URL"):
    print("FATAL: DATABASE_URL environment variable is required; refusing to use a new SQLite database.")
    sys.exit(2)

from sqlalchemy import text
from config import engine
from modules.database import get_sync_state, set_sync_state, save_articles_batch
from modules.catalog import sync_catalog_batch, harvest_catalog_crossref_batch
from scrapers.openalex import harvest_openalex_source
from scrapers.oai_pmh import oai_records
from modules.common import get_with_retry
from datetime import timedelta
import re, time

LOCK_ID = 741920261211


def _provider_state_key(name):
    return {"crossref_harvest": "crossref", "openalex_harvest": "openalex"}.get(name)


def _has_nested_errors(value):
    if isinstance(value, dict):
        if value.get("errors"):
            return True
        if any(isinstance(v, dict) and v.get("error") for v in value.values()):
            return True
        if any(isinstance(v, list) and any(isinstance(x, dict) and x.get("error") for x in v) for v in value.values()):
            return True
        if isinstance(value.get("details"), list) and any(isinstance(x, dict) and x.get("error") for x in value["details"]):
            return True
    if isinstance(value, list):
        return any(isinstance(x, dict) and x.get("error") for x in value)
    return False


def run_step(name, fn, results):
    provider = _provider_state_key(name)
    started_at = datetime.now(timezone.utc).isoformat()
    if provider:
        set_sync_state(f"{provider}_auto_status", "RUNNING")
        set_sync_state(f"{provider}_auto_last_run", started_at)
    try:
        value = fn()
        partial = _has_nested_errors(value)
        step_status = "partial" if partial else "ok"
        results[name] = {"status": step_status, "result": value}
        if provider:
            set_sync_state(f"{provider}_auto_status", "PARTIAL" if partial else "OK")
            set_sync_state(f"{provider}_auto_last_result", json.dumps(value, ensure_ascii=False, default=str)[:8000])
            set_sync_state(f"{provider}_auto_last_finished", datetime.now(timezone.utc).isoformat())
        print(f"[{name}] {step_status.upper()}: {value}")
    except Exception as exc:
        results[name] = {"status": "error", "error": str(exc)[:1000]}
        if provider:
            set_sync_state(f"{provider}_auto_status", "ERROR")
            set_sync_state(f"{provider}_auto_last_error", str(exc)[:1000])
            set_sync_state(f"{provider}_auto_last_finished", datetime.now(timezone.utc).isoformat())
        print(f"[{name}] ERROR: {exc}")
        traceback.print_exc()


def harvest_catalog_openalex_batch(source_limit=10, pages_per_source=5, mailto=""):
    """Harvest article metadata only from OpenAlex sources catalogued as Indonesian."""
    last_id = int(get_sync_state("openalex_auto_last_journal_id", "0") or "0")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT id,journal_title,openalex_id
            FROM journal_sources
            WHERE id>:last_id AND COALESCE(openalex_id,'')<>''
              AND (source_country='ID' OR country_note='Indonesia')
            ORDER BY id LIMIT :lim"""),
            {"last_id": last_id, "lim": max(1, min(int(source_limit), 10))}).fetchall()
    if not rows:
        set_sync_state("openalex_auto_status", "DONE")
        return {"sources": 0, "fetched": 0, "saved_or_updated": 0, "done": True, "details": []}

    details = []
    fetched = saved = completed = 0
    for row in rows:
        try:
            result = harvest_openalex_source(row.openalex_id, max_pages=pages_per_source, mailto=mailto)
            details.append({"journal": row.journal_title, **result})
            fetched += int(result.get("fetched", 0))
            saved += int(result.get("saved_or_updated", 0))
            warning = result.get("warning", "")
            # Deep paging beyond the public 10,000-row limit is explicitly
            # recorded and skipped rather than looping on an unreachable page.
            if result.get("done") or warning:
                set_sync_state("openalex_auto_last_journal_id", row.id)
                completed += 1
            else:
                # Keep the same journal as the next checkpoint; its page state
                # has already been persisted by the scraper.
                break
        except Exception as exc:
            details.append({"journal": row.journal_title, "error": str(exc)[:500]})
            break

    next_id = int(get_sync_state("openalex_auto_last_journal_id", "0") or "0")
    return {"sources": completed, "fetched": fetched, "saved_or_updated": saved,
            "done": False, "next_journal_id": next_id, "details": details}


def main():
    if engine.dialect.name != "postgresql":
        print("FATAL: scheduled auto-sync requires PostgreSQL/Neon; SQLite is not supported here.")
        return 2

    # A PostgreSQL advisory lock is session-scoped. Keep this exact connection
    # checked out for the entire run and release the lock on the same session.
    lock_conn = engine.connect()
    locked = bool(lock_conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID}).scalar())
    lock_conn.commit()
    if not locked:
        lock_conn.close()
        print("Another JurnalScope sync is already running; this run exits safely.")
        return 0

    results = {}
    started = datetime.now(timezone.utc).isoformat()
    set_sync_state("auto_sync_last_started", started)
    try:
        # Catalog discovery is bounded; checkpoints advance only on successful pages.
        run_step("garuda_catalog", lambda: sync_catalog_batch(garuda_pages=3, openalex_pages=2), results)

        # Crossref harvesting is restricted to ISSNs in the verified Indonesian catalog.
        run_step("crossref_harvest", lambda: harvest_catalog_crossref_batch(
            journal_limit=10, records_per_journal=1000,
            mailto=os.getenv("CROSSREF_MAILTO", "")), results)

        # OpenAlex article ingestion uses the same verified Indonesian source catalog.
        run_step("openalex_harvest", lambda: harvest_catalog_openalex_batch(
            source_limit=10, pages_per_source=5,
            mailto=os.getenv("OPENALEX_MAILTO", "")), results)

        # Process a larger rotating repository set. Each OAI endpoint keeps its
        # own resumption token, so later hourly runs continue where possible.
        def oai_step():
            with engine.connect() as conn:
                rows = conn.execute(text("""SELECT id, journal_title, oai_endpoint
                    FROM journal_sources WHERE COALESCE(oai_endpoint,'') <> ''
                    ORDER BY id LIMIT 10""")).fetchall()
            out = []
            for row in rows:
                try:
                    count = oai_records(row.oai_endpoint, 100)
                    out.append({"journal_id": row.id, "journal": row.journal_title, "saved_or_updated": count})
                except Exception as exc:
                    out.append({"journal_id": row.id, "journal": row.journal_title, "error": str(exc)[:500]})
            return out
        run_step("oai_pmh", oai_step, results)

        with engine.connect() as conn:
            article_total = int(conn.execute(text("SELECT COUNT(*) FROM articles")).scalar() or 0)
            journal_total = int(conn.execute(text("SELECT COUNT(*) FROM journal_sources")).scalar() or 0)
        finished = datetime.now(timezone.utc).isoformat()
        summary = {"started_at": started, "finished_at": finished,
                   "database_totals": {"articles": article_total, "journal_sources": journal_total},
                   "daily_target_articles": 5000, "results": results}
        set_sync_state("auto_sync_last_run", json.dumps(summary, ensure_ascii=False))
        overall = "ERROR" if all(x["status"] == "error" for x in results.values()) else ("PARTIAL" if any(x["status"] != "ok" for x in results.values()) else "OK")
        set_sync_state("auto_sync_last_status", overall)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        # Non-zero marks provider failures in GitHub Actions without losing successful sources.
        return 1 if any(x["status"] == "error" for x in results.values()) else 0
    finally:
        try:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            lock_conn.commit()
        finally:
            lock_conn.close()


if __name__ == "__main__":
    sys.exit(main())
