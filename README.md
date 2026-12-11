# JurnalScope V5 Modular

V5 dibuat dari JurnalScope_V4_SPEED_FIXED.zip. Antarmuka Streamlit, fitur pencarian, katalog, sinkronisasi, pengambilan metadata manual/otomatis, statistik, riwayat, ekspor, retry HTTP, dan perbaikan V4 dipertahankan.

## Struktur
- `app.py`: entry point dan antarmuka Streamlit.
- `config.py`: konfigurasi koneksi database, HTTP session, inisialisasi dan migrasi skema.
- `modules/database.py`: normalisasi dan operasi penyimpanan, status sinkronisasi, riwayat.
- `modules/search_articles.py`: pencarian artikel OpenAlex.
- `modules/deduplication.py`: kunci deduplikasi dan pemeriksaan artikel.
- `modules/catalog.py`: orkestrasi sinkronisasi katalog dan batch Crossref.
- `scrapers/`: konektor Crossref, OAI-PMH, GARUDA, dan OpenAlex.
- `modules/common.py`: dependensi runtime bersama agar seluruh modul memakai engine dan HTTP session yang sama.

## Menjalankan
`pip install -r requirements.txt` lalu `streamlit run app.py`. Untuk deployment, atur `DATABASE_URL`/Streamlit secret `DATABASE_URL` ke Neon PostgreSQL yang sama. SQLite hanya fallback lokal.

## Penting
Tidak ada proses reset atau penghapusan database. `init_db()` dan migrasi V4 tetap dipanggil. Jangan mengganti `DATABASE_URL` jika ingin memakai database Neon yang sudah digunakan V4. Simpan kredensial hanya di Secrets/environment, jangan commit.

## Catatan modularisasi
Fungsi V4 dipindahkan berdasarkan tanggung jawabnya dengan isi fungsi dipertahankan. `modules/common.py` menjadi lapisan dependensi bersama; file scraper mengimpor engine, session, helper, dan operasi database yang sama, bukan membuat koneksi database masing-masing.
