# Penjelasan: Arsitektur

Bagaimana aplikasi disusun dan mengapa begitu — untuk kamu yang ingin
memahami sistem, bukan sekadar memakainya.

---

## Dua lapisan, satu logika

```text
        ┌────────────────────┐     ┌────────────────────┐
        │   YT-DOWNLOAD.bat  │     │ YT-DOWNLOAD-GUI.bat│
        └─────────┬──────────┘     └─────────┬──────────┘
                  ▼                          ▼
        ┌────────────────────┐     ┌────────────────────┐
        │   yt_download.py   │◄────│     yt_gui.py      │
        │  (core + menu CLI) │     │ (CustomTkinter UI) │
        └─────────┬──────────┘     └────────────────────┘
                  ▼                     memakai core 100%,
        ┌────────────────────┐          tanpa duplikasi logika
        │  yt-dlp  +  ffmpeg │
        └────────────────────┘
```

- **`yt_download.py`** — seluruh logika: validasi URL, prasyarat
  (install/uninstall/update), alur unduh, retry, log. Termasuk menu
  interaktif CLI.
- **`yt_gui.py`** — antarmuka grafis yang meng-import core dan memanggil
  fungsinya langsung (`import yt_download as core`). Tidak ada logika unduh
  yang diduplikasi — perbaikan di core otomatis berlaku untuk GUI.

Konsekuensi desain: CLI dan GUI **selalu berperilaku sama**; perbedaan hanya
pada cara input/output.

## Alur unduh (dispatcher)

`run_download(url)` adalah pintu masuk tunggal:

1. `ensure_prereqs()` — pastikan yt-dlp & ffmpeg siap.
2. Bila URL adalah **watch+playlist** (`v=` dan `list=` sekaligus) →
   `choose_download_scope()` menanyakan: video ini saja / seluruh playlist.
3. Routing: `run_single_download()` atau `run_playlist_download()`.

Deteksi URL memakai tiga helper terpisah:

| Fungsi | Tugas |
|---|---|
| `is_youtube_url()` | Validasi host (youtube.com/youtu.be) + pola path dikenal |
| `detect_url_kind()` | → `"playlist"` (ada `list=` / path `/playlist`) atau `"video"` |
| `is_watch_with_playlist()` | True bila query punya `v=` **dan** `list=` |

## Mengapa DASH-first?

Selector video memakai pola `bestvideo+bestaudio` (DASH), **bukan**
`best[height<=X]` (progresif). Alasannya ditemukan saat pengujian: format
progresif/gabungan YouTube modern sering dibatasi atau ditolak HTTP 403.
Konsekuensinya hampir semua pilihan video menghasilkan **dua stream terpisah**
yang harus di-merge ffmpeg — sudah di-handle script (portable auto-download +
`ffmpeg_location`).

## ProgressAggregator — progres DASH yang jujur

Masalah: dengan DASH, yt-dlp mengunduh video dan audio sebagai dua stream.
Naifnya, bar akan menyentuh 100% setelah stream pertama lalu turun lagi saat
stream kedua mulai — terlihat seperti bug.

Solusi (`ProgressAggregator` di core):

- Menghitung **perkiraan awal** jumlah stream dari selector
  (`expected_streams()` — 2 bila ada `+`), lalu **mengoreksi** dari codec
  stream pertama (`detect_stream_kind()` → video/audio/muxed).
- Menggabungkan byte kedua stream menjadi satu persen tunggal — bar bergerak
  monoton, tidak pernah menyentuh 100% lalu turun.
- **Fase pascaproses ffmpeg** (merge/ekstrak MP3) tidak melaporkan persen;
  `PP_LABELS` memetakan nama postprocessor ke label manusia
  (*"Menggabungkan video + audio (ffmpeg)"*) yang ditampilkan sebagai status
  + bar berputar — supaya tidak terlihat macet di ujung unduhan.

## Threading di GUI

Aturan Tkinter: UI hanya boleh disentuh dari main thread. Maka:

- Pekerjaan berat (unduh, cek info, update, dll.) berjalan di
  `threading.Thread` (worker).
- Worker **tidak** menyentuh UI langsung; ia mengirim event ke `queue.Queue`.
- Main thread mem-poll queue tiap `REFRESH_MS = 80` ms via `after()` dan
  memperbarui UI (`_handle_event`).
- Progres yt-dlp masuk lewat callback `core.download_video(progress_cb=...)`
  dengan tiga jenis event: `download` / `postprocess` / `done`.

## Queue & jeda anti-bot

- Queue adalah daftar item di memori GUI; tiap item menyimpan URL + format +
  opsi audio-nya sendiri. `_worker_queue` memprosesnya berurutan.
- **Jeda anti-bot** (`_anti_bot_wait`): antar video, tidur acak
  `uniform(base, base×2)` dengan lantai `QUEUE_DELAY_MIN_S = 5` dtk.
  Latar belakang: sesi tamu YouTube dibatasi ±300 video/jam; terlalu cepat
  beruntun rawan soft-block/CAPTCHA. Angka mengikuti rekomendasi wiki
  yt-dlp (5–10 dtk antar video untuk sesi tamu). Batas minimal & mekanisme
  acak sengaja tidak dapat diubah dari UI.
- Jeda bisa dibatalkan (countdown ditampilkan); video pertama langsung jalan.

## Prasyarat & uninstall bersih

- `setup_prereqs()` menginstall **hanya yang belum ada** dan mencatatnya di
  manifest `prereq-state.json` (`installed: {...}`).
- `uninstall_prereqs()` membaca manifest dan menghapus **hanya komponen yang
  diinstall script** — script, `downloads/`, `log/` tidak pernah disentuh.
- Update yt-dlp sengaja **terpisah** dari install (menu `3`): install tidak
  meng-upgrade yang sudah ada (prinsip baseline), sedangkan YouTube menuntut
  update rutin — lihat [Riwayat Pengembangan](riwayat-pengembangan.md) untuk
  insiden yang melahirkan fitur ini.

## Penanganan kegagalan

- Video gagal → `add_failed_entry()` ke `failed-videos.json` (duplikat
  berdasarkan URL dicegah). Entri menyimpan `kind` (single/playlist) dan —
  bila dari GUI — opsi audio (`acodec`/`aquality`) agar unduh ulang memakai
  setelan yang sama.
- `retry_failed()` memakai folder & prefix yang benar sesuai `kind`; entri
  lama tanpa `kind` diperlakukan sebagai playlist (kompatibel mundur).
- Maks `MAX_RETRIES = 3` percobaan per video; entri yang sukses dibuang dari
  daftar.
- `EOFError` (stdin habis / piped) dan `KeyboardInterrupt` ditangani di guard
  `__main__` — keluar rapi tanpa traceback.
