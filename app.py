import io
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import pandas as pd
import requests
from bs4 import BeautifulSoup
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

st.set_page_config(page_title="JurnalScope V12 Live Database", page_icon="📚", layout="wide")

st.markdown("""
<style>
:root { color-scheme: light; }
.stApp, [data-testid="stAppViewContainer"] {background:#f4f7fb;color:#172b4d;}
.block-container {max-width:1200px;padding-top:1.5rem;}
.hero {padding:1.4rem 1.6rem;border-radius:18px;background:linear-gradient(120deg,#102a43,#087e8b);color:#ffffff !important;margin-bottom:1rem;}
.hero h1, .hero p {color:#ffffff !important;opacity:1 !important;}
.hero h1 {margin:0;}
.hero p {margin:.35rem 0 0;color:#e4f4f5 !important;}
.card {background:#ffffff;border:1px solid #e4eaf1;border-radius:14px;padding:1rem;}
.small, [data-testid="stCaptionContainer"] {color:#52677d !important;opacity:1 !important;}
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"], label,
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] {color:#172b4d !important;opacity:1 !important;}
input, textarea, [data-baseweb="select"] {color:#172b4d !important;}
[data-testid="stDataFrame"] {background:#ffffff !important;}
[data-testid="stDataFrame"] * {color:#24364b;}
button[kind="primary"] {background:#c83e55 !important;border-color:#c83e55 !important;}
/* Keep form controls readable on mobile browsers that apply dark-mode styling. */
input, textarea, select,
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] > div,
[data-testid="stNumberInput"] [data-baseweb="input"] > div,
[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    color:#172b4d !important;
    background-color:#ffffff !important;
    -webkit-text-fill-color:#172b4d !important;
    color-scheme:light !important;
}
[data-baseweb="select"] *,
[data-baseweb="input"] *,
[data-baseweb="textarea"] * { color:#172b4d !important; }
[data-baseweb="input"] > div,
[data-baseweb="textarea"] > div,
[data-baseweb="select"] > div,
[data-testid="stNumberInput"] [data-baseweb="input"] > div,
[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    background:#ffffff !important;
    border-color:#cbd5e1 !important;
}
[data-baseweb="popover"] [role="option"] { color:#172b4d !important; background:#ffffff !important; }
[data-baseweb="popover"] [role="option"]:hover { background:#e8eef6 !important; }
@media (max-width: 768px) {
    .block-container {padding-left:1rem !important;padding-right:1rem !important;padding-top:1rem !important;}
    div[data-testid="stHorizontalBlock"] {flex-wrap:wrap !important;gap:.65rem !important;}
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {
        flex:1 1 100% !important;width:100% !important;min-width:100% !important;
    }
    .hero {padding:1.1rem !important;}
    .hero h1 {font-size:1.55rem !important;}
    [data-testid="stMetric"] {padding:.25rem 0 !important;}
    button {white-space:normal !important;}
}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="hero"><h1>📚 JurnalScope V12 Live Database Dashboard</h1><p>Database metadata jurnal Indonesia · pencarian, kurasi sumber, dan ekspor</p></div>', unsafe_allow_html=True)

from config import engine, get_with_retry, init_db, migrate_journal_sources, SESSION
# Explicit imports: each UI feature is bound to its owning module.
from modules.database import (
    normalize_doi, normalize_issn, format_crossref_issn,
    save_search_history, query_df, get_sync_state, set_sync_state,
)
from modules.search_articles import search_indonesian_articles
from modules.catalog import sync_catalog_batch, harvest_catalog_crossref_batch
from scrapers.crossref import crossref_records
from scrapers.oai_pmh import oai_records

init_db()
migrate_journal_sources()


@st.fragment(run_every="5s")
def render_live_metrics():
    """Refresh only the database counters; do not rerun the whole Streamlit page."""
    try:
        with engine.connect() as conn:
            # Read the live database on every fragment tick. These counters are
            # independent of the search form/session state.
            total = conn.execute(text("SELECT COUNT(*) FROM articles")).scalar() or 0
            sources_total = conn.execute(text("SELECT COUNT(*) FROM journal_sources")).scalar() or 0
            article_updated = conn.execute(text(
                "SELECT MAX(indexed_at) FROM articles"
            )).scalar()
            journal_updated = conn.execute(text(
                "SELECT MAX(updated_at) FROM journal_sources"
            )).scalar()
            state_rows = conn.execute(text("""
                SELECT state_key, state_value FROM sync_state
                WHERE state_key IN (
                    'continuous_worker_status','continuous_worker_heartbeat',
                    'auto_sync_last_status','auto_sync_last_started',
                    'auto_sync_last_run'
                )
            """)).fetchall()
        live_state = {row[0]: row[1] for row in state_rows}
        m1, m2, m3 = st.columns(3)
        m1.metric("Artikel tersimpan", f"{total:,}")
        m2.metric("Jurnal terindeks lokal", f"{sources_total:,}")
        m3.metric("Database", "PostgreSQL" if engine.dialect.name == "postgresql" else "SQLite lokal")
        worker = live_state.get("continuous_worker_status", "Worker eksternal / GitHub Actions")
        heartbeat = live_state.get("continuous_worker_heartbeat")
        sync_status = live_state.get("auto_sync_last_status", "BELUM PERNAH DIJALANKAN")
        sync_started = live_state.get("auto_sync_last_started")
        st.caption(
            f"📡 Statistik dibaca langsung dari database setiap 5 detik · "
            f"Worker: **{worker}**"
            + (f" · heartbeat: {heartbeat}" if heartbeat else "")
            + f" · Auto-sync: **{sync_status}**"
            + (f" · mulai: {sync_started}" if sync_started else "")
        )
        st.caption(
            f"Perubahan data terakhir — artikel: {article_updated or 'belum ada'} · "
            f"katalog jurnal: {journal_updated or 'belum ada'}"
        )
    except Exception as exc:
        st.warning(f"Statistik belum dapat diperbarui: {exc}")


@st.fragment(run_every="2s")
def render_live_sync_status():
    """Show actual provider execution states, not missing keys as fake data status."""
    try:
        keys = (
            "auto_sync_last_status", "auto_sync_last_run", "auto_sync_last_started",
            "catalog_auto_status", "catalog_auto_last_finished",
            "crossref_auto_status", "crossref_auto_last_run", "crossref_auto_last_finished",
            "openalex_auto_status", "openalex_auto_last_run", "openalex_auto_last_finished",
        )
        params = {f"k{i}": key for i, key in enumerate(keys)}
        placeholders = ",".join(f":k{i}" for i in range(len(keys)))
        with engine.connect() as conn:
            rows = conn.execute(text(
                f"SELECT state_key,state_value,updated_at FROM sync_state WHERE state_key IN ({placeholders})"
            ), params).fetchall()
            source_counts = conn.execute(text("""
                SELECT
                    COALESCE(SUM(CASE WHEN lower(COALESCE(source,'')) LIKE '%crossref%' THEN 1 ELSE 0 END),0),
                    COALESCE(SUM(CASE WHEN lower(COALESCE(source,'')) LIKE '%openalex%' THEN 1 ELSE 0 END),0)
                FROM articles
            """)).first()
        state = {row[0]: (row[1], row[2]) for row in rows}
        counts = {"crossref": int(source_counts[0] or 0), "openalex": int(source_counts[1] or 0)}

        def provider_label(name, count):
            status = state.get(f"{name}_auto_status", (None, None))[0]
            last = state.get(f"{name}_auto_last_finished", (None, None))[0] or state.get(f"{name}_auto_last_run", (None, None))[0]
            if not status:
                label = "BELUM PERNAH DIJALANKAN"
            elif status == "RUNNING":
                label = "SEDANG BERJALAN"
            elif status == "ERROR":
                label = "GAGAL"
            elif status == "PARTIAL":
                label = "SEBAGIAN BERHASIL"
            else:
                label = "BERHASIL"
            stamp = f" · terakhir: {last}" if last else ""
            return f"**{label}** · {count:,} artikel tersimpan{stamp}"

        auto_status = state.get("auto_sync_last_status", (None, None))[0] or "BELUM PERNAH DIJALANKAN"
        auto_run = state.get("auto_sync_last_started", (None, None))[0]
        icon = "🟢" if auto_status == "OK" else ("🟡" if auto_status == "PARTIAL" else ("🔴" if auto_status == "ERROR" else "⚪"))
        st.caption(f"{icon} Live · Auto Sync: **{auto_status}**" + (f" · terakhir mulai: {auto_run}" if auto_run else ""))
        c1, c2, c3 = st.columns(3)
        c1.caption("Katalog jurnal: " + str(state.get("catalog_auto_status", ("BELUM PERNAH DIJALANKAN", None))[0] or "BELUM PERNAH DIJALANKAN"))
        c2.caption("Crossref: " + provider_label("crossref", counts.get("crossref", 0)))
        c3.caption("OpenAlex: " + provider_label("openalex", counts.get("openalex", 0)))
        st.caption("Status diperiksa otomatis setiap 2 detik. Jumlah dihitung dari kolom source PostgreSQL; satu artikel dapat mencantumkan lebih dari satu sumber sehingga hitungan sumber tidak selalu dapat dijumlahkan menjadi total artikel unik.")
    except Exception as exc:
        st.caption(f"Status sinkronisasi sementara tidak tersedia: {exc}")


render_live_metrics()
render_live_sync_status()

tab_search, tab_sources, tab_ingest, tab_stats, tab_history, tab_about = st.tabs(["🔎 Cari & Unduh", "📚 Katalog (otomatis)", "⚙️ Pengaturan lanjutan", "📊 Statistik", "🕘 Riwayat", "ℹ️ Tentang"])

with tab_search:
    st.subheader("Cari & Unduh Jurnal Indonesia")
    st.caption("Cari langsung di indeks publik jurnal Indonesia. Artikel yang sudah terindeks lokal otomatis disaring agar hasil baru tidak berulang.")
    c1, c2, c3 = st.columns([2, 1, 1])
    keyword = c1.text_input("Kata kunci artikel", placeholder="Contoh: teknologi pendidikan, kesehatan, jaringan komputer", key="search_keyword")
    year_min = c2.number_input("Dari tahun", min_value=1900, max_value=2100, value=2015, key="search_year_min")
    year_max = c3.number_input("Sampai tahun", min_value=1900, max_value=2100, value=2026, key="search_year_max")
    limit = st.selectbox("Maksimal hasil", [25, 50, 100, 200], index=1, key="search_limit")

    if year_min > year_max:
        st.warning("Tahun awal tidak boleh lebih besar dari tahun akhir.")
    elif st.button("🔎 Cari artikel Indonesia", type="primary", disabled=year_min > year_max, key="search_submit"):
        try:
            with st.spinner("Mencari artikel baru dan menyaring duplikat database..."):
                found = search_indonesian_articles(keyword, int(year_min), int(year_max), int(limit), api_page_start=1)
            st.session_state["results"] = found
            st.session_state["search_page"] = 1
            st.session_state["search_has_more"] = bool(found.attrs.get("has_more", False))
            st.session_state["search_seen_keys"] = set(found.attrs.get("dedupe_keys", []))
            st.session_state["search_next_api_page"] = int(found.attrs.get("next_api_page", 1))
            st.session_state["search_page_cache"] = {1: found}
            st.session_state["search_params"] = {"keyword": keyword, "year_min": int(year_min), "year_max": int(year_max), "limit": int(limit)}
            save_search_history(keyword, year_min, year_max, limit, len(found))
            st.success(f"Selesai. {len(found):,} artikel baru ditemukan pada halaman 1.")
        except Exception as exc:
            st.error(f"Pencarian gagal: {exc}")
            st.info("Coba lagi beberapa saat. Data yang sudah tersimpan tidak dihapus.")

    if "results" in st.session_state:
        df = st.session_state["results"]
        current_page = int(st.session_state.get("search_page", 1))
        st.caption(f"Halaman {current_page} · {len(df):,} hasil baru · duplikat DOI/judul-tahun-jurnal disaring")
        show_cols = [c for c in ["title", "authors", "year", "journal", "issn", "publisher", "doi", "pdf_url", "article_url", "source"] if c in df.columns]
        st.dataframe(df[show_cols], use_container_width=True, hide_index=True)
        if not df.empty:
            csv_df = df.drop(columns=["_openalex_id"], errors="ignore").copy()
            st.download_button("⬇️ Unduh hasil CSV", csv_df.to_csv(index=False).encode("utf-8-sig"), f"jurnalscope_hasil_halaman_{current_page}.csv", "text/csv")
            xbuf = io.BytesIO()
            with pd.ExcelWriter(xbuf, engine="openpyxl") as writer:
                csv_df.to_excel(writer, index=False, sheet_name="Artikel Indonesia")
            st.download_button("⬇️ Unduh hasil Excel", xbuf.getvalue(), f"jurnalscope_hasil_halaman_{current_page}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            pdf_rows = df[df.get("pdf_url", pd.Series(dtype=str)).fillna("").astype(str).str.startswith("http")] if "pdf_url" in df.columns else pd.DataFrame()
            if not pdf_rows.empty:
                st.markdown("**PDF akses terbuka yang tersedia:**")
                for row in pdf_rows.head(30).itertuples():
                    st.markdown(f"- [{str(row.title)[:140]}]({row.pdf_url})")
            st.caption("PDF hanya ditautkan jika tersedia secara akses terbuka.")

        # Navigation is anchored at the bottom-right of the results.
        left_spacer, prev_col, next_col = st.columns([4, 1, 1])
        if prev_col.button("⬅️ Previous", key="search_previous_page", use_container_width=True, disabled=current_page <= 1):
            previous_page = current_page - 1
            st.session_state["results"] = st.session_state["search_page_cache"][previous_page]
            st.session_state["search_page"] = previous_page
            st.rerun()
        if next_col.button("➡️ Next", key="search_next_page", use_container_width=True, disabled=not st.session_state.get("search_has_more", False)):
            try:
                params = st.session_state.get("search_params", {})
                next_page = current_page + 1
                with st.spinner(f"Mengambil halaman {next_page}; duplikat disaring..."):
                    next_found = search_indonesian_articles(params.get("keyword", ""), params.get("year_min", 2015), params.get("year_max", 2026), params.get("limit", 50), api_page_start=st.session_state.get("search_next_api_page", 1), exclude_keys=st.session_state.get("search_seen_keys", set()))
                st.session_state["results"] = next_found
                st.session_state["search_page"] = next_page
                st.session_state["search_has_more"] = bool(next_found.attrs.get("has_more", False))
                st.session_state["search_seen_keys"] = set(next_found.attrs.get("dedupe_keys", st.session_state.get("search_seen_keys", set())))
                st.session_state["search_next_api_page"] = int(next_found.attrs.get("next_api_page", st.session_state.get("search_next_api_page", 1)))
                st.session_state.setdefault("search_page_cache", {})[next_page] = next_found
                st.rerun()
            except Exception as exc:
                st.error(f"Gagal mengambil halaman berikutnya: {exc}")
                st.info("Halaman sekarang tetap tersimpan. Coba Next lagi setelah koneksi pulih.")

with tab_sources:
    st.subheader("Katalog jurnal Indonesia")
    st.success("Katalog dikumpulkan otomatis dari beberapa direktori/indeks publik. Tidak perlu memasukkan jurnal satu per satu.")
    st.markdown("**Konektor katalog aktif:** GARUDA dan OpenAlex (jurnal dengan negara sumber Indonesia). Data yang cocok berdasarkan ISSN digabung agar tidak menumpuk duplikat.")
    with st.expander("⚙️ Sinkronisasi katalog otomatis", expanded=True):
        st.caption("Sinkronisasi berjalan bertahap untuk menghindari timeout hosting. Kamu tidak perlu memilih jurnal atau mengisi ISSN; cukup jalankan batch berikutnya sampai katalog selesai.")
        batch_size = st.selectbox("Ukuran batch otomatis", [3, 5, 10], index=1)
        oa_mailto = st.text_input("Email kontak OpenAlex (opsional)", placeholder="email-kontak@example.com")
        st.caption("Posisi sinkronisasi disimpan otomatis di database. Setiap klik melanjutkan dari posisi terakhir.")
        if st.button("🌐 Sinkronkan / lanjutkan semua katalog", type="primary"):
            try:
                progress = st.progress(0, text="Mengambil katalog GARUDA dan OpenAlex...")
                result = sync_catalog_batch(1, int(batch_size), 3, oa_mailto.strip())
                progress.progress(100, text="Batch sinkronisasi selesai")
                ga, gu, gs = result["garuda"]
                oa, ou, oscan, more = result["openalex"]
                st.success(f"GARUDA: {gs:,} dibaca, {ga:,} baru, {gu:,} diperbarui. OpenAlex: {oscan:,} dibaca, {oa:,} baru, {ou:,} digabung/diperbarui.")
                st.info(f"Posisi GARUDA berikutnya tersimpan otomatis (halaman {result['next_garuda_page']}). OpenAlex masih memiliki batch lanjutan: {'Ya' if more else 'Tidak/selesai'}. Tekan tombol sinkronisasi lagi untuk melanjutkan; tidak perlu memilih jurnal atau halaman.")
                if get_sync_state("openalex_sources_status", "") == "NEEDS_API_KEY_FOR_DEEP_PAGING":
                    st.warning("OpenAlex mencapai batas paginasi dasar 10.000 hasil. Data yang sudah diambil tersimpan; hasil di luar batas ini belum diambil pada versi ini.")
                st.rerun()
            except Exception as e:
                st.error(f"Sinkronisasi katalog gagal dan posisi tidak sengaja dilompati: {e}")
                st.info("Coba lagi beberapa saat kemudian. Jika GARUDA mengubah struktur halaman atau membatasi akses, aplikasi akan menampilkan sumber kegagalannya alih-alih menganggap sinkronisasi berhasil.")
    st.info("Sumber lain seperti SINTA, Indonesia OneSearch, DOAJ, ISSN Portal, dan Google Scholar tidak semuanya menyediakan API katalog publik yang dapat dipanen massal secara bebas. Aplikasi tidak akan mengaku sudah mengimpor sumber tersebut bila belum ada konektor resmi/akses yang sesuai.")
    src = query_df("SELECT id,journal_title,issn,eissn,publisher,subject,oai_endpoint,journal_url,garuda_id,openalex_id,catalog_source,country_note FROM journal_sources ORDER BY journal_title")
    st.metric("Total jurnal terdaftar", f"{len(src):,}")
    st.dataframe(src, use_container_width=True, hide_index=True)
    if not src.empty:
        st.download_button("Unduh katalog jurnal CSV", src.to_csv(index=False).encode("utf-8-sig"),
                           "katalog_jurnal_indonesia.csv", "text/csv")

with tab_ingest:
    st.subheader("Pengambilan metadata otomatis")
    st.caption("Tidak perlu memilih jurnal satu per satu. Sistem mengambil metadata Crossref dari jurnal katalog yang memiliki ISSN/E-ISSN, memakai batch hingga 1.000 artikel dan posisi lanjut tersimpan.")
    auto_limit = st.selectbox("Jumlah jurnal per batch", [1, 2, 3, 5, 10], index=3, key="auto_journal_limit")
    auto_records = st.selectbox("Batas artikel per jurnal per batch", [100, 250, 500, 1000], index=2, key="auto_records_limit")
    auto_mailto = st.text_input("Email kontak Crossref (opsional)", key="auto_crossref_mailto", placeholder="email-kontak@example.com")
    if st.button("🚀 Ambil metadata otomatis dari katalog", type="primary"):
        try:
            with st.spinner("Mengambil metadata dari Crossref..."):
                result = harvest_catalog_crossref_batch(int(auto_limit), int(auto_records), auto_mailto.strip())
            if result["done"]:
                st.success("Semua jurnal katalog yang memiliki ISSN/E-ISSN sudah mencapai akhir antrean Crossref.")
            else:
                st.success(f"Batch selesai: {result['journals']} jurnal diproses, {result['records']:,} metadata diproses. Tekan lagi untuk melanjutkan batch berikutnya.")
                if result.get("errors"):
                    st.warning("Sebagian sumber gagal dan tidak dilewati: " + " | ".join(result["errors"]))
                if result.get("time_limited"):
                    st.info("Batch dihentikan aman karena batas waktu. Klik lagi untuk melanjutkan dari jurnal terakhir yang berhasil.")
            st.rerun()
        except Exception as e:
            st.error(f"Pengambilan otomatis gagal: {e}")
            st.info("Posisi jurnal yang gagal tidak dimajukan. Periksa koneksi/ISSN lalu coba lagi; data yang sudah tersimpan tidak dihapus.")
    if st.button("↻ Reset antrean otomatis (mulai dari awal)", key="reset_auto_crossref"):
        set_sync_state("crossref_auto_last_journal_id", "0")
        set_sync_state("crossref_auto_status", "RUNNING")
        st.success("Antrean otomatis direset. DOI duplikat tetap diperbarui, bukan digandakan.")
    st.divider()
    st.subheader("Pengambilan manual / OAI-PMH")
    sources = query_df("SELECT id,journal_title,issn,eissn,oai_endpoint FROM journal_sources ORDER BY journal_title")
    if sources.empty:
        st.info("Tambahkan jurnal terlebih dahulu pada tab Daftar jurnal.")
    else:
        labels = {f"{r.journal_title} (ID {r.id})": int(r.id) for r in sources.itertuples()}
        selected = st.selectbox("Pilih jurnal", list(labels.keys()))
        chosen = sources[sources["id"] == labels[selected]].iloc[0]
        max_records = st.select_slider("Batas artikel per proses", options=[50,100,250,500,1000,1500,2000,2500], value=500)
        mailto = st.text_input("Email untuk identifikasi Crossref (opsional)", placeholder="email-kontak@example.com")
        crossref_issns = []
        for candidate in (chosen.get("issn"), chosen.get("eissn")):
            normalized = normalize_issn(candidate or "")
            if normalized and normalized not in crossref_issns:
                try:
                    format_crossref_issn(normalized)
                except ValueError:
                    continue
                crossref_issns.append(normalized)
        if crossref_issns:
            st.caption("ISSN yang akan dicoba: " + ", ".join(format_crossref_issn(x) for x in crossref_issns))
        else:
            st.warning("ISSN/E-ISSN jurnal ini kosong atau checksum-nya tidak valid. Periksa data katalog sebelum mengambil dari Crossref.")
        run_crossref = st.button("Ambil dari Crossref", disabled=not bool(crossref_issns))
        run_oai = st.button("Ambil dari OAI-PMH", disabled=not bool(chosen["oai_endpoint"]))
        if run_crossref:
            try:
                with st.spinner("Mengambil metadata Crossref..."):
                    n = 0
                    per_issn_limit = max(1, int(max_records) // max(1, len(crossref_issns)))
                    for one_issn in crossref_issns:
                        n += crossref_records(one_issn, per_issn_limit, mailto.strip())
                st.success(f"Selesai. {n:,} rekaman diproses dari {len(crossref_issns)} ISSN (rekaman tanpa DOI memakai kunci deduplikasi lokal).")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal mengambil Crossref: {e}")
                st.info("Data yang sudah tersimpan tetap aman. Periksa ISSN/E-ISSN atau coba lagi nanti jika Crossref sedang mengalami gangguan.")
        if run_oai:
            try:
                with st.spinner("Mengambil metadata OAI-PMH..."):
                    n = oai_records(chosen["oai_endpoint"], int(max_records))
                st.success(f"Selesai. {n:,} rekaman diproses.")
                st.rerun()
            except Exception as e:
                st.error(f"Gagal mengambil OAI-PMH: {e}")


with tab_stats:
    st.subheader("Statistik Database JurnalScope")
    with engine.connect() as conn:
        article_count = conn.execute(text("SELECT COUNT(*) FROM articles")).scalar() or 0
        journal_count = conn.execute(text("SELECT COUNT(*) FROM journal_sources")).scalar() or 0
        doi_count = conn.execute(text("SELECT COUNT(*) FROM articles WHERE doi IS NOT NULL AND doi NOT LIKE 'no-doi:%' AND trim(doi)<>''")).scalar() or 0
        abstract_count = conn.execute(text("SELECT COUNT(*) FROM articles WHERE abstract IS NOT NULL AND trim(abstract)<>''")).scalar() or 0
    sm1, sm2, sm3, sm4 = st.columns(4)
    sm1.metric("Total artikel", f"{article_count:,}")
    sm2.metric("Jurnal terdaftar", f"{journal_count:,}")
    sm3.metric("Artikel dengan DOI", f"{doi_count:,}")
    sm4.metric("Artikel dengan abstrak", f"{abstract_count:,}")
    st.markdown("#### Artikel per tahun")
    # PostgreSQL folds unquoted aliases to lowercase ("Tahun" -> "tahun").
    # Resolve the column case-insensitively so the chart works on both
    # PostgreSQL/Neon and SQLite deployments.
    by_year = query_df('SELECT publication_year AS "Tahun", COUNT(*) AS "Artikel" FROM articles WHERE publication_year IS NOT NULL GROUP BY publication_year ORDER BY publication_year DESC LIMIT 30')
    if not by_year.empty:
        year_column = next((col for col in by_year.columns if str(col).strip().lower() == "tahun"), None)
        if year_column is not None:
            by_year[year_column] = pd.to_numeric(by_year[year_column], errors="coerce")
            by_year = by_year.dropna(subset=[year_column]).sort_values(year_column)
            if not by_year.empty:
                st.bar_chart(by_year.set_index(year_column))
            else:
                st.info("Belum ada data tahun publikasi yang valid.")
        else:
            st.info("Data tahun publikasi tersedia, tetapi kolom tahun tidak dikenali. Data artikel tetap tersimpan.")
    else:
        st.info("Belum ada data tahun publikasi.")
    st.markdown("#### Artikel berdasarkan sumber")
    by_source = query_df("SELECT COALESCE(NULLIF(source,''),'Tidak diketahui') AS Sumber, COUNT(*) AS Artikel FROM articles GROUP BY source ORDER BY COUNT(*) DESC")
    if not by_source.empty:
        st.dataframe(by_source, use_container_width=True, hide_index=True)
    st.markdown("#### Jurnal dengan artikel terbanyak")
    top_journals = query_df("SELECT COALESCE(NULLIF(journal,''),'Tidak diketahui') AS Jurnal, COUNT(*) AS Artikel FROM articles GROUP BY journal ORDER BY COUNT(*) DESC LIMIT 15")
    if not top_journals.empty:
        st.dataframe(top_journals, use_container_width=True, hide_index=True)

with tab_history:
    st.subheader("Riwayat Pencarian")
    st.caption("Riwayat disimpan di database agar tetap tersedia setelah aplikasi dimulai ulang.")
    history = query_df("SELECT id,keyword,year_min,year_max,result_limit,result_count,searched_at FROM search_history ORDER BY id DESC LIMIT 100")
    if history.empty:
        st.info("Belum ada riwayat pencarian. Lakukan pencarian di tab Cari & Unduh.")
    else:
        st.dataframe(history.drop(columns=["id"]), use_container_width=True, hide_index=True)
        st.markdown("#### Cari ulang dari riwayat")
        for row in history.itertuples(index=False):
            label = f"{row.keyword or '(tanpa kata kunci)'} · {row.year_min}–{row.year_max} · {row.searched_at}"
            if st.button("🔁 Cari ulang: " + label, key=f"history_rerun_{row.id}"):
                try:
                    with st.spinner("Menjalankan ulang pencarian dan menyaring artikel yang sudah tersimpan..."):
                        found = search_indonesian_articles(row.keyword or "", int(row.year_min), int(row.year_max), int(row.result_limit), api_page_start=1)
                    st.session_state["results"] = found
                    st.session_state["search_page"] = 1
                    st.session_state["search_has_more"] = bool(found.attrs.get("has_more", False))
                    st.session_state["search_seen_keys"] = set(found.attrs.get("dedupe_keys", []))
                    st.session_state["search_next_api_page"] = int(found.attrs.get("next_api_page", 1))
                    st.session_state["search_page_cache"] = {1: found}
                    st.session_state["search_params"] = {"keyword": row.keyword or "", "year_min": int(row.year_min), "year_max": int(row.year_max), "limit": int(row.result_limit)}
                    save_search_history(row.keyword or "", row.year_min, row.year_max, row.result_limit, len(found))
                    st.success(f"Pencarian ulang selesai: {len(found):,} artikel baru.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Pencarian ulang gagal: {exc}")
        if st.button("🗑️ Hapus seluruh riwayat pencarian"):
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM search_history"))
            st.success("Riwayat pencarian dihapus. Database artikel dan jurnal tidak berubah.")
            st.rerun()

with tab_about:
    st.subheader("Cakupan dan batasan")
    st.markdown("""
- **Pencarian satu langkah:** tab Cari & Unduh mencari langsung melalui OpenAlex dengan filter sumber jurnal berkode negara Indonesia; pengguna tidak perlu memilih jurnal atau mengisi ISSN. Tautan PDF hanya tersedia untuk artikel yang memang menyediakan lokasi akses terbuka.
- **Katalog jurnal:** sinkronisasi otomatis bertahap dari GARUDA dan OpenAlex (filter country_code Indonesia, type journal); posisi batch disimpan di database dan data dicocokkan berdasarkan ISSN untuk mengurangi duplikasi. Kegagalan HTTP/XML/HTML ditampilkan dan tidak boleh menggeser checkpoint.
- **Crossref:** mengambil metadata artikel berdasarkan ISSN dan E-ISSN jurnal. OpenAlex menjadi sumber penemuan katalog tambahan; metadata artikel OpenAlex belum otomatis dipanen dalam versi ini.
- **OAI-PMH:** mengambil metadata `oai_dc` dari endpoint resmi jurnal yang menyediakannya.
- **Dedupikasi pintar:** DOI menjadi kunci utama; tanpa DOI memakai sidik judul/tahun/jurnal. Pencarian menyaring artikel yang sudah tersimpan agar hasil berikutnya berisi artikel baru.
- **Riwayat pencarian:** kata kunci, rentang tahun, batas hasil, jumlah hasil, dan waktu pencarian disimpan di database.
- **Statistik database:** ringkasan jumlah artikel, jurnal, DOI, distribusi tahun, sumber, dan jurnal teratas.
- **Penyimpanan:** PostgreSQL direkomendasikan untuk deployment. SQLite hanya untuk uji lokal.
- **Keandalan**: permintaan HTTP memakai timeout dan retry untuk gangguan sementara (429/5xx/network); kegagalan sinkronisasi ditampilkan dan checkpoint hanya diperbarui setelah halaman berhasil diproses.
- **Penting:** tidak ada satu direktori publik yang menjamin seluruh jurnal Indonesia. GARUDA dan OpenAlex saling melengkapi tetapi tetap dapat memiliki cakupan berbeda. SINTA, Indonesia OneSearch, DOAJ, ISSN Portal, Google Scholar, dan layanan lain tidak otomatis tercakup tanpa API/izin/endpoint yang sesuai.
- **Target 100 ribu+** adalah target bertahap, bukan jumlah yang otomatis tersedia setelah deploy. Jumlah aktual tergantung katalog ISSN/OAI-PMH, metadata yang tersedia, kuota penyimpanan, dan batas sumber.
    """)
    st.code("DATABASE_URL = postgresql://USER:PASSWORD@HOST:5432/DATABASE", language="text")
    st.caption("Gunakan hanya endpoint publik resmi dan patuhi ketentuan penggunaan serta batas permintaan masing-masing penyedia.")
