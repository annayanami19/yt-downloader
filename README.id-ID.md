# YT DOWNLOAD

[English](README.md) · **Bahasa Indonesia**

> Alat unduh video tunggal / playlist YouTube sebagai video MP4 atau audio —
> base Python, launcher Windows (CLI + GUI).
> Versi **v3.1** · Status: implementasi selesai & teruji.

Unduh video tunggal atau seluruh playlist YouTube dalam satu klik. Tersedia
dua antarmuka: **menu interaktif CLI** (via `YT-DOWNLOAD.bat`) dan
**GUI HTML modern** (via `YT-DOWNLOAD-GUI.bat`, tampilan dark berbasis
HTML/pywebview dengan navigasi sidebar) dengan Queue, jeda anti-bot, serta
pilihan codec audio. Tampilan lama (CustomTkinter) tersedia sebagai fallback
via `legacy\YT-DOWNLOAD-GUI-LEGACY.bat`.

[![CI](https://github.com/annayanami19/yt-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/annayanami19/yt-downloader/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

---

## ✨ Fitur utama

- **Video tunggal & playlist** — semua varian URL: `watch?v=`, `youtu.be/`,
  `/shorts/`, `/live/`, `playlist?list=`. URL watch yang membawa `list=`
  ditanya: video ini saja, atau seluruh playlist.
- **Pilih sebagian playlist** — sebelum unduh, pilih item tertentu saja
  (`5-10`, `1,3,7`, campuran) atau biarkan kosong untuk semua.
- **Format lengkap** — video MP4 (360p–1080p/Best) atau audio: MP3, M4A,
  Opus, Vorbis, FLAC, ALAC, WAV dengan bitrate CBR atau VBR (kualitas audio
  via GUI).
- **GUI + Queue** — kumpulkan banyak URL (format boleh beda per item) lalu
  jalankan semuanya dalam satu klik; jeda anti-bot acak antar video
  (rekomendasi wiki yt-dlp untuk sesi tamu).
- **Riwayat unduhan** — halaman khusus daftar unduhan sukses (waktu, lokasi
  file) dengan tombol Buka File/Folder. Entri bisa **diunduh ulang dengan
  format lain** (mis. MP4 → MP3) atau **dimasukkan kembali ke Queue** tanpa
  paste ulang URL.
- **Cookies login manual** — video age-restricted/butuh login via cookies
  yang ditempel sendiri di **⚙ Pengaturan** (Netscape cookies.txt atau
  header DevTools), **divalidasi dulu** sebelum bisa dipilih — disimpan
  lokal di `cookies.txt`.
- **Nyaman dipakai** — settings tersimpan antar sesi; **⚙ Pengaturan**:
  toggle isi-otomatis URL dari clipboard (saat window kembali fokus) +
  tombol paste; notifikasi saat unduhan selesai.
- **Prasyarat otomatis** — yt-dlp via pip + ffmpeg portable Windows
  diunduh otomatis; uninstall bersih lewat manifest.
- **Tangguh** — unduhan gagal tercatat & bisa diunduh ulang (maks 3x/video);
  progres realtime (persen, kecepatan, ETA) termasuk fase merge/ekstrak ffmpeg.

## 📋 Persyaratan

- **Python 3.9+** (Windows: centang *"Add python.exe to PATH"* saat install).
- Sisanya di-install otomatis dari dalam aplikasi (menu `1` / tombol
  *Install Prasyarat*): `yt-dlp` via pip + `ffmpeg`/`ffprobe` portable.

## 🚀 Mulai cepat

1. Double-click **`YT-DOWNLOAD-GUI.bat`** (mode grafis, disarankan) atau
   **`YT-DOWNLOAD.bat`** (mode menu teks).
2. Klik **🧰 Install Prasyarat** sekali saja (GUI) / pilih `1` (CLI).
3. Tempel URL → pilih format → **⬇ Mulai Unduh**; atau kumpulkan banyak URL
   di halaman **Queue** → **▶ Jalankan Queue**.

Pintasan CLI:

```text
YT-DOWNLOAD.bat                     :: buka menu interaktif
YT-DOWNLOAD.bat <URL>               :: langsung unduh video/playlist
YT-DOWNLOAD.bat --setup             :: install prasyarat (= menu 1)
YT-DOWNLOAD.bat --uninstall         :: hapus prasyarat yang diinstall script
python yt_download.py <URL>         :: tanpa launcher, langsung via Python
```

## 📚 Dokumentasi

Dokumentasi lengkap ada di [`docs/`](docs/index.md), tersusun mengikuti
kerangka [Diátaxis](https://diataxis.fr/):

| Kebutuhan | Dokumen |
|---|---|
| **Belajar dari nol** | [Tutorial: Mulai dari Nol](docs/tutorial/mulai-dari-nol.md) |
| **Menyelesaikan masalah** | [How-to: Troubleshooting](docs/how-to/troubleshooting.md) · [Playlist & Queue](docs/how-to/playlist-dan-queue.md) · [Audio & Kualitas](docs/how-to/audio-dan-kualitas.md) |
| **Referensi teknis** | [Menu & CLI](docs/reference/menu-cli.md) · [Antarmuka GUI](docs/reference/antarmuka-gui.md) · [Struktur File](docs/reference/struktur-file.md) |
| **Memahami sistem** | [Arsitektur](docs/explanation/arsitektur.md) · [Riwayat Pengembangan](docs/explanation/riwayat-pengembangan.md) · [Versi & Arsip](docs/explanation/versi-dan-arsip.md) |

## 🗂️ Struktur singkat

```text
yt-downloader/
├── yt_download.py          ← script inti (logika unduh + prasyarat + CLI)
├── yt_gui.py               ← mode GUI (HTML — pywebview/WebView2)
├── ui/                     ← frontend GUI HTML (index.html, styles.css, app.js)
├── legacy/                 ← fallback GUI lama (CustomTkinter) + launcher-nya
├── YT-DOWNLOAD.bat         ← launcher CLI Windows
├── YT-DOWNLOAD-GUI.bat     ← launcher GUI Windows (auto-install pywebview)
├── requirements.txt        ← dependensi pip
├── pyproject.toml          ← metadata & konfigurasi tooling (ruff/pytest)
├── assets/                 ← icon aplikasi (.ico + .png)
├── scripts/                ← generator icon (make_icon.py)
├── docs/                   ← dokumentasi (Diátaxis)
├── downloads/              ← (runtime) hasil unduhan
├── log/download.log        ← (runtime) log harian
├── history.json            ← (runtime) riwayat unduhan sukses
├── settings.json           ← (runtime) preferensi GUI tersimpan
└── tools/ffmpeg/           ← (runtime) ffmpeg portable
```

## 🔧 Troubleshooting singkat

| Gejala | Solusi |
|---|---|
| Unduhan gagal **HTTP 403** (biasanya semua video ikut gagal) | YouTube berubah & yt-dlp-mu kedaluwarsa → jalankan **menu `3` (Update yt-dlp)** |
| "Python tidak ditemukan" saat buka .bat | Install Python 3.9+, centang *Add to PATH*, buka ulang |
| Merge/MP3 error, minta ffmpeg | Jalankan menu `1` (ffmpeg portable diunduh otomatis) |

Selengkapnya: [docs/how-to/troubleshooting.md](docs/how-to/troubleshooting.md)

## 📦 Versi

Versi saat ini: **v3.1** (menu Pengaturan + cookies login manual tervalidasi
+ toggle auto-paste clipboard; v3.0 = migrasi GUI ke HTML pywebview/WebView2
dengan navigasi sidebar; CustomTkinter dipertahankan sebagai fallback).
Riwayat perubahan: [CHANGELOG.md](CHANGELOG.md) ·
Kebijakan versi & arsip: [docs/explanation/versi-dan-arsip.md](docs/explanation/versi-dan-arsip.md)

## 🤝 Kontribusi

Lihat [CONTRIBUTING.md](CONTRIBUTING.md). Lapor masalah keamanan secara privat — lihat [SECURITY.md](SECURITY.md).

## 📄 Lisensi

[MIT](LICENSE) © annayanami19
