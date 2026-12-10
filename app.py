import streamlit as st
import requests
import pandas as pd
import time
from datetime import datetime

API = "https://api.crossref.org/works"

st.set_page_config(page_title="Jurnal Indonesia Scraper", page_icon="📚", layout="wide")
st.title("📚 Web Scraping Jurnal Indonesia")
st.caption("Pencarian metadata artikel jurnal melalui Crossref REST API. Gunakan hasil sebagai data awal dan verifikasi ke laman penerbit.")

with st.sidebar:
    st.header("Pengaturan pencarian")
    keyword = st.text_input("Kata kunci", "teknologi informasi")
    max_rows = st.slider("Jumlah hasil", 5, 100, 25, step=5)
    year_from = st.number_input("Tahun mulai", min_value=1900, max_value=2100, value=2018)
    year_to = st.number_input("Tahun akhir", min_value=1900, max_value=2100, value=datetime.now().year)
    indonesia_only = st.checkbox("Utamakan afiliasi Indonesia", value=True)
    run = st.button("🔎 Cari jurnal", type="primary", use_container_width=True)

def first_value(obj, key, default=""):
    vals = obj.get(key) or []
    return vals[0] if vals else default

def clean_abstract(value):
    if not value:
        return ""
    import re
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()

def fetch_records(term, limit, y1, y2, indonesia_only):
    params = {
        "query.bibliographic": term,
        "filter": f"type:journal-article,from-pub-date:{int(y1)}-01-01,until-pub-date:{int(y2)}-12-31",
        "rows": limit,
        "select": "DOI,title,author,published,created,container-title,URL,abstract,type,link"
    }
    headers = {"User-Agent": "JurnalIndonesiaScraper/1.0 (student project; mailto:student@example.com)"}
    response = requests.get(API, params=params, headers=headers, timeout=30)
    response.raise_for_status()
    items = response.json().get("message", {}).get("items", [])
    records = []
    for item in items:
        authors = item.get("author", [])
        names = []
        affiliations = []
        for author in authors:
            given = author.get("given", "")
            family = author.get("family", "")
            names.append((given + " " + family).strip())
            for aff in author.get("affiliation", []) or []:
                name = aff.get("name", "")
                if name:
                    affiliations.append(name)
        aff_text = "; ".join(dict.fromkeys(affiliations))
        if indonesia_only and aff_text and "indonesia" not in aff_text.lower():
            continue
        published = item.get("published", {}).get("date-parts", [[]])
        year = published[0][0] if published and published[0] else ""
        records.append({
            "Judul": first_value(item, "title"),
            "Penulis": ", ".join([n for n in names if n]),
            "Tahun": year,
            "Nama Jurnal": first_value(item, "container-title"),
            "Afiliasi": aff_text,
            "Abstrak": clean_abstract(item.get("abstract", "")),
            "DOI": item.get("DOI", ""),
            "URL": item.get("URL", "")
        })
    return records

if run:
    if not keyword.strip():
        st.warning("Masukkan kata kunci terlebih dahulu.")
    elif year_from > year_to:
        st.error("Tahun mulai tidak boleh lebih besar dari tahun akhir.")
    else:
        with st.spinner("Mengambil metadata dari Crossref..."):
            try:
                data = fetch_records(keyword.strip(), max_rows, year_from, year_to, indonesia_only)
                st.session_state["records"] = data
                st.session_state["query"] = keyword
            except requests.RequestException as exc:
                st.error(f"Gagal mengakses Crossref: {exc}")

records = st.session_state.get("records", [])
if records:
    df = pd.DataFrame(records)
    a, b, c = st.columns(3)
    a.metric("Artikel ditemukan", len(df))
    b.metric("Kata kunci", st.session_state.get("query", "-"))
    c.metric("Rentang tahun", f"{year_from}–{year_to}")
    st.dataframe(df, use_container_width=True, hide_index=True)
    csv = df.to_csv(index=False).encode("utf-8-sig")
    excel_buffer = __import__("io").BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Hasil Scraping")
    left, right = st.columns(2)
    left.download_button("⬇️ Unduh CSV", csv, "hasil_jurnal_indonesia.csv", "text/csv", use_container_width=True)
    right.download_button("⬇️ Unduh Excel", excel_buffer.getvalue(), "hasil_jurnal_indonesia.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                          use_container_width=True)
else:
    st.info("Masukkan kata kunci lalu tekan **Cari jurnal**. Contoh: jaringan komputer, keamanan siber, atau pembelajaran.")

st.divider()
st.caption("Catatan: Crossref menyediakan metadata yang disetor penerbit. Tidak semua artikel memiliki abstrak atau afiliasi; centang afiliasi Indonesia hanya menyaring data yang mencantumkan afiliasi dan memuat kata 'Indonesia'. Hasil bukan jaminan seluruh artikel berasal dari jurnal Indonesia.")
