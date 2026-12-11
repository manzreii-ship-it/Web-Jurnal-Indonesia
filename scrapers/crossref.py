from modules.common import *
from modules.database import normalize_issn, format_crossref_issn, normalize_doi, save_article, save_articles_batch, get_sync_state, set_sync_state


def crossref_records(issn, max_records, mailto):
    """Fetch journal works through Crossref's journal/ISSN endpoint.

    Crossref documents /journals/{issn}/works as the direct route for a
    journal. A /works filter fallback is retained for ISSNs not resolvable
    through the journal endpoint. Cursor state is versioned so older cursor
    values from the previous query shape are never reused accidentally.
    """
    normalized = normalize_issn(issn)
    crossref_issn = format_crossref_issn(normalized)
    if int(max_records) <= 0:
        return 0
    mailto = str(mailto or "").strip()
    headers = {"User-Agent": f"JurnalScope/4.4 (mailto:{mailto})" if mailto else "JurnalScope/4.4 (academic metadata harvester)"}
    state_key = "crossref_v2_cursor_" + normalized
    cursor = get_sync_state(state_key, "*")
    if cursor == "DONE":
        return 0

    journal_url = f"https://api.crossref.org/journals/{crossref_issn}/works"
    fallback_url = "https://api.crossref.org/works"
    processed = 0
    use_fallback = get_sync_state("crossref_v2_mode_" + normalized, "journal") == "works_filter"

    # Keep each Streamlit action bounded. One call fetches at most one small page;
    # the cursor is persisted so the next click resumes without repeating data.
    while processed < min(int(max_records), 1000):
        # Crossref supports up to 1,000 rows per cursor request. Larger pages
        # reduce round trips while keeping each database write bounded.
        batch = min(1000, int(max_records) - processed)
        params = {
            "rows": batch,
            "cursor": cursor,
            "filter": "type:journal-article",
            "select": "DOI,title,author,published,published-print,published-online,created,container-title,ISSN,publisher,abstract,URL,type",
        }
        if mailto:
            params["mailto"] = mailto
        url = fallback_url if use_fallback else journal_url
        request_params = dict(params)
        if use_fallback:
            request_params["filter"] = f"issn:{crossref_issn},type:journal-article"
        try:
            response = get_with_retry(url, params=request_params, headers=headers, timeout=20, attempts=2)
        except RuntimeError as exc:
            # Switch only once to the documented works filter. If that also
            # fails, preserve cursor and report the real upstream error.
            if not use_fallback:
                use_fallback = True
                set_sync_state("crossref_v2_mode_" + normalized, "works_filter")
                continue
            raise RuntimeError(f"Crossref gagal untuk ISSN {crossref_issn}. {exc}") from exc

        try:
            payload = response.json().get("message", {})
        except (ValueError, AttributeError) as exc:
            raise RuntimeError(f"Crossref mengirim respons JSON tidak valid untuk ISSN {crossref_issn}.") from exc
        items = payload.get("items", []) or []
        if not items:
            set_sync_state(state_key, "DONE")
            break

        def first_value(value):
            if isinstance(value, (list, tuple)):
                return str(value[0]).strip() if value and value[0] is not None else ""
            return str(value).strip() if value is not None else ""

        page_records = []
        for item in items:
            title = first_value(item.get("title"))
            journal = first_value(item.get("container-title"))
            authors = "; ".join(
                " ".join(x for x in [author.get("given"), author.get("family")] if x)
                for author in (item.get("author") or [])
            )
            date_parts = []
            for date_key in ("published", "published-print", "published-online", "created"):
                candidate = (item.get(date_key) or {}).get("date-parts") or []
                if candidate and candidate[0]:
                    date_parts = candidate[0]
                    break
            year = date_parts[0] if date_parts else None
            try:
                year = int(year) if year is not None else None
            except (TypeError, ValueError):
                year = None
            abstract = re.sub(r"<[^>]+>", " ", item.get("abstract") or "")
            item_issn = first_value(item.get("ISSN")) or crossref_issn
            page_records.append({
                "doi": item.get("DOI"), "title": title, "authors": authors,
                "publication_year": year, "journal": journal, "issn": item_issn,
                "publisher": item.get("publisher"), "abstract": abstract,
                "article_url": item.get("URL"), "source": "Crossref",
            })
        processed += save_articles_batch(page_records)

        next_cursor = payload.get("next-cursor")
        if not next_cursor or len(items) < batch:
            set_sync_state(state_key, "DONE")
            break
        cursor = next_cursor
        set_sync_state(state_key, cursor)
        time.sleep(0.2)  # bounded pause between cursor pages
    return processed
