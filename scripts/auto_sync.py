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
from scrapers.oai_pmh import oai_records
from modules.common import get_with_retry
from datetime import timedelta
import re, time

LOCK_ID = 741920261211


def run_step(name, fn, results):
    try:
        value = fn()
        results[name] = {"status": "ok", "result": value}
        print(f"[{name}] OK: {value}")
    except Exception as exc:
        results[name] = {"status": "error", "error": str(exc)[:1000]}
        print(f"[{name}] ERROR: {exc}")
        traceback.print_exc()


def crossref_recent_updates():
    """Poll recently created Crossref records with a bounded, resumable cursor."""
    today = datetime.now(timezone.utc).date().isoformat()
    state_date = get_sync_state("crossref_recent_date", "")
    cursor = get_sync_state("crossref_recent_cursor", "*") if state_date == today else "*"
    mailto = os.getenv("CROSSREF_MAILTO", "").strip()
    params = {
        "filter": f"from-created-date:{(datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()},type:journal-article",
        "rows": 1000, "cursor": cursor,
        "sort": "created", "order": "desc",
        "select": "DOI,title,author,published,created,container-title,ISSN,publisher,abstract,URL",
    }
    if mailto:
        params["mailto"] = mailto
    response = get_with_retry("https://api.crossref.org/works", params=params, timeout=25, attempts=2)
    payload = response.json().get("message", {})
    items = payload.get("items", []) or []
    records = []
    for item in items:
        def first(v):
            return str(v[0]).strip() if isinstance(v, list) and v and v[0] is not None else (str(v).strip() if v is not None and not isinstance(v, list) else "")
        date_parts = ((item.get("published") or {}).get("date-parts") or (item.get("created") or {}).get("date-parts") or [[]])[0]
        try: year = int(date_parts[0]) if date_parts else None
        except (TypeError, ValueError): year = None
        authors = "; ".join(" ".join(x for x in [a.get("given"), a.get("family")] if x) for a in (item.get("author") or []))
        records.append({
            "doi": item.get("DOI"), "title": first(item.get("title")), "authors": authors,
            "publication_year": year, "journal": first(item.get("container-title")),
            "issn": first(item.get("ISSN")), "publisher": item.get("publisher") or "",
            "abstract": re.sub(r"<[^>]+>", " ", item.get("abstract") or ""),
            "article_url": item.get("URL") or "", "source": "Crossref",
        })
    saved = save_articles_batch(records)
    next_cursor = payload.get("next-cursor")
    if next_cursor and len(items) >= 1000:
        set_sync_state("crossref_recent_date", today)
        set_sync_state("crossref_recent_cursor", next_cursor)
    else:
        set_sync_state("crossref_recent_date", today)
        set_sync_state("crossref_recent_cursor", "*")
    return {"fetched": len(items), "saved_or_updated": saved, "has_more": bool(next_cursor and len(items) >= 1000)}


def main():
    if engine.dialect.name != "postgresql":
        print("FATAL: scheduled auto-sync requires PostgreSQL/Neon; SQLite is not supported here.")
        return 2

    with engine.connect() as conn:
        locked = bool(conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID}).scalar())
        conn.commit()
    if not locked:
        print("Another JurnalScope sync is already running; this run exits safely.")
        return 0

    results = {}
    started = datetime.now(timezone.utc).isoformat()
    try:
        # Catalog discovery is bounded; checkpoints advance only on successful pages.
        run_step("garuda_catalog", lambda: sync_catalog_batch(garuda_pages=3, openalex_pages=2), results)

        # Continue the bounded Crossref ISSN harvest. Each run is limited to
        # three journal sources and at most 100 records per source.
        run_step("crossref_recent_updates", crossref_recent_updates, results)
        run_step("crossref_harvest", lambda: harvest_catalog_crossref_batch(
            journal_limit=3, records_per_journal=100,
            mailto=os.getenv("CROSSREF_MAILTO", "")), results)

        # Process up to two registered OAI-PMH repositories per scheduled run.
        def oai_step():
            with engine.connect() as conn:
                rows = conn.execute(text("""SELECT id, journal_title, oai_endpoint
                    FROM journal_sources WHERE COALESCE(oai_endpoint,'') <> ''
                    ORDER BY id LIMIT 2""")).fetchall()
            out = []
            for row in rows:
                try:
                    count = oai_records(row.oai_endpoint, 100)
                    out.append({"journal_id": row.id, "journal": row.journal_title, "saved_or_updated": count})
                except Exception as exc:
                    out.append({"journal_id": row.id, "journal": row.journal_title, "error": str(exc)[:500]})
            return out
        run_step("oai_pmh", oai_step, results)

        finished = datetime.now(timezone.utc).isoformat()
        summary = {"started_at": started, "finished_at": finished, "results": results}
        set_sync_state("auto_sync_last_run", json.dumps(summary, ensure_ascii=False))
        set_sync_state("auto_sync_last_status", "ERROR" if any(x["status"] == "error" for x in results.values()) else "OK")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        # Non-zero marks provider failures in GitHub Actions without losing successful sources.
        return 1 if any(x["status"] == "error" for x in results.values()) else 0
    finally:
        with engine.connect() as conn:
            conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
            conn.commit()


if __name__ == "__main__":
    sys.exit(main())
