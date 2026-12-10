# JurnalScope V4 — Smart Search Features

Pembaruan ini menambahkan empat fitur tanpa menghapus katalog maupun metadata yang sudah ada:

1. **Anti-duplikat pintar** — deduplikasi DOI; jika DOI tidak tersedia, gunakan sidik judul + tahun + jurnal. Pencarian juga memeriksa database agar artikel yang sudah tersimpan tidak ditampilkan sebagai hasil baru.
2. **Statistik database** — jumlah artikel, jurnal terdaftar, artikel dengan DOI/abstrak, distribusi tahun publikasi, distribusi sumber, dan jurnal dengan artikel terbanyak.
3. **Next & Previous** — navigasi halaman hasil. Previous membuka hasil yang sudah tersimpan di sesi; Next melanjutkan halaman OpenAlex berikutnya dan menyaring duplikat.
4. **Riwayat pencarian** — kata kunci, rentang tahun, batas hasil, jumlah hasil, dan waktu pencarian tersimpan dalam tabel `search_history`. Riwayat dapat dijalankan ulang atau dihapus tanpa menghapus artikel/jurnal.

## Deploy

Upload seluruh isi ZIP ke root repository Streamlit/GitHub yang sama, lalu tunggu aplikasi restart. Gunakan `DATABASE_URL` PostgreSQL untuk penyimpanan persisten pada hosting. SQLite lokal dapat hilang atau ter-reset pada lingkungan hosting yang ephemeral.

## Catatan perilaku

- Anti-duplikat lintas sumber paling akurat jika DOI tersedia. Untuk artikel tanpa DOI, pencocokan memakai judul, tahun, dan nama jurnal; variasi ejaan masih mungkin lolos.
- Pencarian menampilkan artikel baru yang belum ada di database. Jika semua hasil yang cocok sudah tersimpan, jumlah hasil baru bisa lebih sedikit dari batas pilihan.
- Next hanya aktif jika OpenAlex menyediakan halaman berikutnya. Previous hanya tersedia untuk halaman yang sudah dibuka pada sesi browser yang sama.
- Pengambilan PDF tidak ditambahkan; fitur ini tetap hanya menampilkan tautan PDF akses terbuka jika disediakan oleh sumber.
