# JurnalScope V4 — Database Jurnal Indonesia

JurnalScope V4 mengubah aplikasi dari pencarian langsung menjadi katalog metadata jurnal Indonesia yang disimpan ke database.

## Fitur
- Katalog jurnal yang dikurasi (nama jurnal, ISSN, endpoint OAI-PMH).
- Pengambilan metadata Crossref berdasarkan ISSN jurnal.
- Pengambilan metadata OAI-PMH `oai_dc` dari endpoint resmi jurnal.
- Database artikel, deduplikasi DOI, pencarian, filter tahun/nama jurnal.
- Ekspor hasil ke CSV dan Excel.
- Pengambilan bertahap dengan batas per proses.

## Penting tentang target 100.000+
Angka 100.000+ adalah target pengumpulan bertahap, bukan data yang otomatis sudah tersedia. Aplikasi tidak mengklaim seluruh katalog GARUDA sudah diimpor. Kamu perlu memasukkan daftar jurnal Indonesia yang tervalidasi, lalu mengumpulkan metadata dari Crossref dan/atau endpoint OAI-PMH resmi yang disediakan masing-masing jurnal.

Afiliasi penulis Indonesia **tidak** otomatis berarti jurnalnya jurnal Indonesia. V4 menggunakan katalog jurnal yang dikurasi agar cakupan lebih tepat.

## Jalankan lokal
1. Ekstrak ZIP.
2. Pasang Python 3.10+.
3. Jalankan:
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```
4. SQLite lokal akan dibuat otomatis sebagai `jurnalscope_v4.db`.

SQLite lokal cocok untuk percobaan, bukan penyimpanan permanen di hosting Streamlit Community Cloud.

## Deploy dengan database persisten
Untuk deployment, siapkan PostgreSQL yang mengizinkan koneksi dari aplikasi. Tambahkan secret `DATABASE_URL` pada pengaturan Secrets hosting:

```toml
DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE"
```

Jangan menaruh kredensial database di kode atau repository publik. Jangan mengirim secret ke chat.

Setelah deploy, buka tab **Daftar jurnal**, masukkan jurnal yang sudah dipastikan Indonesia beserta ISSN dan/atau endpoint OAI-PMH. Lalu buka **Ambil metadata** dan jalankan satu sumber dalam batch kecil terlebih dahulu.

## Sumber data dan etika penggunaan
- Crossref REST API: https://api.crossref.org/
- Dokumentasi Crossref: https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- GARUDA untuk membantu verifikasi jurnal Indonesia: https://garuda.kemdikbud.go.id/
- OAI-PMH: gunakan endpoint publik resmi yang ditampilkan oleh situs jurnal terkait.

Tidak ada scraper untuk endpoint privat, tidak ada bypass login/CAPTCHA, dan tidak ada klaim bahwa GARUDA menyediakan API bulk publik. Periksa syarat penggunaan setiap sumber dan gunakan jeda permintaan yang wajar.

## Batasan versi ini
- Belum ada impor otomatis massal dari seluruh GARUDA.
- Belum ada crawler background/penjadwalan; tombol ingestion berjalan saat aplikasi aktif.
- Pengambilan OAI-PMH menggunakan metadata format `oai_dc`; beberapa jurnal mungkin memakai format/struktur berbeda.
- Crossref hanya mengembalikan rekaman yang terdaftar pada Crossref untuk ISSN yang diminta.
- Jika proses besar terputus, jalankan kembali; DOI yang sama akan diperbarui/dideduplikasi. Untuk OAI-PMH yang sangat besar, proses dapat perlu diulang karena token belum disimpan permanen.
- Skema DB disiapkan untuk PostgreSQL dan SQLite. Jika hosting memiliki batas waktu proses, jalankan batch lebih kecil.

## Target pengembangan selanjutnya
1. Impor katalog ISSN dari file CSV tervalidasi.
2. Simpan checkpoint/resumption token agar ingestion bisa dilanjutkan otomatis.
3. Worker terjadwal terpisah dari Streamlit.
4. Statistik cakupan per jurnal dan status sumber.
5. Pengayaan metadata dan validasi negara penerbit.
