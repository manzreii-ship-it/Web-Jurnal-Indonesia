import io
import re
from datetime import date

import pandas as pd
import requests
import streamlit as st

# JurnalScope V3 Professional
# Sumber metadata: Crossref REST API

st.set_page_config(
    page_title="JurnalScope | Pencarian Jurnal",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
:root {
    --ink: #14263d;
    --muted: #62748a;
    --line: #e3eaf2;
    --panel: #ffffff;
    --accent: #087e8b;
}
.stApp { background: #f4f7fb; color: var(--ink); }
[data-testid="stHeader"] { background: rgba(244,247,251,.94); }
.block-container { max-width: 1320px; padding: 1.3rem 1.5rem 3rem; }
#MainMenu, footer { visibility: hidden; }
.hero {
    background: linear-gradient(120deg,#102a43 0%,#176b87 58%,#279b91 100%);
    border-radius: 24px; padding: 2rem 2.1rem; color: white;
    margin: .2rem 0 1.25rem; box-shadow: 0 12px 30px rgba(16,42,67,.13);
}
.hero h1 { color: white !important; font-size: clamp(2rem,5vw,3rem); margin: 0 0 .45rem; }
.hero p { color: #e4f4f5 !important; font-size: 1.03rem; margin: 0; line-height: 1.65; }
.eyebrow { color: #b9e7e5; text-transform: uppercase; letter-spacing: .12em; font-size: .75rem; font-weight: 700; margin-bottom: .55rem; }
.panel {
    background: white; border: 1px solid var(--line); border-radius: 18px;
    padding: 1.15rem 1.25rem; margin: .7rem 0 1rem;
    box-shadow: 0 4px 16px rgba(16,42,67,.045);
}
.panel-title { color: var(--ink); font-size: 1.2rem; font-weight: 750; margin-bottom: .2rem; }
.panel-subtitle { color: var(--muted); font-size: .9rem; margin-bottom: .8rem; }
div[data-testid="stMetric"] {
    background: white; border: 1px solid var(--line); padding: 13px 15px;
    border-radius: 15px; box-shadow: 0 3px 12px rgba(16,42,67,.04);
}
div[data-testid="stMetricLabel"] p { color: var(--muted); }
.stButton button, .stDownloadButton button, .stLinkButton a {
    border-radius: 11px !important; font-weight: 650 !important; min-height: 2.7rem;
}
.stButton button[kind="primary"] { background: #087e8b; border-color: #087e8b; }
a { color: #087e8b !important; }
div[data-testid="stTabs"] button { font-weight: 650; }
div[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
.result-card {
    background: white; border: 1px solid var(--line); border-radius: 14px;
    padding: 1rem 1.1rem; margin: .55rem 0;
}
.result-card h4 { color: #14263d; font-size: 1rem; margin: 0 0 .45rem; line-height: 1.45; }
.result-meta { color: #62748a; font-size: .86rem; line-height: 1.6; }
.badge {
    display: inline-block; background: #e7f5f4; color: #087e8b;
    padding: .18rem .55rem; border-radius: 20px; font-size: .75rem; font-weight: 700;
}
.note { color: #62748a; font-size: .86rem; line-height: 1.65; }
@media (max-width: 700px) {
    .block-container { padding: .75rem .75rem 2rem; }
    .hero { padding: 1.35rem 1.2rem; border-radius: 18px; }
    .hero p { font-size: .94rem; }
    .panel { padding: .95rem; border-radius: 15px; }
    div[data-testid="stMetric"] { padding: 10px; }
    div[data-testid="stMetricValue"] { font-size: 1.45rem; }
}
</style>
""", unsafe_allow_html=True)

API_URL = "https://api.crossref.org/works"
CURRENT_YEAR = date.today().year

CATEGORY_TERMS = {
    "Semua bidang": "",
    "Teknik Komputer & Jaringan": "jaringan komputer OR computer network OR network security",
    "Teknologi Informasi": "teknologi informasi OR information technology",
    "Keamanan Siber": "keamanan siber OR cybersecurity OR information security",
    "Pemrograman & Sistem Informasi": "pemrograman OR programming OR sistem informasi",
    "Pendidikan": "pendidikan OR education",
    "Kesehatan": "kesehatan OR health",
    "Ekonomi & Bisnis": "ekonomi OR bisnis OR economics OR business",
    "Kecerdasan Buatan": "kecerdasan buatan OR artificial intelligence OR machine learning",
}

def strip_html(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", value).strip()

def get_first(item, key):
    values = item.get(key) or []
    return values[0] if values else ""

def extract_year(item):
    for key in ("published-print", "published-online", "published", "created"):
        parts = (item.get(key) or {}).get("date-parts") or []
        if parts and parts[0]:
            return parts[0][0]
    return ""

def extract_record(item):
    author_names, affiliations = [], []
    for author in item.get("author") or []:
        name = " ".join(x for x in [author.get("given", ""), author.get("family", "")] if x).strip()
        if name:
            author_names.append(name)
        for aff in author.get("affiliation") or []:
            if aff.get("name"):
                affiliations.append(aff["name"])
    affiliations = list(dict.fromkeys(affiliations))
    doi = item.get("DOI", "")
    return {
        "Judul": get_first(item, "title"),
        "Penulis": "; ".join(author_names),
        "Tahun": extract_year(item),
        "Nama Jurnal": get_first(item, "container-title"),
        "Afiliasi": "; ".join(affiliations),
        "Abstrak": strip_html(item.get("abstract", "")),
        "DOI": doi,
        "URL": item.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
        "Penerbit": item.get("publisher", ""),
        "Jenis": item.get("type", ""),
    }

@st.cache_data(ttl=900, show_spinner=False)
def search_crossref(keyword, category, year_start, year_end, limit):
    query = keyword.strip()
    category_term = CATEGORY_TERMS.get(category, "")
    if category_term:
        query = f"{query} {category_term}".strip() if query else category_term

    params = {
        "query.bibliographic": query,
        "filter": (
            f"type:journal-article,"
            f"from-pub-date:{year_start}-01-01,"
            f"until-pub-date:{year_end}-12-31"
        ),
        "rows": limit,
        "select": "DOI,title,author,affiliation,published,published-print,published-online,created,"
                  "container-title,URL,abstract,type,publisher",
        "sort": "relevance",
        "order": "desc",
    }
    headers = {"User-Agent": "JurnalScopeStudentProject/3.0 (educational metadata search)"}
    response = requests.get(API_URL, params=params, headers=headers, timeout=35)
    response.raise_for_status()
    payload = response.json()
    message = payload.get("message", {})
    rows = [extract_record(item) for item in message.get("items", [])]
    return rows, message.get("total-results", 0)

def is_indonesia_affiliation(record):
    return "indonesia" in (record.get("Afiliasi") or "").lower()

if "records" not in st.session_state:
    st.session_state.records = []
if "total_results" not in st.session_state:
    st.session_state.total_results = 0
if "search_history" not in st.session_state:
    st.session_state.search_history = []
if "last_search" not in st.session_state:
    st.session_state.last_search = {}

st.markdown("""
<div class="hero">
  <div class="eyebrow">Riset akademik • X TKJ</div>
  <h1>📚 JurnalScope</h1>
  <p>Temukan, tinjau, dan kumpulkan metadata artikel jurnal melalui Crossref REST API.
  Mulai pencarian langsung dari halaman ini.</p>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="panel"><div class="panel-title">🔎 Pencarian artikel jurnal</div>'
            '<div class="panel-subtitle">Atur kata kunci dan filter, lalu jalankan pencarian.</div>',
            unsafe_allow_html=True)

with st.form("search_form", clear_on_submit=False):
    keyword = st.text_input(
        "Kata kunci",
        value=st.session_state.get("keyword_value", "teknologi informasi"),
        placeholder="Contoh: jaringan komputer, keamanan siber, machine learning",
        help="Masukkan topik atau istilah yang ingin dicari."
    )
    c1, c2 = st.columns(2)
    with c1:
        category = st.selectbox("Bidang ilmu", list(CATEGORY_TERMS.keys()), index=0)
        year_start = st.number_input("Dari tahun", 1900, CURRENT_YEAR, max(1900, CURRENT_YEAR - 8))
    with c2:
        affiliation_filter = st.selectbox(
            "Filter afiliasi",
            ["Semua hasil", "Afiliasi menyebut Indonesia", "Afiliasi tercantum"],
        )
        year_end = st.number_input("Sampai tahun", 1900, CURRENT_YEAR, CURRENT_YEAR)
    limit = st.select_slider("Jumlah metadata yang diminta", options=[10, 20, 25, 50, 75, 100], value=25)
    search_clicked = st.form_submit_button("🚀 Cari artikel jurnal", type="primary", use_container_width=True)

st.markdown('</div>', unsafe_allow_html=True)

if search_clicked:
    st.session_state.keyword_value = keyword
    if year_start > year_end:
        st.error("Tahun awal tidak boleh lebih besar daripada tahun akhir.")
    elif not keyword.strip() and category == "Semua bidang":
        st.warning("Masukkan kata kunci atau pilih bidang ilmu terlebih dahulu.")
    else:
        try:
            with st.spinner("Menghubungi Crossref dan mengolah metadata..."):
                found, total = search_crossref(keyword, category, int(year_start), int(year_end), int(limit))
            if affiliation_filter == "Afiliasi menyebut Indonesia":
                found = [r for r in found if is_indonesia_affiliation(r)]
            elif affiliation_filter == "Afiliasi tercantum":
                found = [r for r in found if r["Afiliasi"].strip()]
            st.session_state.records = found
            st.session_state.total_results = total
            st.session_state.last_search = {
                "keyword": keyword or category,
                "category": category,
                "year_start": int(year_start),
                "year_end": int(year_end),
                "filter": affiliation_filter,
                "limit": int(limit),
            }
            st.session_state.search_history.insert(0, {
                "Kata kunci": keyword or category,
                "Bidang": category,
                "Tahun": f"{year_start}–{year_end}",
                "Filter afiliasi": affiliation_filter,
                "Hasil tampil": len(found),
            })
            st.session_state.search_history = st.session_state.search_history[:10]
        except requests.Timeout:
            st.error("Permintaan ke Crossref terlalu lama. Periksa koneksi lalu coba lagi.")
        except requests.RequestException as exc:
            st.error(f"Tidak dapat mengambil data dari Crossref: {exc}")
        except (ValueError, KeyError) as exc:
            st.error(f"Format data dari sumber tidak dapat dibaca: {exc}")

records = st.session_state.records
last = st.session_state.last_search

if records:
    df = pd.DataFrame(records)
    st.markdown("### Ringkasan hasil")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Metadata tampil", len(df))
    m2.metric("Total menurut Crossref", f"{st.session_state.total_results:,}")
    m3.metric("Rentang tahun", f"{last.get('year_start','–')}–{last.get('year_end','–')}")
    m4.metric("Memiliki DOI", int(df["DOI"].astype(bool).sum()))

    st.caption(
        f"Hasil untuk **{last.get('keyword','')}** · {last.get('category','')} · "
        f"Filter: {last.get('filter','')}"
    )

    tab_results, tab_detail, tab_history, tab_info = st.tabs(
        ["📋 Hasil", "🔍 Detail artikel", "🕘 Riwayat", "ℹ️ Tentang data"]
    )
    with tab_results:
        st.markdown("#### Daftar metadata")
        st.caption("Tabel dapat digeser ke samping untuk melihat kolom lainnya.")
        display_cols = ["Judul", "Penulis", "Tahun", "Nama Jurnal", "Afiliasi", "DOI"]
        st.dataframe(
            df[display_cols], use_container_width=True, hide_index=True, height=460,
            column_config={
                "Judul": st.column_config.TextColumn(width="large"),
                "Penulis": st.column_config.TextColumn(width="medium"),
                "Nama Jurnal": st.column_config.TextColumn(width="medium"),
                "Afiliasi": st.column_config.TextColumn(width="medium"),
                "DOI": st.column_config.TextColumn(width="medium"),
            }
        )
        c1, c2 = st.columns(2)
        csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
        excel_io = io.BytesIO()
        with pd.ExcelWriter(excel_io, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Metadata Jurnal")
            ws = writer.sheets["Metadata Jurnal"]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cells in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in cells[:100])
                ws.column_dimensions[cells[0].column_letter].width = min(max(max_len + 2, 14), 45)
        c1.download_button("⬇️ Unduh CSV", csv_bytes, "hasil_jurnal_indonesia.csv",
                           "text/csv", use_container_width=True)
        c2.download_button("⬇️ Unduh Excel", excel_io.getvalue(),
                           "hasil_jurnal_indonesia.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True)

    with tab_detail:
        options = [f"{i+1}. {(r['Judul'] or 'Judul tidak tersedia')[:100]}" for i, r in enumerate(records)]
        selected = st.selectbox("Pilih artikel untuk melihat detail", options)
        record = records[options.index(selected)]
        st.markdown(f"### {record['Judul'] or 'Judul tidak tersedia'}")
        st.write("**Penulis:**", record["Penulis"] or "Tidak tersedia pada metadata")
        st.write("**Nama jurnal:**", record["Nama Jurnal"] or "Tidak tersedia")
        st.write("**Tahun:**", record["Tahun"] or "Tidak tersedia")
        st.write("**Penerbit:**", record["Penerbit"] or "Tidak tersedia")
        st.write("**Afiliasi:**", record["Afiliasi"] or "Tidak tersedia pada metadata")
        st.write("**DOI:**", record["DOI"] or "Tidak tersedia")
        if record["URL"]:
            st.link_button("Buka laman artikel / DOI ↗", record["URL"])
        st.markdown("**Abstrak**")
        st.write(record["Abstrak"] or "Abstrak tidak disediakan dalam metadata Crossref.")

    with tab_history:
        if st.session_state.search_history:
            st.dataframe(pd.DataFrame(st.session_state.search_history),
                         use_container_width=True, hide_index=True)
        else:
            st.info("Riwayat pencarian akan tampil setelah pencarian dilakukan.")

    with tab_info:
        st.markdown("""
        **Sumber metadata**

        Aplikasi mengirim permintaan ke Crossref REST API, menerima metadata dalam format
        JSON, lalu menyajikannya sebagai tabel. Ketersediaan judul, penulis, afiliasi,
        abstrak, dan DOI bergantung pada data yang disetorkan penerbit.

        **Catatan verifikasi**

        Crossref bukan katalog khusus jurnal Indonesia. Filter afiliasi Indonesia hanya
        menyaring metadata yang mencantumkan kata “Indonesia”; hasilnya bukan jaminan
        bahwa seluruh artikel berasal dari jurnal Indonesia. Selalu periksa laman penerbit
        dan DOI sebelum menggunakan artikel sebagai referensi. Aplikasi ini tidak
        mengunduh PDF atau teks penuh artikel.
        """)
else:
    st.markdown("### Mulai dengan salah satu topik ini")
    examples = st.columns(3)
    examples[0].markdown('<div class="panel"><div class="panel-title">💻 TKJ & jaringan</div><div class="note">Jaringan komputer, routing, network security.</div></div>', unsafe_allow_html=True)
    examples[1].markdown('<div class="panel"><div class="panel-title">🔐 Keamanan siber</div><div class="note">Cybersecurity, keamanan informasi, privasi.</div></div>', unsafe_allow_html=True)
    examples[2].markdown('<div class="panel"><div class="panel-title">🤖 Teknologi baru</div><div class="note">Artificial intelligence, machine learning, IoT.</div></div>', unsafe_allow_html=True)
    st.info("Belum ada hasil pencarian. Isi kata kunci di atas, atur filter, lalu tekan **Cari artikel jurnal**.")

st.markdown("---")
st.markdown(
    '<div class="note">📚 <b>JurnalScope V3 Professional</b> · Proyek pembelajaran X TKJ · '
    'Sumber metadata: Crossref REST API · Verifikasi akhir dilakukan pada laman penerbit.</div>',
    unsafe_allow_html=True
)
