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


def harvest_openalex_source(source_id, max_pages=2, mailto=""):
    """Harvest works for one verified Indonesian OpenAlex journal source.

    Each source has an independent page checkpoint. A checkpoint advances only
    after the returned page has been committed to PostgreSQL, so retries do
    not skip data. OpenAlex's public page pagination is bounded to 10,000 rows.
    """
    from modules.database import save_articles_batch
    from modules.deduplication import reconstruct_abstract

    source_id = _clean_text(source_id).rsplit("/", 1)[-1]
    if not source_id.startswith("S"):
        raise ValueError(f"OpenAlex source ID tidak valid: {source_id!r}")
    state_prefix = f"openalex_works_{source_id}"
    status = get_sync_state(state_prefix + "_status", "")
    if status == "DONE":
        return {"source_id": source_id, "fetched": 0, "saved_or_updated": 0, "done": True}
    page_no = int(get_sync_state(state_prefix + "_page", "1") or "1")
    if page_no > 100:
        set_sync_state(state_prefix + "_status", "NEEDS_API_KEY_FOR_DEEP_PAGING")
        return {"source_id": source_id, "fetched": 0, "saved_or_updated": 0, "done": False,
                "warning": "Batas 10.000 hasil pagination publik tercapai."}

    headers = {"User-Agent": f"JurnalScope/6.0 (mailto:{mailto})"} if mailto else {"User-Agent": "JurnalScope/6.0"}
    fetched = saved = pages = 0
    for _ in range(max(1, min(int(max_pages), 5))):
        params = {
            "filter": f"primary_location.source.id:{source_id},type:article",
            "per-page": 100,
            "page": page_no,
            "sort": "publication_date:desc",
            "select": "id,doi,title,publication_year,authorships,primary_location,best_oa_location,abstract_inverted_index",
        }
        if mailto:
            params["mailto"] = mailto
        response = get_with_retry(f"{OPENALEX_API}/works", params=params,
                                  headers=headers, timeout=45, attempts=3)
        payload = response.json()
        items = payload.get("results") or []
        total_count = (payload.get("meta") or {}).get("count")
        if not items:
            set_sync_state(state_prefix + "_status", "DONE")
            break

        records = []
        for item in items:
            location = item.get("primary_location") or {}
            source = location.get("source") or {}
            authors = [
                (entry.get("author") or {}).get("display_name")
                for entry in (item.get("authorships") or [])
                if (entry.get("author") or {}).get("display_name")
            ]
            best = item.get("best_oa_location") or {}
            records.append({
                "doi": item.get("doi") or "",
                "title": item.get("title") or "",
                "authors": "; ".join(authors),
                "publication_year": item.get("publication_year"),
                "journal": source.get("display_name") or "",
                "issn": "; ".join(source.get("issn") or []),
                "publisher": source.get("host_organization_name") or "",
                "abstract": reconstruct_abstract(item.get("abstract_inverted_index")),
                "article_url": best.get("landing_page_url") or item.get("doi") or item.get("id") or "",
                "source": "OpenAlex — jurnal Indonesia",
            })
        saved += save_articles_batch(records)
        fetched += len(items)
        pages += 1

        # Commit first, then advance the checkpoint. A failed DB write leaves
        # the same page eligible for retry.
        page_no += 1
        set_sync_state(state_prefix + "_page", page_no)
        if len(items) < 100 or (total_count is not None and (page_no - 1) * 100 >= int(total_count)):
            set_sync_state(state_prefix + "_status", "DONE")
            break
        time.sleep(0.15)

    done = get_sync_state(state_prefix + "_status", "") == "DONE"
    if page_no > 100 and not done:
        set_sync_state(state_prefix + "_status", "NEEDS_API_KEY_FOR_DEEP_PAGING")
    return {"source_id": source_id, "pages": pages, "fetched": fetched,
            "saved_or_updated": saved, "done": done,
            "next_page": page_no}
