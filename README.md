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


## JurnalScope V7 – Real-Time Dashboard

- Statistik artikel tersimpan dan jurnal terindeks membaca hitungan langsung dari database setiap 5 detik.
- Status Auto Sync, Crossref, dan OpenAlex diperiksa setiap 2 detik.
- Pembaruan menggunakan `st.fragment`, sehingga hanya komponen dashboard terkait yang dirender ulang, bukan seluruh halaman.
- Memerlukan Streamlit 1.37 atau lebih baru.
- Jumlah statistik mencerminkan baris yang benar-benar tersimpan di PostgreSQL/SQLite, bukan jumlah hasil yang baru ditemukan.


## V8 — High Volume Harvesting

- GitHub Actions otomatis berjalan setiap jam (serta bisa dijalankan manual).
- Crossref memproses hingga 10 jurnal per run, dengan anggaran maksimal 1.000 record per jurnal; batas ini dibagi ke ISSN/eISSN yang tersedia.
- OpenAlex memproses hingga 10 sumber per run dan maksimal 5 halaman × 100 works per sumber.
- OAI-PMH mencoba hingga 10 repositori per run, masing-masing maksimal 100 record per pemanggilan; token resumption disimpan per endpoint.
- Checkpoint tetap digunakan agar proses dapat dilanjutkan. DOI tetap dinormalisasi dan disimpan melalui bulk upsert PostgreSQL.
- Ringkasan Auto Sync mencatat total artikel dan jurnal yang benar-benar ada di database.

**Target operasional, bukan jaminan:** 5.000 artikel baru per hari bergantung pada jumlah metadata yang tersedia, kelengkapan ISSN/endpoint, batas API, rate limit, dan waktu eksekusi. Nilai `saved_or_updated` dapat mencakup upsert terhadap DOI yang sudah ada; pertumbuhan bersih harus diukur dari selisih jumlah baris unik di PostgreSQL. Jalankan pemantauan beberapa hari sebelum menaikkan batas lebih jauh.


## Perbaikan indikator status provider (V8.1)

- Status Crossref dan OpenAlex sekarang ditulis saat mulai, selesai, sebagian berhasil, atau gagal.
- Dashboard membedakan `BELUM PERNAH DIJALANKAN` dari proses yang benar-benar gagal atau sedang berjalan.
- Jumlah artikel per provider dihitung dari metadata `articles.source` yang tersimpan di PostgreSQL, bukan dari teks status.
- Auto Sync memakai status keseluruhan `OK`, `PARTIAL`, atau `ERROR`; kegagalan di dalam daftar hasil provider ikut ditandai sebagai parsial.
- Polling dashboard tetap ringan dan tidak mengubah atau menghapus data artikel.

Catatan: status `BERHASIL` menunjukkan proses job selesai tanpa error yang terdeteksi. Itu bukan jaminan bahwa provider memiliki artikel baru; angka tersimpan menunjukkan metadata yang saat ini mencantumkan provider tersebut. Uji koneksi deployment tetap perlu dilakukan setelah ZIP dipasang.
