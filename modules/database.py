from modules.common import *


def normalize_issn(value):
    """Normalize ISSN values safely across strings, numbers, pandas NA and blanks."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    # Numeric ISSNs can arrive from CSV/SQLite as int/float. Never pass them
    # directly to re.sub; convert first and remove a trailing .0 from floats.
    if isinstance(value, float) and value.is_integer():
        value = str(int(value))
    else:
        value = str(value)
    value = value.strip()
    if value.lower() in {"", "none", "nan", "nat", "<na>", "null"}:
        return ""
    return re.sub(r"[^0-9Xx]", "", value).upper()

def format_crossref_issn(value):
    """Return a checksum-valid ISSN in Crossref's canonical 4-4 format."""
    normalized = normalize_issn(value)
    if len(normalized) != 8:
        raise ValueError(f"ISSN tidak valid untuk Crossref: {value!r}")
    # Reject placeholders and mistyped values before they reach Crossref.
    total = sum((8 - i) * int(ch) for i, ch in enumerate(normalized[:7]))
    check = (11 - (total % 11)) % 11
    expected = "X" if check == 10 else str(check)
    if normalized[7] != expected:
        raise ValueError(f"Checksum ISSN tidak valid: {normalized[:4]}-{normalized[4:]}")
    return normalized[:4] + "-" + normalized[4:]

def normalize_doi(value):
    """Return one canonical DOI form for DOI URLs, prefixes and plain DOI values."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    doi = str(value).strip().lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    doi = re.sub(r"^doi\s*:\s*", "", doi)
    doi = doi.strip().strip("<>\\\"' ")
    # DOI values copied with sentence punctuation should not create new keys.
    doi = doi.rstrip(".,;)")
    return doi

def save_article(record):
    doi = normalize_doi(record.get("doi"))
    if not doi:
        # Use a stable fallback key for records without DOI.
        import hashlib
        key = "|".join([
            (record.get("title") or "").strip().lower(),
            str(record.get("publication_year") or ""),
            (record.get("journal") or "").strip().lower()
        ])
        doi = "no-doi:" + hashlib.sha256(key.encode("utf-8")).hexdigest()
    values = {
        "doi": doi,
        "title": record.get("title") or "",
        "authors": record.get("authors") or "",
        "publication_year": record.get("publication_year"),
        "journal": record.get("journal") or "",
        "issn": normalize_issn(record.get("issn")),
        "publisher": record.get("publisher") or "",
        "abstract": record.get("abstract") or "",
        "article_url": record.get("article_url") or "",
        "source": record.get("source") or "",
        "indexed_at": datetime.now(timezone.utc).isoformat()
    }
    # A single atomic upsert prevents the SELECT-then-INSERT race that caused
    # PostgreSQL UniqueViolation when the same DOI arrives twice in one batch
    # or from overlapping requests. Existing records are updated, never deleted.
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO articles
                (doi,title,authors,publication_year,journal,issn,publisher,abstract,article_url,source,indexed_at)
            VALUES
                (:doi,:title,:authors,:publication_year,:journal,:issn,:publisher,:abstract,:article_url,:source,:indexed_at)
            ON CONFLICT (doi) DO UPDATE SET
                title=CASE WHEN EXCLUDED.title <> '' THEN EXCLUDED.title ELSE articles.title END,
                authors=CASE WHEN EXCLUDED.authors <> '' THEN EXCLUDED.authors ELSE articles.authors END,
                publication_year=COALESCE(EXCLUDED.publication_year, articles.publication_year),
                journal=CASE WHEN EXCLUDED.journal <> '' THEN EXCLUDED.journal ELSE articles.journal END,
                issn=CASE WHEN EXCLUDED.issn <> '' THEN EXCLUDED.issn ELSE articles.issn END,
                publisher=CASE WHEN EXCLUDED.publisher <> '' THEN EXCLUDED.publisher ELSE articles.publisher END,
                abstract=CASE WHEN EXCLUDED.abstract <> '' THEN EXCLUDED.abstract ELSE articles.abstract END,
                article_url=CASE WHEN EXCLUDED.article_url <> '' THEN EXCLUDED.article_url ELSE articles.article_url END,
                source=CASE WHEN EXCLUDED.source <> '' THEN EXCLUDED.source ELSE articles.source END,
                indexed_at=EXCLUDED.indexed_at
        """), values)

