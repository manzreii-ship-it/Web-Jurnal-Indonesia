from modules.common import *
from modules.database import normalize_issn


def _clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()

def parse_garuda_journal_page(html):
    """Parse one public GARUDA journal directory page into conservative metadata rows."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    seen = set()
    for link in soup.select('a[href*="/journal/view/"]'):
        href = link.get("href", "")
        match = re.search(r"/journal/view/(\d+)", href)
        title = _clean_text(link.get_text(" ", strip=True)).strip('"\' ')
        if not match or not title or title.lower() in {"image: cover", "cover"}:
            continue
        gid = match.group(1)
        if gid in seen:
            continue
        seen.add(gid)
        card = link
        card_text = ""
        for _ in range(6):
            if card.parent is None:
                break
            card = card.parent
            card_text = _clean_text(card.get_text(" ", strip=True))
            if "ISSN" in card_text.upper() and ("EISSN" in card_text.upper() or "PUBLISHER" in card_text.upper()):
                break
        issn_match = re.search(r"ISSN\s*:\s*([0-9Xx-]{8,9}|-)", card_text, re.I)
        eissn_match = re.search(r"E-?ISSN\s*:\s*([0-9Xx-]{8,9}|-)", card_text, re.I)
        # The publisher is the link in the same journal card, not guessed from the title.
        publisher = ""
        for a in card.select('a[href*="/publisher/view/"]'):
            publisher = _clean_text(a.get_text(" ", strip=True))
            if publisher:
                break
        subjects = []
        for a in card.select('a[href*="/subject/"]'):
            value = _clean_text(a.get_text(" ", strip=True))
            if value and value not in subjects:
                subjects.append(value)
        rows.append({
            "garuda_id": gid,
            "journal_title": title,
            "issn": normalize_issn(issn_match.group(1)) if issn_match and issn_match.group(1) != "-" else None,
            "eissn": normalize_issn(eissn_match.group(1)) if eissn_match and eissn_match.group(1) != "-" else None,
            "publisher": publisher,
            "subject": "; ".join(subjects),
            "journal_url": requests.compat.urljoin(GARUDA_BASE, href),
            "catalog_source": "GARUDA",
        })
    return rows

def import_garuda_pages(start_page=1, page_count=5):
    """Import a small, throttled page range; user can resume from the next page."""
    headers = {"User-Agent": "JurnalScope/4.2 (academic metadata catalog; contact via project maintainer)"}
    inserted = updated = scanned = 0
    for page_no in range(int(start_page), int(start_page) + int(page_count)):
        response = get_with_retry(f"{GARUDA_BASE}/journal", params={"page": page_no}, headers=headers, timeout=45)
        records = parse_garuda_journal_page(response.text)
        if not records:
            # Do not report a successful sync or move the checkpoint when the
            # upstream HTML changes, blocks the request, or returns an error page.
            title = _clean_text(BeautifulSoup(response.text, "html.parser").title.get_text(" ", strip=True)) if BeautifulSoup(response.text, "html.parser").title else "tanpa judul"
            raise RuntimeError(f"GARUDA halaman {page_no} tidak menghasilkan data jurnal (halaman: {title}). Sinkronisasi dihentikan agar posisi tidak terlewati.")
        scanned += len(records)
        with engine.begin() as conn:
            for row in records:
                existing = conn.execute(text("SELECT id FROM journal_sources WHERE garuda_id=:gid"), {"gid": row["garuda_id"]}).first()
                # Fallback matching helps older rows added manually avoid duplicates.
                if not existing:
                    existing = conn.execute(text("""SELECT id FROM journal_sources
                        WHERE LOWER(journal_title)=LOWER(:title)
                        AND COALESCE(issn,'')=COALESCE(:issn,'')
                        LIMIT 1"""), {"title": row["journal_title"], "issn": row["issn"]}).first()
                values = {**row, "created": datetime.now(timezone.utc).isoformat(), "updated": datetime.now(timezone.utc).isoformat()}
                if existing:
                    conn.execute(text("""UPDATE journal_sources SET journal_title=:journal_title,
                        issn=COALESCE(:issn,issn), eissn=:eissn, publisher=:publisher, subject=:subject,
                        journal_url=:journal_url, garuda_id=:garuda_id, catalog_source=:catalog_source,
                        updated_at=:updated, country_note='Indonesia' WHERE id=:id"""), {**values, "id": existing[0]})
                    updated += 1
                else:
                    conn.execute(text("""INSERT INTO journal_sources
                        (journal_title,issn,eissn,publisher,subject,journal_url,garuda_id,catalog_source,
                         country_note,created_at,updated_at)
                        VALUES (:journal_title,:issn,:eissn,:publisher,:subject,:journal_url,:garuda_id,
                         :catalog_source,'Indonesia',:created,:updated)"""), values)
                    inserted += 1
        time.sleep(1.0)
    return inserted, updated, scanned
