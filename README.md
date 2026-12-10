# Web Scraping Jurnal Indonesia — Manz, X TKJ

## Isi proyek
- `app.py`: aplikasi web pencarian dan pengumpulan metadata artikel jurnal.
- `requirements.txt`: daftar library Python.
- `Laporan_Web_Scraping_Jurnal_Indonesia.pdf`: laporan tugas.

## Menjalankan lewat HP Android (Google Colab)
1. Buka https://colab.research.google.com/ lalu buat notebook baru.
2. Upload `app.py` dan `requirements.txt` dari ZIP ini ke Colab.
3. Jalankan:
   ```python
   !pip install -r requirements.txt
   ```
4. Streamlit membutuhkan server web. Cara termudah untuk demo lokal sementara adalah menjalankannya pada komputer; untuk link publik, deploy ke Streamlit Community Cloud dari repository GitHub.
5. Buat repository GitHub, upload `app.py` dan `requirements.txt`.
6. Buka https://share.streamlit.io/ , masuk dengan GitHub, pilih repository, branch, dan file `app.py`, lalu deploy.
7. Setelah selesai, salin link aplikasi yang diberikan untuk dikumpulkan.

## Fitur
- Cari metadata berdasarkan kata kunci.
- Filter jenis artikel jurnal dan rentang tahun.
- Opsi mengutamakan afiliasi Indonesia.
- Menampilkan judul, penulis, tahun, nama jurnal, afiliasi, abstrak, DOI, dan URL.
- Ekspor CSV dan Excel.

## Sumber dan batasan
Aplikasi menggunakan Crossref REST API (`https://api.crossref.org/works`). Ini merupakan pengambilan metadata terstruktur (metadata harvesting), bukan menyalin isi penuh artikel. Data bergantung pada kelengkapan metadata yang disetor penerbit. Tidak semua rekaman mempunyai abstrak atau afiliasi. Hormati ketentuan layanan dan jangan mengirim permintaan berlebihan.

## Uji coba
Gunakan kata kunci `teknologi informasi`, rentang tahun 2018 sampai tahun sekarang, lalu tekan Cari jurnal. Cek satu DOI/URL hasil dengan membuka laman penerbit.
