from modules.common import *
from modules.database import normalize_issn, get_sync_state, set_sync_state


def _clean_text(value):
    """Normalize optional text fields returned by OpenAlex."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def import_openalex_journal_sources(max_pages=20, mailto=""):
    """Import Indonesian journal sources using supported 100-row page pagination.

    OpenAlex cursor continuation can require an API key. Page pagination is
    intentionally used here because it works for the first 10,000 results
    without silently failing on the second cursor request.
    """
    headers = {"User-Agent": f"JurnalScope/4.3 (mailto:{mailto})"} if mailto else {"User-Agent": "JurnalScope/4.3"}
    page_no = int(get_sync_state("openalex_sources_page", "1") or "1")
    saved_status = get_sync_state("openalex_sources_status", "")
    if saved_status in ("DONE", "NEEDS_API_KEY_FOR_DEEP_PAGING"):
        return 0, 0, 0, False
    inserted = updated = scanned = 0
    total_count = None
    for _ in range(int(max_pages)):
        params = {
            "filter": "country_code:ID,type:journal",
            "per-page": 100,
            "page": page_no,
            "select": "id,display_name,issn_l,issn,host_organization_name,homepage_url,country_code,type",
        }
        response = get_with_retry(f"{OPENALEX_API}/sources", params=params, headers=headers, timeout=45)
        payload = response.json()
        results = payload.get("results", [])
        meta = payload.get("meta") or {}
        total_count = meta.get("count", total_count)
        if not results:
            set_sync_state("openalex_sources_status", "DONE")
            break
        with engine.begin() as conn:
            for item in results:
                oa_id = (item.get("id") or "").rsplit("/", 1)[-1]
                title = _clean_text(item.get("display_name"))
                if not title or not oa_id:
                    continue
                issns = item.get("issn") or []
                issn_l = normalize_issn(item.get("issn_l") or "")
                all_issn = [normalize_issn(x) for x in issns if normalize_issn(x)]
                primary = issn_l or (all_issn[0] if all_issn else None)
                eissn = next((x for x in all_issn if x != primary), None)
                values = {
                    "journal_title": title, "issn": primary, "eissn": eissn,
                    "publisher": _clean_text(item.get("host_organization_name")),
                    "subject": "", "journal_url": item.get("homepage_url") or "",
                    "openalex_id": oa_id, "source_country": item.get("country_code") or "ID",
                    "source_type": item.get("type") or "journal", "catalog_source": "OpenAlex",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                old = conn.execute(text("SELECT id FROM journal_sources WHERE openalex_id=:oa"), {"oa": oa_id}).first()
                if old:
                    conn.execute(text("""UPDATE journal_sources SET journal_title=:journal_title,
                        issn=COALESCE(:issn,issn), eissn=COALESCE(:eissn,eissn),
                        publisher=COALESCE(NULLIF(:publisher,''),publisher),
                        journal_url=COALESCE(NULLIF(:journal_url,''),journal_url),
                        source_country=:source_country, source_type=:source_type,
                        catalog_source=CASE WHEN catalog_source IS NULL OR catalog_source='' THEN 'OpenAlex' ELSE catalog_source || ', OpenAlex' END,
                        updated_at=:updated_at WHERE id=:id"""), {**values, "id": old[0]})
                    updated += 1
                else:
                    old = None
                    if primary:
                        old = conn.execute(text("SELECT id FROM journal_sources WHERE issn=:issn OR eissn=:issn LIMIT 1"), {"issn": primary}).first()
                    if old:
                        conn.execute(text("""UPDATE journal_sources SET openalex_id=:openalex_id,
                            eissn=COALESCE(eissn,:eissn), publisher=COALESCE(NULLIF(publisher,''),:publisher),
                            journal_url=COALESCE(NULLIF(journal_url,''),:journal_url),
                            source_country=:source_country, source_type=:source_type,
                            catalog_source=CASE WHEN catalog_source LIKE '%OpenAlex%' THEN catalog_source ELSE COALESCE(catalog_source,'') || ', OpenAlex' END,
                            updated_at=:updated_at WHERE id=:id"""), {**values, "id": old[0]})
                        updated += 1
                    else:
                        conn.execute(text("""INSERT INTO journal_sources
                            (journal_title,issn,eissn,publisher,subject,journal_url,catalog_source,
                             country_note,created_at,updated_at,openalex_id,source_country,source_type)
                            VALUES (:journal_title,:issn,:eissn,:publisher,:subject,:journal_url,:catalog_source,
                             'Indonesia',:updated_at,:updated_at,:openalex_id,:source_country,:source_type)"""), values)
                        inserted += 1
                scanned += 1
        page_no += 1
        set_sync_state("openalex_sources_page", page_no)
        if total_count is not None and (page_no - 1) * 100 >= int(total_count):
            set_sync_state("openalex_sources_status", "DONE")
            break
        if len(results) < 100:
            set_sync_state("openalex_sources_status", "DONE")
            break
        time.sleep(0.25)
    more = get_sync_state("openalex_sources_status", "") != "DONE"
    if page_no > 100 and more:
        # Basic paging is capped at 10,000 results by OpenAlex. Stop explicitly
        # rather than repeatedly retrying an unsupported page range.
        set_sync_state("openalex_sources_status", "NEEDS_API_KEY_FOR_DEEP_PAGING")
        more = False
    return inserted, updated, scanned, more
