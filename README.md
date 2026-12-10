# JurnalScope V4 — Multi-Sumber Otomatis (Reliability Fix)

## Perbaikan pengambilan data
- Semua permintaan jaringan katalog/metadata memakai timeout dan retry untuk gangguan sementara (429, 5xx, dan masalah koneksi).
- Sinkronisasi GARUDA tidak memajukan nomor halaman jika halaman gagal, diblokir, atau tidak dapat diparse menjadi data jurnal.
- OpenAlex menggunakan paginasi 100 hasil per halaman; ini menghindari kegagalan cursor tanpa API key. Paginasi dasar dibatasi 10.000 hasil oleh OpenAlex.
- ISSN disimpan ternormalisasi di database, tetapi diformat kembali menjadi `NNNN-NNNN` saat dikirim ke Crossref. Ini penting karena filter ISSN Crossref mensyaratkan format bertanda hubung.
- Cursor Crossref disimpan per ISSN/E-ISSN, sehingga batch berikutnya melanjutkan hasil sebelumnya, bukan mengulang halaman pertama terus-menerus.
- Ada tombol pengambilan metadata otomatis dari semua jurnal katalog yang memiliki ISSN/E-ISSN, dalam batch kecil yang dapat dilanjutkan.
- Pengambilan OAI-PMH memvalidasi XML dan menggunakan retry.

## Katalog otomatis
- GARUDA: direktori jurnal publik, sekitar 30 ribu entri jurnal/konferensi saat diperiksa; proses impor bertahap.
- OpenAlex: sumber bertipe `journal` dengan `country_code:ID`, impor bertahap.
- Data dicocokkan berdasarkan ISSN/E-ISSN untuk mengurangi duplikasi.

## Batasan dan transparansi
Tidak ada satu direktori publik yang menjamin daftar lengkap seluruh jurnal Indonesia. GARUDA dan OpenAlex saling melengkapi, tetapi cakupannya tidak identik. SINTA, Indonesia OneSearch, DOAJ, ISSN Portal, dan Google Scholar tidak diklaim sudah terhubung otomatis pada build ini. Konektor hanya boleh ditambahkan jika tersedia API/akses publik yang sesuai.

Metadata artikel Crossref hanya tersedia jika jurnal memiliki ISSN/E-ISSN yang terdaftar di Crossref. Jurnal tanpa ISSN, tanpa metadata Crossref, atau hanya menyediakan OAI-PMH memerlukan jalur pengambilan yang sesuai; tidak ada jaminan semua jurnal memiliki artikel Crossref.

## Deploy
1. Ekstrak ZIP.
2. Upload seluruh isi ZIP ke root repository GitHub yang digunakan Streamlit.
3. Tunggu aplikasi restart.
4. Tab **Daftar jurnal** → **Sinkronkan / lanjutkan semua katalog** untuk mengimpor katalog.
5. Tab **Ambil metadata** → **Ambil metadata otomatis dari katalog** untuk memproses artikel Crossref bertahap.
6. Untuk OAI-PMH, gunakan endpoint OAI resmi jurnal bila tersedia.

## Penyimpanan
Untuk data permanen di Streamlit Cloud gunakan PostgreSQL melalui secret `DATABASE_URL`. SQLite lokal dapat hilang ketika instance hosting dibuat ulang.

## Pemeriksaan yang dilakukan pada paket ini
- Sintaks seluruh `app.py` berhasil dikompilasi.
- Uji helper normalisasi dan format ISSN Crossref berhasil.
- Uji parser GARUDA dengan fixture HTML yang meniru struktur kartu jurnal berhasil.
- Belum dilakukan uji end-to-end dari dalam akun Streamlit/GitHub pengguna; karena itu konektivitas, pembatasan provider, dan konfigurasi database hosting tetap perlu diverifikasi saat deploy.
