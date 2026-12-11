"""Continuous, checkpointed JurnalScope harvesting.

A run is deliberately bounded by provider batches and the GitHub Actions job
limit. Collection size is not capped: later scheduled/manual runs resume each
provider checkpoint. Upstream API quotas and pagination limits still apply.
"""
import json
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if not os.getenv("DATABASE_URL"):
    print("FATAL: DATABASE_URL environment variable is required; refusing to use a new SQLite database.")
    sys.exit(2)

from sqlalchemy import text
from config import engine
from modules.database import get_sync_state, set_sync_state
from modules.catalog import sync_catalog_batch, harvest_catalog_crossref_batch
from scrapers.openalex import harvest_openalex_source
from scrapers.oai_pmh import oai_records
import time

LOCK_ID = 741920261211


def _provider_state_key(name):
    return {
        "catalog_discovery": "catalog",
        "crossref_harvest": "crossref",
        "openalex_harvest": "openalex",
    }.get(name)


def _has_nested_errors(value):
    if isinstance(value, dict):
        if value.get("errors"):
            return True
        if any(isinstance(v, dict) and v.get("error") for v in value.values()):
            return True
        if any(isinstance(v, list) and any(isinstance(x, dict) and x.get("error") for x in v) for v in value.values()):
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
        status = "PARTIAL" if partial else "OK"
        results[name] = {"status": status.lower(), "result": value}
        if provider:
            set_sync_state(f"{provider}_auto_status", status)
            set_sync_state(f"{provider}_auto_last_result", json.dumps(value, ensure_ascii=False, default=str)[:8000])
            set_sync_state(f"{provider}_auto_last_finished", datetime.now(timezone.utc).isoformat())
        print(f"[{name}] {status}: {value}")
    except Exception as exc:
        results[name] = {"status": "error", "error": str(exc)[:1000]}
        if provider:
            set_sync_state(f"{provider}_auto_status", "ERROR")
            set_sync_state(f"{provider}_auto_last_error", str(exc)[:1000])
            set_sync_state(f"{provider}_auto_last_finished", datetime.now(timezone.utc).isoformat())
        print(f"[{name}] ERROR: {exc}")
        traceback.print_exc()


def _reset_crossref_cycle():
    """Start a fresh metadata sweep after every catalog ISSN was visited."""
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT issn,eissn FROM journal_sources WHERE COALESCE(issn,'')<>'' OR COALESCE(eissn,'')<>''")).fetchall()
    from modules.database import normalize_issn
    for row in rows:
        for raw in (row.issn, row.eissn):
            issn = normalize_issn(raw or "")
            if len(issn) == 8:
                set_sync_state("crossref_v2_cursor_" + issn, "*")
                set_sync_state("crossref_v2_mode_" + issn, "journal")
    set_sync_state("crossref_auto_last_journal_id", "0")
    set_sync_state("crossref_auto_status", "READY")


def _reset_openalex_cycle():
    """Reset per-source pagination only after the full source catalog is swept."""
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT openalex_id FROM journal_sources WHERE COALESCE(openalex_id,'')<>'' AND (source_country='ID' OR country_note='Indonesia')")).fetchall()
    for row in rows:
        source_id = str(row.openalex_id).rsplit("/", 1)[-1]
        if source_id.startswith("S"):
            prefix = f"openalex_works_{source_id}"
            # Do not repeatedly re-fetch the same public 10k window when the
            # provider has explicitly indicated that an API key is needed.
            if get_sync_state(prefix + "_status", "") == "NEEDS_API_KEY_FOR_DEEP_PAGING":
                continue
            set_sync_state(prefix + "_page", "1")
            set_sync_state(prefix + "_status", "")
    set_sync_state("openalex_auto_last_journal_id", "0")
    set_sync_state("openalex_auto_status", "READY")


