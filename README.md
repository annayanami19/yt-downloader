# YT DOWNLOADER

English | [Bahasa Indonesia](README.id-ID.md)

> A YouTube downloader for single videos / playlists — save as MP4 video or
> audio. Python core, Windows launchers (CLI + GUI).
> Version **v3.1** · Status: implementation complete & tested.

Download a single YouTube video or an entire playlist in one click. Two
interfaces are available: an **interactive CLI menu** (via `YT-DOWNLOAD.bat`)
and a **modern HTML GUI** (via `YT-DOWNLOAD-GUI.bat` — dark-themed
HTML/pywebview with a sidebar) with a download queue, randomized anti-bot
delays, and audio codec options. The old CustomTkinter look is kept as a
fallback via `legacy\YT-DOWNLOAD-GUI-LEGACY.bat`.

[![CI](https://github.com/annayanami19/yt-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/annayanami19/yt-downloader/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## ✨ Features

- **Single videos & playlists** — every URL variant: `watch?v=`,
  `youtu.be/`, `/shorts/`, `/live/`, `playlist?list=`. A watch URL carrying
  `list=` asks: this video only, or the whole playlist.
- **Partial playlist selection** — before downloading, pick specific items
  (`5-10`, `1,3,7`, mixed) or leave empty for all.
- **Full format range** — MP4 video (360p–1080p/Best) or audio: MP3, M4A,
  Opus, Vorbis, FLAC, ALAC, WAV with CBR bitrate or VBR q0–q9.
- **GUI + Queue** — collect many URLs (formats may differ per item) and run
  them in one click; randomized anti-bot pauses between videos
  (yt-dlp wiki recommendation for guest sessions).
- **Download history** — a dedicated page of successful downloads (time,
  file location) with Open File/Folder buttons. Entries can be
  **re-downloaded in another format** (e.g. MP4 → MP3) or **sent back to the
  Queue** without re-pasting URLs.
- **Manual login cookies** — age-restricted/login-required videos via
  cookies you paste yourself in **⚙ Settings** (Netscape cookies.txt or
  DevTools header format), **validated locally first** before selectable —
  stored locally in `cookies.txt`.
- **Comfort** — settings persist across sessions; **⚙ Settings**: toggle
  auto-fill URL from clipboard (when the window regains focus) + paste
  button; completion notifications.
- **Auto prerequisites** — yt-dlp via pip + portable Windows ffmpeg
  downloaded automatically; clean uninstall via manifest.
- **Resilient** — failed downloads are recorded & retryable (max 3 per
  video); realtime progress (percent, speed, ETA) including the
  merge/extract phase.

## 📋 Requirements

- **Python 3.9+** (Windows: check *"Add python.exe to PATH"* when
  installing).
- Everything else installs itself from inside the app (menu `1` / the
  *Install Prerequisites* button): `yt-dlp` via pip + portable
  `ffmpeg`/`ffprobe`.

## 🚀 Quick start

1. Double-click **`YT-DOWNLOAD-GUI.bat`** (graphical, recommended) or
   **`YT-DOWNLOAD.bat`** (text menu).
2. Click **🧰 Install Prerequisites** once (GUI) / choose `1` (CLI).
3. Paste a URL → pick a format → **⬇ Start Download**; or collect many URLs
   on the **Queue** page → **▶ Run Queue**.

CLI shortcuts:

```text
YT-DOWNLOAD.bat                     :: open the interactive menu
YT-DOWNLOAD.bat <URL>               :: download a video/playlist directly
YT-DOWNLOAD.bat --setup             :: install prerequisites (= menu 1)
YT-DOWNLOAD.bat --uninstall         :: remove prerequisites installed by the script
python yt_download.py <URL>         :: without the launcher, straight via Python
```

## 📚 Documentation

Full documentation lives in [`docs/`](docs/index.md), organized following
[Diátaxis](https://diataxis.fr/) (currently in Indonesian):

| Need | Document |
|---|---|
| **Learning from zero** | [Tutorial: Mulai dari Nol](docs/tutorial/mulai-dari-nol.md) |
| **Solving problems** | [How-to: Troubleshooting](docs/how-to/troubleshooting.md) · [Playlist & Queue](docs/how-to/playlist-dan-queue.md) · [Audio & Quality](docs/how-to/audio-dan-kualitas.md) |
| **Technical reference** | [Menu & CLI](docs/reference/menu-cli.md) · [GUI Interface](docs/reference/antarmuka-gui.md) · [File Structure](docs/reference/struktur-file.md) |
| **Understanding the system** | [Architecture](docs/explanation/arsitektur.md) · [Development History](docs/explanation/riwayat-pengembangan.md) · [Versioning & Archive](docs/explanation/versi-dan-arsip.md) |

## 🗂️ Project structure

```text
yt-downloader/
├── yt_download.py          ← core script (download logic + prerequisites + CLI)
├── yt_gui.py               ← GUI mode (HTML — pywebview/WebView2)
├── ui/                     ← GUI frontend (index.html, styles.css, app.js)
├── legacy/                 ← old fallback GUI (CustomTkinter) + its launcher
├── YT-DOWNLOAD.bat         ← Windows CLI launcher
├── YT-DOWNLOAD-GUI.bat     ← Windows GUI launcher (auto-installs pywebview)
├── requirements.txt        ← pip dependencies
├── pyproject.toml          ← project metadata, floors, ruff config
├── assets/                 ← app icons (.ico + .png)
├── scripts/                ← icon generator (make_icon.py)
├── docs/                   ← documentation (Diátaxis, Indonesian)
├── tests/                  ← headless smoke tests + jsdom UI tests
├── downloads/              ← (runtime) download results
├── log/download.log        ← (runtime) daily log
├── history.json            ← (runtime) successful download history
├── settings.json           ← (runtime) saved GUI preferences
└── tools/ffmpeg/           ← (runtime) portable ffmpeg
```

## 🔧 Troubleshooting quick list

| Symptom | Fix |
|---|---|
| Downloads fail with **HTTP 403** (usually every video) | YouTube changed & your yt-dlp is stale → run **menu `3` (Update yt-dlp)** |
| "Python not found" when opening the .bat | Install Python 3.9+, check *Add to PATH*, reopen |
| Merge/MP3 error, asks for ffmpeg | Run menu `1` (portable ffmpeg is downloaded automatically) |

More: [docs/how-to/troubleshooting.md](docs/how-to/troubleshooting.md)

## 📦 Versions

Current version: **v3.1** (Settings page + validated manual login cookies +
clipboard auto-paste toggle; v3.0 = GUI migrated to HTML pywebview/WebView2
with sidebar navigation; CustomTkinter kept as fallback). Changelog:
[CHANGELOG.md](CHANGELOG.md) · Versioning policy:
[docs/explanation/versi-dan-arsip.md](docs/explanation/versi-dan-arsip.md)

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues privately —
see [SECURITY.md](SECURITY.md).

## 📄 License

[MIT](LICENSE) © annayanami19
