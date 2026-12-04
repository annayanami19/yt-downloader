# Tests

Pengujian fungsional murni berbasis log (tanpa screenshot, tanpa interaksi
layar nyata) — sesuai aturan pengujian. **212 assertion** total.

## Test backend — `test_backend_smoke.py` (Python, 97 assertion)

Menjalankan `yt_gui.py` headless (mock window): semua method API (`api_*`,
`refresh_*`), semua worker (`_worker_*`), QueueWriter, poller buffer,
window closing, clipboard, life-cycle busy worker, anti-bot, pause
kooperatif, modal bridge antar-thread, dan callback progres + `UserCancel`.

Fungsi jaringan (`fetch_video_info`, `fetch_playlist_info`, `download_video`,
`setup_prereqs`, dll) dan file runtime (history/failed/manifest/log/settings)
di-patch ke stub/temp — **tidak menyentuh data asli & tanpa akses network**.
Perilaku yang diuji nyata: event bus batch, modal bridge, threading,
life-cycle worker, cabang sukses/gagal/cancel di semua worker.

```bash
python tests/test_backend_smoke.py
```

Cakupan per section: 1-2 event bus + queue snapshot · 3 progres+cancel ·
4 notifikasi native · 5 settings · 6-7 queue+modal bridge · 8 bootstrap ·
9 pause · 10-11 life-cycle busy/crash · 12 progress_reset · 13 QueueWriter ·
14 buffer JS-ready · 15-19 helper validasi/mapping · 20 pause_toggle ·
21 cancel · 22 check_info (video/playlist/invalid) · 23 start_download single
(sukses/gagal/cancel) · 24 playlist (rentang modal/batal) · 25 konfirmasi
install · 26 setup · 27 update (2 cabang) · 28 uninstall (3 cabang) ·
29 retry (kosong/sukses/gagal) · 30 bersih riwayat gagal (3 cabang) ·
31 bersih riwayat sukses (3 cabang) · 32 redownload (kosong/sukses/
batal) · 33 riwayat→queue duplikat · 34 clipboard (4 cabang) · 35 buka
file/folder (5 cabang) · 36 queue duplikat/hapus/kosongkan (5 cabang) ·
37 run queue (kosong/worker multi-item) · 38 keluar & closing (4 cabang) ·
39 anti-bot (cancel/jeda nyata ≥5 dtk) · 40 on_ready refresh.

## Test fungsional UI — `ui_functional.test.js` (jsdom, 115 assertion)

Menjalankan `ui/index.html` + `ui/app.js` dalam DOM headless: klik tombol &
input via event DOM asli, backend `pywebview.api` di-stub lalu assert
dipanggil dengan payload benar.

Cakupan: **SEMUA 25 tombol** + nav 5 halaman + 2 segmen format/cakupan +
seluruh 31 handler event JS + settings semua kontrol + clipboard/toast/
modal/log-trim/badge/busy-state. Grup T0-T24 (detail di file).
Perlu event `boot` dikirim manual di T0 (backend di-stub). Grup T26-T27: halaman Pengaturan (toggle auto-paste ON/OFF) + cookies manual (dropdown terkunci/terbuka, payload).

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

Exit code `0` = semua lulus. Test baru ditambahkan dengan pola
`check("Txx deskripsi", kondisi, extra)` (JS) atau
`check("N deskripsi", kondisi, extra)` (Python).