def save_articles_batch(records):
    """Persist many records in one database transaction instead of one per row."""
    if not records:
        return 0
    by_doi = {}
    now = datetime.now(timezone.utc).isoformat()
    for record in records:
        doi = normalize_doi(record.get("doi"))
        if not doi:
            import hashlib
            raw = "|".join([(record.get("title") or "").strip().lower(),
                            str(record.get("publication_year") or record.get("year") or ""),
                            (record.get("journal") or "").strip().lower()])
            doi = "no-doi:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
        incoming = {
            "doi": doi, "title": record.get("title") or "",
            "authors": record.get("authors") or "",
            "publication_year": record.get("publication_year") or record.get("year"),
            "journal": record.get("journal") or "",
            "issn": normalize_issn(record.get("issn")),
            "publisher": record.get("publisher") or "",
            "abstract": record.get("abstract") or "",
            "article_url": record.get("article_url") or "",
            "source": record.get("source") or "", "indexed_at": now,
        }
        existing = by_doi.get(doi)
        if existing is None:
            by_doi[doi] = incoming
        else:
            # Keep the most complete value when a DOI appears more than once
            # in the same upstream page/batch.
            for field, value in incoming.items():
                if field == "doi" or field == "indexed_at":
                    continue
                if field == "source" and value and existing.get(field) and value not in existing[field]:
                    existing[field] = existing[field] + "; " + value
                elif value not in (None, ""):
                    current = existing.get(field)
                    if current in (None, "") or (isinstance(value, str) and isinstance(current, str) and len(value) > len(current)):
                        existing[field] = value
    sql = text("""
        INSERT INTO articles
            (doi,title,authors,publication_year,journal,issn,publisher,abstract,article_url,source,indexed_at)
        VALUES
            (:doi,:title,:authors,:publication_year,:journal,:issn,:publisher,:abstract,:article_url,:source,:indexed_at)
        ON CONFLICT (doi) DO UPDATE SET
            title=CASE WHEN EXCLUDED.title <> '' THEN EXCLUDED.title ELSE articles.title END,
            authors=CASE WHEN EXCLUDED.authors <> '' THEN EXCLUDED.authors ELSE articles.authors END,
            publication_year=COALESCE(EXCLUDED.publication_year, articles.publication_year),
            journal=CASE WHEN EXCLUDED.journal <> '' THEN EXCLUDED.journal ELSE articles.journal END,
            issn=CASE WHEN EXCLUDED.issn <> '' THEN EXCLUDED.issn ELSE articles.issn END,
            publisher=CASE WHEN EXCLUDED.publisher <> '' THEN EXCLUDED.publisher ELSE articles.publisher END,
            abstract=CASE WHEN EXCLUDED.abstract <> '' THEN EXCLUDED.abstract ELSE articles.abstract END,
            article_url=CASE WHEN EXCLUDED.article_url <> '' THEN EXCLUDED.article_url ELSE articles.article_url END,
            source=CASE WHEN EXCLUDED.source <> '' THEN EXCLUDED.source ELSE articles.source END,
            indexed_at=EXCLUDED.indexed_at
    """)
    with engine.begin() as conn:
        conn.execute(sql, list(by_doi.values()))
    return len(by_doi)

def get_existing_dois(records):
    """Check all DOI keys in one database round trip (instead of one query per article)."""
    dois = sorted({normalize_doi(r.get("doi")) for r in records if normalize_doi(r.get("doi"))})
    if not dois:
        return set()
    params = {f"d{i}": value for i, value in enumerate(dois)}
    placeholders = ",".join(f":d{i}" for i in range(len(dois)))
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT lower(doi) FROM articles WHERE lower(doi) IN ({placeholders})"), params).fetchall()
    return {row[0] for row in rows}

def get_sync_state(key, default=""):
    with engine.connect() as conn:
        row = conn.execute(text("SELECT state_value FROM sync_state WHERE state_key=:k"), {"k": key}).first()
    return row[0] if row and row[0] is not None else default

def set_sync_state(key, value):
    """Persist a checkpoint with one atomic statement (no SELECT-then-write race)."""
    now = datetime.now(timezone.utc).isoformat()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO sync_state(state_key,state_value,updated_at)
            VALUES (:k,:v,:t)
            ON CONFLICT (state_key) DO UPDATE SET
                state_value=EXCLUDED.state_value,
                updated_at=EXCLUDED.updated_at
        """), {"k": key, "v": str(value), "t": now})

def save_search_history(keyword, year_min, year_max, limit, result_count):
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO search_history
            (keyword,year_min,year_max,result_limit,result_count,searched_at)
            VALUES (:keyword,:year_min,:year_max,:result_limit,:result_count,:searched_at)"""), {
                "keyword": keyword.strip(), "year_min": int(year_min), "year_max": int(year_max),
                "result_limit": int(limit), "result_count": int(result_count),
                "searched_at": datetime.now(timezone.utc).isoformat()
            })

def query_df(sql, params=None):
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})
