from modules.common import *
from modules.database import get_existing_dois, normalize_doi


def reconstruct_abstract(inverted):
    if not isinstance(inverted, dict):
        return ""
    words = []
    for word, positions in inverted.items():
        for pos in positions or []:
            words.append((int(pos), word))
    return " ".join(word for _, word in sorted(words))

def article_dedupe_key(record):
    """Stable cross-source key: DOI first, otherwise normalized title/year/journal."""
    import hashlib
    doi = normalize_doi(record.get("doi"))
    if doi:
        return "doi:" + doi
    title = re.sub(r"\s+", " ", (record.get("title") or "").strip().lower())
    journal = re.sub(r"\s+", " ", (record.get("journal") or "").strip().lower())
    year = str(record.get("year") or record.get("publication_year") or "")
    raw = "|".join((title, year, journal))
    return "meta:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

def article_already_indexed(record):
    """Check the persistent database, not only the current browser session."""
    doi = normalize_doi(record.get("doi"))
    with engine.connect() as conn:
        if doi:
            found = conn.execute(text("SELECT 1 FROM articles WHERE lower(doi)=:doi OR lower(doi)=:full_doi LIMIT 1"),
                                 {"doi": doi, "full_doi": "https://doi.org/" + doi}).first()
            if found:
                return True
        title = re.sub(r"\s+", " ", (record.get("title") or "").strip().lower())
        journal = re.sub(r"\s+", " ", (record.get("journal") or "").strip().lower())
        year = record.get("year") or record.get("publication_year")
        if title and year:
            found = conn.execute(text("""SELECT 1 FROM articles
                WHERE lower(trim(title))=:title AND publication_year=:year
                AND (:journal='' OR lower(trim(journal))=:journal) LIMIT 1"""),
                {"title": title, "year": int(year), "journal": journal}).first()
            return bool(found)
    return False
