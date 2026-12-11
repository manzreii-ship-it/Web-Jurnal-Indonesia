# JurnalScope V11 — alternatif tanpa Render Worker

Untuk penggunaan tanpa Background Worker Render, ikuti `GITHUB_ACTIONS_24_7_ALTERNATIVE.md`. GitHub Actions menjalankan harvesting berkala setiap 15 menit, bukan proses nonstop.

`Dockerfile.worker`, `render.yaml`, dan `scripts/continuous_worker.py` tetap disertakan sebagai opsi untuk hosting worker always-on di masa mendatang, tetapi tidak diperlukan untuk metode GitHub Actions.
