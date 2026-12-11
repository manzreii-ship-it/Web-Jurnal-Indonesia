from modules.common import *
from modules.deduplication import article_dedupe_key, article_already_indexed, reconstruct_abstract
from modules.database import save_search_history, get_existing_dois, normalize_doi, save_articles_batch


def search_indonesian_articles(keyword, year_min, year_max, limit, api_page_start=1, exclude_keys=None):
    """Search OpenAlex with batched database checks and writes for faster results."""
    collected = []
    seen_keys = set(exclude_keys or [])
    limit = int(limit)
    api_page = max(1, int(api_page_start))
    has_more = False
    raw_pages_scanned = 0
    while len(collected) < limit and raw_pages_scanned < 30:
        filters = [
            "primary_location.source.country_code:ID", "type:article",
            f"from_publication_date:{int(year_min)}-01-01",
            f"to_publication_date:{int(year_max)}-12-31",
        ]
        params = {
            "filter": ",".join(filters), "per-page": 100, "page": api_page,
            "sort": "publication_date:desc",
            "select": "id,doi,title,publication_year,publication_date,authorships,primary_location,best_oa_location,open_access,ids,abstract_inverted_index",
        }
        if keyword.strip():
            params["search"] = keyword.strip()
        response = get_with_retry(f"{OPENALEX_API}/works", params=params, timeout=45, attempts=3)
        items = response.json().get("results", [])
        raw_pages_scanned += 1
        if not items:
            has_more = False
            break
        has_more = len(items) == 100
        page_records = []
        for item in items:
            source = (item.get("primary_location") or {}).get("source") or {}
            authors = [
                (authorship.get("author") or {}).get("display_name")
                for authorship in (item.get("authorships") or [])
                if (authorship.get("author") or {}).get("display_name")
            ]
            best = item.get("best_oa_location") or {}
            record = {
                "title": item.get("title") or "", "authors": "; ".join(authors),
                "year": item.get("publication_year"),
                "journal": source.get("display_name") or "",
                "issn": "; ".join(source.get("issn") or []),
                "publisher": source.get("host_organization_name") or "",
                "doi": (item.get("doi") or "").replace("https://doi.org/", ""),
                "article_url": best.get("landing_page_url") or item.get("doi") or item.get("id") or "",
                "pdf_url": best.get("pdf_url") or "", "source": "OpenAlex — jurnal Indonesia",
                "abstract": reconstruct_abstract(item.get("abstract_inverted_index")),
                "open_access": bool((item.get("open_access") or {}).get("is_oa")),
                "_openalex_id": item.get("id") or "",
            }
            key = article_dedupe_key(record)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            page_records.append(record)

        # One indexed-DOI lookup per API page replaces dozens of round trips.
        existing_dois = get_existing_dois(page_records)
        new_records = []
        for record in page_records:
            doi = normalize_doi(record.get("doi"))
            if doi and doi in existing_dois:
                continue
            # Keep the old metadata-based duplicate protection for DOI-less items.
            if not doi and article_already_indexed(record):
                continue
            new_records.append(record)
            if len(new_records) + len(collected) >= limit:
                break
        if new_records:
            # Persist a full page in one transaction; the bulk upsert also
            # protects against the same DOI arriving from Crossref/OAI-PMH.
            save_articles_batch([{**r, "publication_year": r.get("year")} for r in new_records])
            collected.extend(new_records)
        api_page += 1
        if len(items) < 100:
            has_more = False
            break
    result = pd.DataFrame(collected)
    result.attrs["has_more"] = has_more
    result.attrs["next_api_page"] = api_page
    result.attrs["dedupe_keys"] = list(seen_keys)
    return result
