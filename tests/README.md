# Tests

## Test backend — `test_backend_smoke.py` (Python)

Menjalankan `yt_gui.py` headless (mock window): kontrak event bus → JS,
callback progres + cancel (`UserCancel`), notifikasi native, settings,
queue, modal bridge antar-thread, pause kooperatif, dan **life-cycle busy
worker** (bug v3.0: `self.busy` tidak pernah lepas setelah worker pertama).

```bash
python tests/test_backend_smoke.py     # 22 assertion
```

## Test fungsional UI — `ui_functional.test.js`

Menjalankan `ui/index.html` + `ui/app.js` dalam DOM headless (jsdom):
klik tombol/segmen dan input disimulasikan via event DOM asli, backend
`pywebview.api` di-stub lalu assert dipanggil dengan payload benar.
**Tanpa screenshot, tanpa window, murni log PASS/FAIL** — sesuai aturan
pengujian (pengujian visual tetap milik user).

### Menjalankan

`jsdom` tidak masuk repo — install terpisah di folder mana pun (sekali):

```bash
mkdir -p "$TEMP/ytgui-uitest-deps" && cd "$TEMP/ytgui-uitest-deps"
npm init -y && npm install jsdom
```

Lalu dari root repo:

```bash
NODE_PATH="$TEMP/ytgui-uitest-deps/node_modules" node tests/ui_functional.test.js
```

Exit code `0` = semua lulus. Cakupan (68 assertion, ~21 grup) — grup T0
membutuhkan event `boot` dikirim manual karena backend di-stub:

| Grup | Apa yang diuji |
|---|---|
| T0 | Bootstrap: dropdown terisi, chip status, apply_ipv4_mode |
| T1 | Navigasi sidebar show/hide halaman |
| T2–T3 | Klik segmen Format (Video/Audio) & Cakupan + opsi yang mengikuti |
| T4–T6 | Cek Info (klik & Enter), payload start_download/add_to_queue |
| T7 | Info video → dropdown bahasa track audio |
| T8–T11 | Progres realtime (bar/label/ETA), busy state, fase ffmpeg, jeda, summary, worker_done |
| T12 | Log trim 500 baris |
| T13–T14 | Riwayat gagal & sukses: render, retry, salin link, buka file, ke queue |
| T15 | Modal pilih format unduh ulang (FLAC menonaktifkan kualitas) |
| T16–T17 | Modal worker (konfirmasi, rentang playlist), modal keluar saat busy |
| T18 | Queue: render, run, hapus item, kosongkan URL |
| T19 | Chip status, clipboard paste, auto-paste saat fokus |
| T20–T21 | Settings debounce, lossless toggle, bersihkan tampilan |

Test baru ditambahkan dengan pola `check("Txx deskripsi", kondisi, extra)`.
