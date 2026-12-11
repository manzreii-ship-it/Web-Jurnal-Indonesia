# Checklist deployment JurnalScope V5

1. Backup database Neon sebelum deploy.
2. Ekstrak ZIP dan upload **isi folder** ke root GitHub repository.
3. Pastikan `app.py` terlihat langsung di halaman utama repository (bukan di dalam `JurnalScope_V5_Modular/JurnalScope_V5_Modular/`).
4. Pastikan folder `modules/`, `scrapers/`, `.streamlit/`, dan `requirements.txt` juga sejajar dengan `app.py`.
5. Pastikan Streamlit Cloud menjalankan `app.py` pada root repository.
6. Pastikan `DATABASE_URL` tersedia pada App Settings → Secrets.
7. Reboot app setelah commit selesai.
8. Periksa log deployment. Jika masih muncul error yang sama, hampir pasti Streamlit menjalankan branch/commit/path lama; cocokkan commit hash dan Main file.
9. Tes pencarian OpenAlex, sinkronisasi katalog GARUDA/OpenAlex, batch Crossref, OAI-PMH, statistik, riwayat, serta ekspor CSV/XLSX.

Tidak ada klaim bebas bug absolut sebelum semua pengujian runtime di server dan database pengguna selesai.


## V8 High Volume Harvesting
- Pastikan `DATABASE_URL` tersedia pada GitHub Actions Secrets.
- Pastikan `CROSSREF_MAILTO` dan `OPENALEX_MAILTO` diisi bila tersedia.
- Workflow kini berjalan setiap jam; pantau Actions agar tidak mendekati batas waktu/kuota provider.
- Periksa ringkasan `database_totals` dan hitung pertumbuhan bersih harian dari PostgreSQL.
- Jangan menghapus tabel `articles`, `journal_sources`, atau `sync_state`; checkpoint diperlukan untuk resume.
