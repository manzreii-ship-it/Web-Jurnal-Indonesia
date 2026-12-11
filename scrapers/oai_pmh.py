from modules.common import *
from modules.database import normalize_issn, normalize_doi, save_article, save_articles_batch, get_sync_state, set_sync_state


def oai_records(endpoint, max_records):
    # DataFrame cells may contain NaN/NA instead of an empty string.
    try:
        endpoint_missing = endpoint is None or bool(pd.isna(endpoint))
    except (TypeError, ValueError):
        endpoint_missing = endpoint is None
    endpoint = "" if endpoint_missing else str(endpoint).strip()
    if not endpoint.startswith(("https://", "http://")):
        raise ValueError("Endpoint OAI-PMH tidak valid: harus diawali http:// atau https://.")
    if int(max_records) <= 0:
        return 0
    headers = {"User-Agent": "JurnalScope/4.4 (public OAI-PMH metadata harvester)"}

    # Preflight the endpoint so unsupported repositories fail with a useful
    # message instead of a confusing XML parsing error during harvesting.
    import hashlib
    endpoint_key = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()[:20]
    token_key = "oai_token_" + endpoint_key
    formats_response = get_with_retry(endpoint, params={"verb": "ListMetadataFormats"},
                                      timeout=15, headers=headers)
    try:
        formats_root = ET.fromstring(formats_response.content)
    except ET.ParseError as exc:
        raise RuntimeError(f"Endpoint OAI-PMH tidak mengirim XML valid: {exc}") from exc
    ns = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
    formats_error = formats_root.find("oai:error", ns)
    if formats_error is not None:
        raise ValueError(f"OAI-PMH {formats_error.attrib.get('code')}: {formats_error.text or 'endpoint menolak ListMetadataFormats'}")
    available = [node.findtext("oai:metadataPrefix", default="", namespaces=ns)
                 for node in formats_root.findall(".//oai:metadataFormat", ns)]
    if "oai_dc" not in available:
        offered = ", ".join(x for x in available if x) or "tidak terdeteksi"
        raise ValueError(f"Repositori tidak menyediakan metadataPrefix oai_dc. Format tersedia: {offered}.")

    token = get_sync_state(token_key, "") or None
    processed = 0
    safe_limit = min(int(max_records), 100)
    while processed < safe_limit:
        params = {"verb": "ListRecords", "metadataPrefix": "oai_dc"} if not token else {"verb": "ListRecords", "resumptionToken": token}
        response = get_with_retry(endpoint, params=params, timeout=15, headers=headers)
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as exc:
            raise RuntimeError(f"Respons ListRecords bukan XML valid: {exc}") from exc
        error = root.find("oai:error", ns)
        if error is not None:
            code = error.attrib.get("code", "unknown")
            if code == "noRecordsMatch":
                break
            raise ValueError(f"OAI-PMH {code}: {error.text or 'permintaan ditolak'}")
        records = root.findall(".//oai:record", ns)
        if not records and not root.find(".//oai:resumptionToken", ns):
            break
        page_records = []
        for rec in records:
            dc = rec.find("oai:metadata/dc:dc", ns)
            if dc is None:
                continue
            def vals(tag):
                return [x.text.strip() for x in dc.findall(f"dc:{tag}", ns) if x.text and x.text.strip()]
            titles, creators, dates, ids, sources, desc = (vals(x) for x in ["title", "creator", "date", "identifier", "source", "description"])
            year_match = re.search(r"(19|20)\d{2}", " ".join(dates))
            doi_match = next((x for x in ids if "doi.org/" in x.lower() or x.lower().startswith("10.")), "")
            doi_value = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi_match, flags=re.I)
            url_match = next((x for x in ids if x.startswith("http")), "")
            page_records.append({
                "doi": doi_value, "title": titles[0] if titles else "",
                "authors": "; ".join(creators),
                "publication_year": int(year_match.group(0)) if year_match else None,
                "journal": sources[0] if sources else "", "issn": "", "publisher": "",
                "abstract": " ".join(desc), "article_url": url_match, "source": "OAI-PMH",
            })
        processed += save_articles_batch(page_records)
        token_el = root.find(".//oai:resumptionToken", ns)
        token = token_el.text.strip() if token_el is not None and token_el.text else None
        # Preserve the provider resumption token even when this run reaches its
        # local batch budget. Clearing it here would restart from page one forever.
        if not token:
            set_sync_state(token_key, "")
            break
        set_sync_state(token_key, token)
        if processed >= safe_limit:
            break
        time.sleep(0.25)
    return processed