def harvest_catalog_openalex_batch(source_limit=5, pages_per_source=2, mailto=""):
    last_id = int(get_sync_state("openalex_auto_last_journal_id", "0") or "0")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT id,journal_title,openalex_id
            FROM journal_sources
            WHERE id>:last_id AND COALESCE(openalex_id,'')<>''
              AND (source_country='ID' OR country_note='Indonesia')
            ORDER BY id LIMIT :lim"""),
            {"last_id": last_id, "lim": max(1, min(int(source_limit), 25))}).fetchall()

    if not rows:
        _reset_openalex_cycle()
        with engine.connect() as conn:
            rows = conn.execute(text("""SELECT id,journal_title,openalex_id FROM journal_sources
                WHERE COALESCE(openalex_id,'')<>'' AND (source_country='ID' OR country_note='Indonesia')
                ORDER BY id LIMIT :lim"""), {"lim": max(1, min(int(source_limit), 25))}).fetchall()
        if not rows:
            set_sync_state("openalex_auto_status", "NO_SOURCES")
            return {"sources": 0, "fetched": 0, "saved_or_updated": 0, "done": True, "details": []}

    details, fetched, saved, completed = [], 0, 0, 0
    for row in rows:
        try:
            result = harvest_openalex_source(row.openalex_id, max_pages=pages_per_source, mailto=mailto)
            details.append({"journal": row.journal_title, **result})
            fetched += int(result.get("fetched", 0))
            saved += int(result.get("saved_or_updated", 0))
            # A public-page ceiling is a provider limitation, not end-of-catalog.
            if result.get("done") or result.get("warning"):
                set_sync_state("openalex_auto_last_journal_id", row.id)
                completed += 1
            else:
                break
        except Exception as exc:
            details.append({"journal": row.journal_title, "error": str(exc)[:500]})
            break
    return {"sources": completed, "fetched": fetched, "saved_or_updated": saved,
            "done": False, "next_journal_id": int(get_sync_state("openalex_auto_last_journal_id", "0") or "0"),
            "details": details}


def harvest_oai_batch(source_limit=5, records_per_source=100):
    last_id = int(get_sync_state("oai_auto_last_journal_id", "0") or "0")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT id,journal_title,oai_endpoint FROM journal_sources
            WHERE id>:last_id AND COALESCE(oai_endpoint,'')<>'' ORDER BY id LIMIT :lim"""),
            {"last_id": last_id, "lim": max(1, min(int(source_limit), 50))}).fetchall()
    if not rows:
        set_sync_state("oai_auto_last_journal_id", "0")
        with engine.connect() as conn:
            rows = conn.execute(text("""SELECT id,journal_title,oai_endpoint FROM journal_sources
                WHERE COALESCE(oai_endpoint,'')<>'' ORDER BY id LIMIT :lim"""),
                {"lim": max(1, min(int(source_limit), 50))}).fetchall()
    details = []
    for row in rows:
        try:
            count = oai_records(row.oai_endpoint, records_per_source)
            details.append({"journal_id": row.id, "journal": row.journal_title, "saved_or_updated": count})
            set_sync_state("oai_auto_last_journal_id", row.id)
        except Exception as exc:
            details.append({"journal_id": row.id, "journal": row.journal_title, "error": str(exc)[:500]})
            # Keep this source as the next checkpoint for retry.
            break
    return {"repositories_processed": len([x for x in details if "error" not in x]), "details": details,
            "next_journal_id": int(get_sync_state("oai_auto_last_journal_id", "0") or "0")}


def main():
    if engine.dialect.name != "postgresql":
        print("FATAL: scheduled auto-sync requires PostgreSQL/Neon; SQLite is not supported here.")
        return 2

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
        # Discovery advances only when the entire discovery step succeeds.
        run_step("catalog_discovery", lambda: sync_catalog_batch(garuda_pages=2, openalex_pages=2), results)
        def crossref_step():
            result = harvest_catalog_crossref_batch(
                journal_limit=10, records_per_journal=500,
                mailto=os.getenv("CROSSREF_MAILTO", ""))
            # A completed pass is not a permanent stop: reset cursors so the next
            # scheduled run can refresh metadata and discover newly deposited works.
            if result.get("done"):
                _reset_crossref_cycle()
                result["cycle_reset_for_next_run"] = True
            return result
        run_step("crossref_harvest", crossref_step, results)
        run_step("openalex_harvest", lambda: harvest_catalog_openalex_batch(
            source_limit=5, pages_per_source=2, mailto=os.getenv("OPENALEX_MAILTO", "")), results)
        run_step("oai_pmh", lambda: harvest_oai_batch(source_limit=5, records_per_source=100), results)

        with engine.connect() as conn:
            article_total = int(conn.execute(text("SELECT COUNT(*) FROM articles")).scalar() or 0)
            journal_total = int(conn.execute(text("SELECT COUNT(*) FROM journal_sources")).scalar() or 0)
        finished = datetime.now(timezone.utc).isoformat()
        summary = {"started_at": started, "finished_at": finished,
                   "database_totals": {"articles": article_total, "journal_sources": journal_total},
                   "collection_policy": "no_fixed_total_cap; resumable_batches; provider_limits_apply",
                   "results": results}
        set_sync_state("auto_sync_last_run", json.dumps(summary, ensure_ascii=False))
        statuses = [x["status"] for x in results.values()]
        overall = "ERROR" if statuses and all(x == "error" for x in statuses) else ("PARTIAL" if any(x != "ok" for x in statuses) else "OK")
        set_sync_state("auto_sync_last_status", overall)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1 if any(x == "error" for x in statuses) else 0
    finally:
        try:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            lock_conn.commit()
        finally:
            lock_conn.close()


if __name__ == "__main__":
    sys.exit(main())
