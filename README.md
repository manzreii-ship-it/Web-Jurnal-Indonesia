# JurnalScope V6 Modular (antarmuka masih berlabel V5)

Aplikasi Streamlit untuk pencarian dan pengumpulan metadata artikel/jurnal Indonesia.

## Struktur
- `app.py`: antarmuka Streamlit.
- `config.py`: satu SQLAlchemy engine, HTTP session, retry, dan inisialisasi skema.
- `modules/database.py`: normalisasi, penyimpanan, riwayat, dan query database.
- `modules/search_articles.py`: pencarian OpenAlex dan penyaringan duplikasi.
- `modules/deduplication.py`: kunci deduplikasi lintas sumber.
- `modules/catalog.py`: sinkronisasi katalog dan batch Crossref.
- `scripts/auto_sync.py`: sinkronisasi terjadwal Crossref dan OpenAlex untuk sumber jurnal Indonesia yang terdaftar.
- `scrapers/`: konektor GARUDA, OpenAlex, Crossref, dan OAI-PMH.

## Jalankan lokal
1. `python -m pip install -r requirements.txt`
2. Set environment `DATABASE_URL` ke PostgreSQL/Neon. Untuk uji lokal, SQLite dapat digunakan.
3. `streamlit run app.py`

## Deploy GitHub/Streamlit Community Cloud
**Penting:** upload isi folder ini ke root repository, sehingga `app.py`, `config.py`, `modules/`, `scrapers/`, dan `requirements.txt` berada sejajar di root. Jangan mengunggah folder induk sehingga aplikasi tertanam satu tingkat lebih dalam.
Tambahkan `DATABASE_URL` di Streamlit App → Settings → Secrets. Jangan menaruh kredensial di GitHub.

## Optimasi V6
- Crossref mengambil hingga 1.000 record per halaman cursor (batch aktual dibatasi sesuai pengaturan proses).
- OpenAlex mengambil metadata artikel per sumber jurnal Indonesia dengan checkpoint halaman tersendiri.
- Artikel disimpan melalui bulk upsert PostgreSQL; DOI dinormalisasi dan duplikat dalam satu batch digabung.
- Checkpoint ditulis secara atomik dan GitHub Actions mempertahankan koneksi yang memegang advisory lock sampai pekerjaan selesai.

## Keamanan data
- Aplikasi tidak menjalankan `DROP TABLE`, `TRUNCATE`, atau reset database saat startup.
- `init_db()` hanya membuat tabel yang belum ada; migrasi menambah kolom yang belum ada.
- Jangan menekan tombol reset antrean kecuali memang ingin mengulang proses panen; tombol tersebut tidak menghapus artikel.
- Buat backup Neon sebelum deployment besar.

## Sinkronisasi otomatis GitHub Actions
Workflow menjalankan `python scripts/auto_sync.py`. Script menambahkan root repository ke `sys.path` sebelum mengimpor `config` dan `modules`, sehingga impor tetap berfungsi saat dijalankan dari folder `scripts/`.

## Pemeriksaan
Semua file Python harus lolos `python -m compileall .`. Tes koneksi Neon dan tes HTTP ke penyedia metadata harus dilakukan di lingkungan deployment karena memerlukan kredensial/jaringan eksternal.

## Batasan
Tidak ada cara menjamin bebas bug di semua kondisi runtime. Cakupan data bergantung pada ketersediaan API/katalog publik, ISSN valid, kebijakan rate-limit, dan endpoint OAI-PMH masing-masing jurnal.
