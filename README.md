# JurnalScope V4 — Reliability Fix (Crossref & OAI-PMH)

Pembaruan ini memperbaiki jalur pengambilan metadata manual dan otomatis tanpa menghapus data database.

## Perbaikan Crossref
- Menggunakan endpoint jurnal resmi `/journals/{ISSN}/works` untuk mengambil artikel berdasarkan ISSN.
- Menyediakan fallback ke `/works` dengan filter ISSN jika endpoint jurnal tidak dapat digunakan.
- Menggunakan ISSN normalisasi pada path, serta format `1234-5678` pada filter fallback.
- Menambahkan `mailto` sebagai parameter API jika email kontak diisi.
- Cursor disimpan dengan namespace versi baru agar cursor lama dari pola query sebelumnya tidak tercampur.
- Retry terbatas untuk HTTP 429/5xx dan menampilkan kode status serta ringkasan respons sumber jika tetap gagal.
- Tidak memajukan cursor ketika kedua jalur Crossref gagal.
- Jeda permintaan ditambah agar lebih ramah terhadap layanan publik.

## Perbaikan OAI-PMH
- Memeriksa dukungan `oai_dc` melalui `ListMetadataFormats` sebelum mengambil data.
- Menampilkan format yang tersedia jika repositori tidak menyediakan `oai_dc`.
- Menangani `noRecordsMatch`, error OAI-PMH, XML tidak valid, dan respons HTTP dengan pesan yang lebih jelas.
- Mendukung endpoint HTTP/HTTPS yang diberikan katalog.

## Manual
- Batas artikel manual kini mengikuti pilihan 50 sampai 2.500.
- ISSN/E-ISSN yang akan digunakan ditampilkan sebelum pengambilan.
- Pesan kegagalan menyatakan bahwa data tersimpan tidak dihapus.

## Deploy
Upload seluruh isi ZIP ke root repository Streamlit yang sama dan timpa file lama. Jangan hapus file database atau konfigurasi rahasia. Pastikan `DATABASE_URL` tetap mengarah ke database persisten yang sama.

## Batasan pengujian
Sintaks Python dan struktur ZIP diperiksa secara lokal. Keberhasilan pengambilan tetap bergantung pada ketersediaan API Crossref, endpoint OAI-PMH masing-masing jurnal, validitas ISSN, dan batas akses layanan. Tidak ada aplikasi yang dapat menjamin API pihak ketiga selalu bebas gangguan.


## Patch V4 — Manual Harvest Fix

- Memperbaiki `normalize_issn()` agar aman untuk ISSN bertipe teks, integer, float, `None`, dan nilai kosong/NaN.
- Memperbaiki validasi endpoint OAI-PMH saat nilai database kosong/NaN.
- Memperkuat pembacaan field Crossref agar metadata list maupun string diproses dengan benar.
- Memperkuat penanganan DOI kosong/NaN saat penyimpanan artikel.
- Tidak menghapus atau mereset database dan antrean sinkronisasi yang sudah ada.

Catatan: patch ini memperbaiki bug lokal yang terlihat pada traceback. Ketersediaan Crossref/OAI-PMH tetap bergantung pada server sumber dan jaringan; tidak ada aplikasi yang dapat menjamin server eksternal selalu bebas HTTP 500.
