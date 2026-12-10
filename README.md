# JurnalScope V4 — Indonesia

Aplikasi Streamlit untuk mengelola katalog jurnal Indonesia dan metadata artikelnya.

## Fitur V4
- Katalog jurnal dapat diimpor bertahap dari direktori publik GARUDA.
- Metadata katalog: nama jurnal, ISSN, E-ISSN, penerbit, subjek, tautan profil GARUDA.
- Impor dapat dilanjutkan dengan memilih nomor halaman berikutnya.
- Deduplikasi berdasarkan ID GARUDA, dengan pencocokan nama + ISSN sebagai fallback.
- Pencarian artikel lokal dan ekspor CSV/Excel.
- Pengambilan metadata artikel dari Crossref berdasarkan ISSN/E-ISSN.
- Pengambilan metadata OAI-PMH dari endpoint HTTPS yang dimasukkan pengguna.
- Mendukung SQLite untuk uji coba dan PostgreSQL melalui `DATABASE_URL` untuk deployment.
- Tema Light dan tabel Streamlit tanpa parameter `theme` yang tidak didukung.

## Menjalankan lokal
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deployment
Atur `DATABASE_URL` di Secrets hosting untuk database PostgreSQL permanen. Jika tidak diatur, aplikasi memakai SQLite lokal yang pada layanan hosting tertentu dapat hilang saat container dibangun ulang.

## Mengimpor katalog jurnal
1. Buka tab **Daftar jurnal**.
2. Pada panel **Impor katalog jurnal dari GARUDA**, mulai dari halaman 1.
3. Pilih 5 atau 10 halaman per proses untuk impor bertahap.
4. Klik **Impor jurnal dari GARUDA**.
5. Catat nomor halaman lanjutan yang ditampilkan, lalu ulangi proses dari halaman tersebut.

Direktori GARUDA saat diperiksa menyediakan sekitar 30 ribu entri jurnal/konferensi dan halaman daftar berisi sekitar 10 entri. Jumlah dapat berubah. Aplikasi sengaja memberi jeda antarhalaman dan membatasi batch agar tidak membebani layanan sumber. Impor seluruh katalog membutuhkan banyak batch dan tidak dilakukan otomatis dalam satu klik.

## Mengambil artikel
- Pilih jurnal pada tab **Ambil metadata**.
- Gunakan Crossref bila ISSN atau E-ISSN tersedia.
- Gunakan OAI-PMH bila endpoint HTTPS resmi jurnal diketahui dan dapat diakses publik.
- Jalankan bertahap; batas tiap proses maksimal 2.000 rekaman.

## Catatan penting
- Metadata katalog GARUDA tidak sama dengan file PDF artikel.
- Tidak semua jurnal memiliki ISSN atau E-ISSN yang terdaftar; jurnal tersebut tetap masuk katalog, tetapi pencarian Crossref berdasarkan ISSN tidak tersedia sampai identitasnya dilengkapi.
- Data yang dapat diambil bergantung pada ketersediaan metadata di GARUDA, Crossref, dan endpoint OAI-PMH masing-masing penerbit.
- Target 100.000+ adalah target pengumpulan metadata artikel secara bertahap, bukan angka yang otomatis terisi setelah instalasi.
- Gunakan layanan sumber secara wajar dan patuhi ketentuan penggunaannya.
