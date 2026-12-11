# JurnalScope V11 — GitHub Actions Scheduled Harvesting

## Model operasi

Versi ini tidak memakai Render Background Worker berbayar. GitHub Actions menjalankan satu siklus harvesting terjadwal setiap 15 menit, sepanjang workflow terjadwal aktif dan kuota GitHub Actions tersedia. Ini adalah pemrosesan berkala, **bukan proses worker yang hidup terus-menerus**. Jadwal GitHub dapat tertunda dan pekerjaan memiliki batas waktu.

## Persiapan GitHub

1. Push seluruh isi ZIP ini ke branch `main` repository yang digunakan Streamlit.
2. Buka repository GitHub → Settings → Secrets and variables → Actions.
3. Buat repository secret `DATABASE_URL` dengan connection string PostgreSQL/Neon yang sama dengan dashboard. Jangan menaruh kredensial di file atau chat.
4. Opsional: buat `CROSSREF_MAILTO` dan `OPENALEX_MAILTO` jika punya alamat kontak untuk API.
5. Buka tab Actions, pilih `JurnalScope Scheduled Harvesting`, lalu jalankan `Run workflow` sekali untuk tes.
6. Periksa log job. Setelah workflow aktif, cron mencoba berjalan setiap 15 menit.

## Ukuran batch

Setiap siklus dibuat lebih kecil agar lebih mungkin selesai dalam batas 12 menit: penemuan katalog 2 halaman per sumber, Crossref maksimal 10 jurnal per batch, OpenAlex maksimal 5 sumber × 2 halaman, dan OAI-PMH maksimal 5 repositori × 100 record. Checkpoint disimpan di PostgreSQL sehingga siklus berikutnya melanjutkan posisi terakhir.

## Penting tentang biaya dan batas

- GitHub Actions bukan layanan 24/7 tanpa batas. Kuota menit gratis bergantung pada jenis akun/repository dan dapat habis.
- Jadwal `cron` dapat berjalan terlambat; GitHub tidak menjamin tepat pada menit yang ditentukan.
- Jika satu job melewati 12 menit, GitHub menghentikannya. Checkpoint yang sudah tersimpan tetap digunakan untuk melanjutkan.
- Untuk repository private, periksa kuota Actions di pengaturan billing. Jangan mengaktifkan billing berbayar tanpa persetujuan pemilik akun/wali.
- Database tidak dihapus. Jangan menghapus tabel `articles`, `journal_sources`, atau `sync_state`.
- Tidak ada jaminan jumlah artikel bertambah di setiap siklus: API dapat tidak menyediakan data baru, memberi rate limit, atau mengembalikan artikel yang sudah ada.

## Dashboard

Streamlit tetap menjadi dashboard terpisah. Pastikan secret `DATABASE_URL` menunjuk ke database yang sama dengan `DATABASE_URL` di Streamlit. Angka dashboard berubah setelah siklus berhasil menyimpan data dan dashboard membaca ulang statistiknya.
