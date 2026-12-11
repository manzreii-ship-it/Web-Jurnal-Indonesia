from modules.common import *
from modules.database import get_sync_state, set_sync_state, normalize_issn, format_crossref_issn
from scrapers.garuda import import_garuda_pages
from scrapers.openalex import import_openalex_journal_sources
from scrapers.crossref import crossref_records


def sync_catalog_batch(garuda_start=1, garuda_pages=25, openalex_pages=20, mailto=""):
    """Automatic multi-catalog sync; no per-journal manual entry is required."""
    current_page = int(get_sync_state("garuda_next_page", "1") or "1")
    g_added, g_updated, g_scanned = import_garuda_pages(current_page, garuda_pages)
    set_sync_state("garuda_next_page", current_page + int(garuda_pages))

    # Re-scan the OpenAlex source catalog after a completed pass so newly
    # indexed Indonesian journals can enter the local catalog. This is a
    # refresh cycle, not a fixed total-journal limit.
    if get_sync_state("openalex_sources_status", "") == "DONE":
        set_sync_state("openalex_sources_page", "1")
        set_sync_state("openalex_sources_status", "")
    o_added, o_updated, o_scanned, o_more = import_openalex_journal_sources(openalex_pages, mailto)
    return {
        "garuda": (g_added, g_updated, g_scanned),
        "openalex": (o_added, o_updated, o_scanned, o_more),
        "next_garuda_page": current_page + int(garuda_pages),
    }

def harvest_catalog_crossref_batch(journal_limit=3, records_per_journal=100, mailto=""):
    """Run a strictly bounded, resumable Crossref batch.

    Each Streamlit click processes a bounded number of journals and up to 1,000
    records per journal. The per-ISSN cursor and journal checkpoint are persisted only
    after a successful fetch, so refresh/retry never silently skips a journal.
    """
    import time
    if get_sync_state("crossref_auto_status", "") == "DONE":
        return {"journals": 0, "records": 0, "done": True, "errors": []}

    last_id = int(get_sync_state("crossref_auto_last_journal_id", "0") or "0")
    safe_limit = max(1, min(int(journal_limit), 25))
    safe_records = max(1, min(int(records_per_journal), 1000))
    started = time.monotonic()
    max_seconds = 50
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT id,journal_title,issn,eissn FROM journal_sources
            WHERE id>:last_id AND (COALESCE(issn,'')<>'' OR COALESCE(eissn,'')<>'')
            ORDER BY id LIMIT :lim"""), {"last_id": last_id, "lim": safe_limit}).fetchall()

    if not rows:
        set_sync_state("crossref_auto_status", "DONE")
        return {"journals": 0, "records": 0, "done": True, "errors": []}

    journal_count = record_count = 0
    errors = []
    for row in rows:
        if time.monotonic() - started >= max_seconds:
            break
        ids = []
        for candidate in (row.issn, row.eissn):
            normalized = normalize_issn(candidate or "")
            if len(normalized) == 8 and normalized not in ids:
                try:
                    format_crossref_issn(normalized)
                except ValueError:
                    continue
                ids.append(normalized)

        # Invalid/missing ISSNs cannot be harvested; safely mark this source
        # as inspected, while retaining it in the catalog.
        if not ids:
            set_sync_state("crossref_auto_last_journal_id", row.id)
            journal_count += 1
            continue

        per_issn = max(1, safe_records // len(ids))
        journal_ok = True
        for issn_value in ids:
            if time.monotonic() - started >= max_seconds:
                journal_ok = False
                break
            try:
                record_count += crossref_records(issn_value, per_issn, mailto)
                # A journal can require multiple clicks/pages. Keep its ID as
                # the checkpoint until Crossref explicitly reports DONE.
                if get_sync_state("crossref_v2_cursor_" + issn_value, "*") != "DONE":
                    journal_ok = False
                    break
            except Exception as exc:
                journal_ok = False
                errors.append(f"{row.journal_title} ({issn_value}): {str(exc)[:250]}")
                break
        if not journal_ok:
            # Do not move the journal checkpoint: next click retries this one.
            break
        set_sync_state("crossref_auto_last_journal_id", row.id)
        journal_count += 1

    return {
        "journals": journal_count,
        "records": record_count,
        "done": False,
        "errors": errors,
        "next_journal_id": int(get_sync_state("crossref_auto_last_journal_id", "0") or "0"),
        "time_limited": time.monotonic() - started >= max_seconds,
    }
