# JurnalScope V12 — Live Database Statistics

## Perubahan
1. Counter artikel dan jurnal dibaca langsung dari PostgreSQL setiap 5 detik.
2. Counter tidak bergantung pada hasil pencarian atau session state.
3. Dashboard menampilkan timestamp data terakhir serta status auto-sync/worker.
4. Status discovery katalog jurnal ditulis ke `sync_state` agar kegagalan penemuan jurnal terlihat.
5. GitHub Actions dijadwalkan setiap 5 menit; `workflow_dispatch` tetap tersedia.

## Penting
- Refresh dashboard hanya memperbarui tampilan statistik, bukan memulai proses pengambilan data.
- Pengambilan data dijalankan oleh GitHub Actions. Periksa tab Actions untuk memastikan workflow
  benar-benar berjalan dan secret `DATABASE_URL` menunjuk ke database yang sama dengan Streamlit.
- Tidak ada batas total buatan aplikasi, tetapi jumlah data tetap dibatasi ketersediaan sumber,
  pagination/API, rate limit, dan kuota/ketentuan GitHub Actions.
- Jadwal GitHub Actions bukan jaminan proses 24/7 tanpa jeda.
