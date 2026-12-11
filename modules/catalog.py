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
    o_added, o_updated, o_scanned, o_more = import_openalex_journal_sources(openalex_pages, mailto)
    return {
        "garuda": (g_added, g_updated, g_scanned),
        "openalex": (o_added, o_updated, o_scanned, o_more),
        "next_garuda_page": current_page + int(garuda_pages),
    }

def harvest_catalog_crossref_batch(journal_limit=3, records_per_journal=100, mailto=""):
    """Harvest Crossref metadata from catalog journals in resumable small batches."""
    if get_sync_state("crossref_auto_status", "") == "DONE":
        return {"journals": 0, "records": 0, "done": True}
    last_id = int(get_sync_state("crossref_auto_last_journal_id", "0") or "0")
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT id,journal_title,issn,eissn FROM journal_sources
            WHERE id>:last_id AND (COALESCE(issn,'')<>'' OR COALESCE(eissn,'')<>'')
            ORDER BY id LIMIT :lim"""), {"last_id": last_id, "lim": int(journal_limit)}).fetchall()
    if not rows:
        set_sync_state("crossref_auto_status", "DONE")
        return {"journals": 0, "records": 0, "done": True}
    journal_count = record_count = 0
    for row in rows:
        ids = []
        for candidate in (row.issn, row.eissn):
            normalized = normalize_issn(candidate or "")
            if len(normalized) == 8 and normalized not in ids:
                try:
                    format_crossref_issn(normalized)
                except ValueError:
                    continue
                ids.append(normalized)
        per_issn = max(1, int(records_per_journal) // max(1, len(ids)))
        for issn_value in ids:
            try:
                record_count += crossref_records(issn_value, per_issn, mailto)
            except Exception as exc:
                # Keep the batch moving; preserve a concise per-journal diagnostic.
                set_sync_state(f"crossref_auto_error_{row.id}_{issn_value}", str(exc)[:500])
        set_sync_state("crossref_auto_last_journal_id", row.id)
        journal_count += 1
    return {"journals": journal_count, "records": record_count, "done": False}
