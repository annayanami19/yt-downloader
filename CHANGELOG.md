# Changelog

Semua perubahan penting pada project ini didokumentasikan di file ini.

Format mengikuti [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
dan project ini menggunakan penomoran versi bergaya
[Semantic Versioning](https://semver.org/spec/v2.0.0.html)
(modifikasi: urutan fitur dalam satu versi, tanpa jaminan kompatibilitas API
publik karena ini aplikasi akhir, bukan library).

## [2.2] - 2026-09-06

Rilis GUI: antarmuka grafis penuh + Queue unduhan + kualitas audio.

### Added

- **Mode GUI** (`yt_gui.py`, CustomTkinter) + launcher `YT-DOWNLOAD-GUI.bat`
  — jalan tanpa konsol via `pythonw`; auto-install customtkinter sekali saja.
  Memakai 100% logika `yt_download.py` tanpa duplikasi.
- **Queue unduhan manual** — kumpulkan banyak URL (format/resolusi/cakupan
  boleh beda per item), jalankan semuanya berurutan dalam satu klik; hapus
  per-item; URL duplikat ditolak; URL yang ditambahkan saat queue berjalan
  masuk ke run berikutnya.
- **Jeda anti-bot queue** — jeda acak 1–2× nilai dasar yang dipilih
  (5/8/10/15/20/30/60 dtk) disisipkan antar video; countdown tampil & bisa
  dibatalkan. Batas minimal 5 dtk terkunci, mengikuti rekomendasi wiki
  yt-dlp untuk sesi tamu (5–10 dtk antar video; limit guest ±300 video/jam).
- **Kualitas audio (GUI)** — pilihan codec MP3 · M4A (AAC) · Opus ·
  Vorbis (OGG) · FLAC · ALAC · WAV; kualitas CBR 320/256/192/128/96/64 kbps
  atau VBR q0/q2/q5. FLAC/ALAC/WAV (lossless) otomatis menonaktifkan menu
  kualitas. Default tetap MP3 192 kbps.
- **Pelacakan progres gabungan (DASH)** — `ProgressAggregator` di core
  menggabungkan progres dua stream (video+audio terpisah) menjadi satu
  persen; fase ffmpeg (merge/ekstrak) ditandai label status agar tidak
  terlihat macet.
- Tombol **🧹 Bersihkan Tampilan** di GUI — kosongkan URL/info/log/progres
  sekali klik tanpa menyentuh file di disk.
- Kolom URL GUI: klik-kanan Paste / Copy / Pilih Semua (+ Ctrl+A).

### Changed

- `download_video()` menerima param opsional `audio_codec`/`audio_quality`
  (default `mp3`/`192` — perilaku CLI tidak berubah).
- `add_failed_entry()` menerima `**extra` — opsi audio tersimpan di entri
  riwayat gagal (`acodec`/`aquality`) agar unduh ulang memakai setelan sama.
- Format log untuk unduhan dari queue: `QUEUE | SINGLE | OK | ...`.

## [2.1] - 2026-08-24

Rilis perbaikan: jalur update yt-dlp + pembersihan riwayat gagal (lahir dari
insiden HTTP 403 massal).

### Added

- **Menu `3` — Update yt-dlp** — tampilkan versi terpasang → `pip install -U`
  → lapor hasil (`diperbarui x → y` / `sudah versi terbaru` / gagal + saran
  manual). Tercatat di log: `UPDATE-YTDLP | <lama> -> <baru>`.
- **Menu `4` — Bersihkan riwayat gagal** — tampilkan isi `failed-videos.json`
  → konfirmasi `(y/N)` default-tidak → hapus file; `downloads/` tidak
  disentuh. Tercatat di log: `BERSIH-RIWAYAT | <n> entri`.

### Changed

- Uninstall pindah dari menu `3` ke menu `5`.

### Fixed

- Unduhan gagal **HTTP 403 massal** akibat yt-dlp kedaluwarsa
  (`2026.07.04`) vs perubahan YouTube — tuntas dengan update ke `2026.08.19`.
  Motivasi utama menu `3`.

## [2.0] - 2026-08-24

Rilis besar: dukungan video tunggal + MP3 jalur utama + launcher .bat
(menggantikan `download_playlist.py` v1).

### Added

- **Video tunggal** — URL `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`;
  URL watch+`list=` ditanya cakupan (video ini / seluruh playlist).
- **Pilihan FORMAT dua langkah** — `[1] Video` (lalu resolusi 360p–1080p/Best,
  default 720p) atau `[2] Audio` (MP3 192 kbps). CLI.
- **Launcher `YT-DOWNLOAD.bat`** — deteksi `py -3` → fallback `python`,
  forward argumen (`<URL>`, `--setup`, `--uninstall`), UTF-8 aman di cmd.
- **Penamaan hasil** — video tunggal tanpa prefix (`<judul>.mp4` di
  `downloads/`); playlist tetap `<NN>_<judul>` di folder per-playlist.
- Field `kind` (`playlist`/`single`) pada entri `failed-videos.json` —
  unduh ulang menempatkan file dengan folder/prefix yang benar.

### Changed

- Rename `download_playlist.py` → `yt_download.py`; validasi URL diperketat
  (host youtube.com/youtu.be + pola path dikenal; channel/@handle ditolak).
- Selector video memakai pola **DASH-first** (`bestvideo+bestaudio`, merge
  via ffmpeg) — format progresif modern sering HTTP 403.
- `noprogress` diaktifkan — bar progres mentah yt-dlp diganti satu baris
  bersih dari hook sendiri.

### Fixed

- `EOFError` (stdin habis) ditangani di guard `__main__` — keluar rapi tanpa
  traceback.

## [1.0] - 2026-08-23

Versi awal (`download_playlist.py`) — unduh playlist serial, auto-install
prasyarat, retry gagal, log harian, menu interaktif CLI.

[2.2]: https://github.com/annayanami19/yt-downloader/compare/v2.1...v2.2
[2.1]: https://github.com/annayanami19/yt-downloader/compare/v2.0...v2.1
[2.0]: https://github.com/annayanami19/yt-downloader/compare/v1.0...v2.0
[1.0]: https://github.com/annayanami19/yt-downloader/releases/tag/v1.0
