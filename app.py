import io
import re
from datetime import date

import pandas as pd
import requests
import streamlit as st

# ------------------------------------------------------------
# WEB SCRAPING JURNAL INDONESIA V2
# Sumber metadata: Crossref REST API
# ------------------------------------------------------------

st.set_page_config(
    page_title="JurnalScope | Jurnal Indonesia",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CSS untuk tampilan dashboard
st.markdown("""
<style>
    .stApp { background: #f5f7fb; }
    [data-testid="stHeader"] { background: rgba(245,247,251,0.92); }
    .block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1440px; }
    .hero {
        padding: 1.6rem 1.8rem; border-radius: 22px;
        background: linear-gradient(120deg, #102a43 0%, #176b87 58%, #36a6a0 100%);
        color: white; margin-bottom: 1.2rem;
    }
    .hero h1 { color: white; font-size: 2.2rem; margin: 0 0 .35rem 0; }
    .hero p { color: #e5f4f4; margin: 0; font-size: 1rem; }
    .small-muted { color: #62748a; font-size: .88rem; }
    div[data-testid="stMetric"] {
        background: white; border: 1px solid #e4eaf2; padding: 14px 16px;
        border-radius: 15px; box-shadow: 0 2px 8px rgba(16,42,67,.04);
    }
    div[data-testid="stMetricLabel"] p { color: #526579; }
    .section-title { color: #102a43; font-weight: 700; font-size: 1.15rem; }
    .stButton button, .stDownloadButton button { border-radius: 10px; font-weight: 600; }
    a { color: #087e8b !important; }
    footer {visibility: hidden;}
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
        "select": "DOI,title,author,published,published-print,published-online,created,"
                  "container-title,URL,abstract,type,publisher",
        "sort": "relevance",
        "order": "desc",
    }
    headers = {
        "User-Agent": "JurnalScopeStudentProject/2.0 (educational metadata search)"
    }
    response = requests.get(API_URL, params=params, headers=headers, timeout=35)
    response.raise_for_status()
    payload = response.json()
    message = payload.get("message", {})
    rows = [extract_record(item) for item in message.get("items", [])]
    return rows, message.get("total-results", 0)

def is_indonesia_affiliation(record):
    return "indonesia" in (record.get("Afiliasi") or "").lower()

# Sidebar controls
with st.sidebar:
    st.markdown("## 🔎 Panel pencarian")
    keyword = st.text_input("Kata kunci", value="teknologi informasi",
                            placeholder="Contoh: jaringan komputer")
    category = st.selectbox("Bidang ilmu", list(CATEGORY_TERMS.keys()))
    col_a, col_b = st.columns(2)
    with col_a:
        year_start = st.number_input("Dari tahun", 1900, CURRENT_YEAR, max(1900, CURRENT_YEAR-8))
    with col_b:
        year_end = st.number_input("Sampai", 1900, CURRENT_YEAR, CURRENT_YEAR)
    limit = st.select_slider("Jumlah metadata", options=[10, 20, 25, 50, 75, 100], value=25)
    affiliation_filter = st.selectbox(
        "Penyaringan afiliasi",
        ["Semua hasil", "Afiliasi menyebut Indonesia", "Afiliasi tercantum"],
        help="Penyaringan memakai informasi afiliasi yang tersedia pada metadata Crossref."
    )
    search_clicked = st.button("🚀 Cari artikel jurnal", type="primary", use_container_width=True)
    st.markdown("---")
    st.caption("Sumber: Crossref REST API")
    st.caption("Metadata publik. Tidak mengambil file PDF atau teks penuh artikel.")

# Header
st.markdown("""
<div class="hero">
  <h1>📚 JurnalScope</h1>
  <p>Dashboard pencarian dan pengumpulan metadata artikel jurnal untuk pembelajaran TKJ.</p>
</div>
""", unsafe_allow_html=True)

if "records" not in st.session_state:
    st.session_state.records = []
if "total_results" not in st.session_state:
    st.session_state.total_results = 0
if "search_history" not in st.session_state:
    st.session_state.search_history = []

if search_clicked:
    if year_start > year_end:
        st.error("Tahun awal tidak boleh lebih besar daripada tahun akhir.")
    elif not keyword.strip() and category == "Semua bidang":
        st.warning("Isi kata kunci atau pilih bidang ilmu terlebih dahulu.")
    else:
        try:
            with st.spinner("Menghubungi Crossref dan mengolah metadata..."):
                found, total = search_crossref(
                    keyword, category, int(year_start), int(year_end), int(limit)
                )
            if affiliation_filter == "Afiliasi menyebut Indonesia":
                found = [r for r in found if is_indonesia_affiliation(r)]
            elif affiliation_filter == "Afiliasi tercantum":
                found = [r for r in found if r["Afiliasi"].strip()]
            st.session_state.records = found
            st.session_state.total_results = total
            st.session_state.last_query = keyword or category
            st.session_state.search_history.insert(0, {
                "Kata kunci": keyword or category,
                "Bidang": category,
                "Tahun": f"{year_start}–{year_end}",
                "Hasil tampil": len(found),
            })
            st.session_state.search_history = st.session_state.search_history[:10]
        except requests.Timeout:
            st.error("Permintaan ke Crossref terlalu lama. Coba lagi beberapa saat.")
        except requests.RequestException as exc:
            st.error(f"Tidak dapat mengambil data dari Crossref: {exc}")
        except (ValueError, KeyError) as exc:
            st.error(f"Format data dari sumber tidak dapat dibaca: {exc}")

records = st.session_state.records

if records:
    df = pd.DataFrame(records)
    with st.container():
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Metadata ditampilkan", len(df))
        m2.metric("Perkiraan total Crossref", f"{st.session_state.total_results:,}")
        m3.metric("Tahun pencarian", f"{year_start}–{year_end}")
        m4.metric("Memiliki DOI", int(df["DOI"].astype(bool).sum()))

    tab_results, tab_detail, tab_history, tab_info = st.tabs(
        ["📋 Hasil pencarian", "🔍 Detail artikel", "🕘 Riwayat", "ℹ️ Tentang data"]
    )
    with tab_results:
        st.markdown('<div class="section-title">Daftar metadata artikel</div>', unsafe_allow_html=True)
        st.caption("Pilih baris untuk meninjau data. Geser tabel ke samping untuk kolom lainnya.")
        display_cols = ["Judul", "Penulis", "Tahun", "Nama Jurnal", "Afiliasi", "DOI"]
        st.dataframe(df[display_cols], use_container_width=True, hide_index=True,
                     height=440, column_config={
                         "Judul": st.column_config.TextColumn(width="large"),
                         "Penulis": st.column_config.TextColumn(width="medium"),
                         "Nama Jurnal": st.column_config.TextColumn(width="medium"),
                         "DOI": st.column_config.TextColumn(width="medium"),
                     })
        c1, c2 = st.columns(2)
        csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
        excel_io = io.BytesIO()
        with pd.ExcelWriter(excel_io, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Metadata Jurnal")
            ws = writer.sheets["Metadata Jurnal"]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for column_cells in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in column_cells[:100])
                ws.column_dimensions[column_cells[0].column_letter].width = min(max(max_len + 2, 14), 45)
        c1.download_button("⬇️ Unduh CSV", csv_bytes, "hasil_jurnal_indonesia.csv",
                           "text/csv", use_container_width=True)
        c2.download_button("⬇️ Unduh Excel", excel_io.getvalue(),
                           "hasil_jurnal_indonesia.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True)

    with tab_detail:
        options = [f"{i+1}. {r['Judul'][:85]}" for i, r in enumerate(records)]
        selected = st.selectbox("Pilih artikel", options)
        idx = options.index(selected)
        record = records[idx]
        st.subheader(record["Judul"] or "Judul tidak tersedia")
        st.write("**Penulis:**", record["Penulis"] or "Tidak tersedia pada metadata")
        st.write("**Nama jurnal:**", record["Nama Jurnal"] or "Tidak tersedia")
        st.write("**Tahun:**", record["Tahun"] or "Tidak tersedia")
        st.write("**Penerbit:**", record["Penerbit"] or "Tidak tersedia")
        st.write("**Afiliasi:**", record["Afiliasi"] or "Tidak tersedia")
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
        **Bagaimana data diperoleh?**

        Aplikasi mengirim permintaan pencarian ke Crossref REST API, menerima metadata
        dalam format JSON, lalu mengubahnya menjadi tabel. Data yang tersedia bergantung
        pada informasi yang disetorkan penerbit ke Crossref.

        **Catatan penting tentang jurnal Indonesia**

        Crossref merupakan sumber metadata publikasi internasional, bukan katalog khusus
        jurnal Indonesia. Karena itu, hasil pencarian tidak otomatis berarti seluruh artikel
        berasal dari Indonesia. Filter afiliasi hanya dapat mengenali kata “Indonesia” jika
        informasi tersebut memang dicantumkan pada metadata. Periksa kembali laman penerbit,
        DOI, dan identitas jurnal sebelum menggunakan artikel sebagai referensi.
        """)
else:
    st.info("Belum ada hasil. Atur pencarian di panel sebelah kiri, lalu tekan **Cari artikel jurnal**.")
    st.markdown("### Contoh kata kunci untuk latihan")
    examples = st.columns(3)
    examples[0].write("💻 **TKJ**\n\nJaringan komputer")
    examples[1].write("🔐 **Keamanan**\n\nKeamanan siber")
    examples[2].write("🧑‍💻 **Sistem**\n\nSistem informasi")

st.markdown("---")
st.markdown(
    '<p class="small-muted">JurnalScope V2 • Proyek pembelajaran X TKJ • '
    'Sumber metadata: Crossref REST API • Verifikasi artikel dilakukan pada laman penerbit.</p>',
    unsafe_allow_html=True
)
