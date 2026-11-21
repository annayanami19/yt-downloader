# Referensi: Struktur File

Peta file & folder project: mana yang bagian aplikasi, mana yang artefak
runtime, dan bagaimana penamaan hasil unduhan.

---

## Struktur project

```text
yt=download/
├── yt_download.py          ← script inti: logika unduh + prasyarat + menu CLI
├── yt_gui.py               ← mode GUI HTML (backend pywebview + event bus)
├── yt_gui_legacy.py        ← fallback GUI lama (CustomTkinter, fitur sama)
├── ui/                     ← frontend GUI HTML: index.html + styles.css + app.js
├── YT-DOWNLOAD.bat         ← launcher CLI Windows (double-click)
├── YT-DOWNLOAD-GUI.bat     ← launcher GUI Windows (auto-install pywebview)
├── YT-DOWNLOAD-GUI-LEGACY.bat ← launcher fallback tampilan lama (customtkinter)
├── requirements.txt        ← dependensi pip: yt-dlp, pywebview, customtkinter*
├── README.md               ← ringkasan project & mulai cepat
├── CHANGELOG.md            ← riwayat perubahan per versi
├── .gitignore              ← pengecualian artefak runtime & Python
├── assets/                 ← icon aplikasi (yt-download.ico, icon.png)
├── scripts/make_icon.py    ← generator icon (Pillow)
├── docs/                   ← dokumentasi (Diátaxis)
│   ├── index.md
│   ├── tutorial/           ← pembelajaran dari nol
│   ├── how-to/             ← panduan tugas spesifik
│   ├── reference/          ← fakta teknis (dokumen ini)
│   └── explanation/        ← latar belakang & keputusan desain
│
│   ── dibuat otomatis saat aplikasi dipakai (runtime) ──
├── downloads/              ← hasil unduhan (video/audio + folder playlist)
├── log/download.log        ← log harian (baris per kejadian)
├── tools/ffmpeg/           ← ffmpeg + ffprobe portable (Windows, auto-download)
├── prereq-state.json       ← manifest prasyarat yang diinstall script
├── failed-videos.json      ← daftar video gagal (untuk unduh ulang)
├── history.json            ← riwayat unduhan sukses (halaman Riwayat)
└── settings.json           ← preferensi GUI tersimpan (resolusi/audio/dll)
```

\* `customtkinter` hanya dipakai fallback legacy — boleh dihapus bila tidak
pernah menjalankan `YT-DOWNLOAD-GUI-LEGACY.bat`.

> Folder & file **runtime** dibuat otomatis oleh script saat pertama dipakai.
> Menghapusnya aman (kecuali `downloads/` yang berisi hasilmu!) — script akan
> membuatnya lagi. `prereq-state.json` diperlukan agar uninstall tahu apa
> yang harus dihapus.

## Penamaan hasil unduhan

| Jenis | Lokasi & nama file |
|---|---|
| Video tunggal | `downloads/<judul>.mp4` — **tanpa** prefix nomor |
| Playlist | `downloads/<judul-playlist-dibersihkan>/01_<judul>.mp4`, `02_…` — **dengan** prefix nomor urut |
| Audio (single) | `downloads/<judul>.<ext>` (mp3/m4a/opus/ogg/flac/alac/wav) |
| Audio (playlist) | `downloads/<judul-playlist>/NN_<judul>.<ext>` |
| Unduh ulang entri single | `downloads/<judul>.<ext>` (root, tanpa prefix) |
| Unduh ulang entri playlist | folder playlist + prefix seperti semula |

Karakter judul dibersihkan otomatis (aman untuk nama file Windows).

## Format log (`log/download.log`)

Satu baris per kejadian, berawalan timestamp `[YYYY-MM-DD HH:MM:SS]`:

| Pola baris | Arti |
|---|---|
| `SINGLE \| OK \| <judul> \| <url>` | Unduhan video tunggal berhasil |
| `SINGLE \| GAGAL \| <judul> \| <url>` | Unduhan video tunggal gagal |
| `QUEUE \| SINGLE \| OK \| <judul> \| <url>` | Item queue (video tunggal) berhasil |
| `<playlist> \| <i>/<n> \| OK \| <judul> \| <url>` | Video ke-i playlist berhasil |
| `<playlist> \| <i>/<n> \| GAGAL \| (no id)` | Entri playlist tanpa id — dilewati |
| `UNDUH-ULANG \| OK \| <judul> \| <url>` | Unduh ulang (dari riwayat gagal) berhasil |
| `UNDUH-ULANG \| GAGAL (3x) \| <judul> \| <url>` | Unduh ulang gagal setelah 3 percobaan |
| `UNDUH-ULANG-RIWAYAT \| OK\|GAGAL \| <judul> \| <url>` | Unduh ulang dari tab Riwayat Unduhan (format bisa berbeda) |
| `UPDATE-YTDLP \| <lama> -> <baru>` | Update yt-dlp dijalankan |
| `BERSIH-RIWAYAT \| <n> entri riwayat gagal dihapus` | Riwayat gagal dibersihkan |
| `BERSIH-RIWAYAT-SUKSES \| <n> entri riwayat unduhan dihapus` | Riwayat unduhan sukses dibersihkan |

## Skema `failed-videos.json`

Array entri; satu entri per video gagal (duplikat berdasarkan URL dicegah):

```json
[
  {
    "playlist": "Judul Playlist",
    "index": 3,
    "title": "Judul Video",
    "url": "https://www.youtube.com/watch?v=...",
    "fmt": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "kind": "playlist",
    "acodec": "mp3",
    "aquality": "192"
  }
]
```

| Field | Keterangan |
|---|---|
| `playlist` | Judul playlist (untuk entri single: judul video) |
| `index` | Nomor urut dalam playlist (`null`/tidak relevan untuk single) |
| `title` | Judul video |
| `url` | URL video (kunci unik entri) |
| `fmt` | Selector format yt-dlp yang dipakai |
| `kind` | `"playlist"` (prefix NN) atau `"single"` (tanpa prefix) |
| `acodec` / `aquality` | *(opsional, dari GUI)* codec & kualitas audio — dipakai saat unduh ulang |

## Skema `prereq-state.json`

Manifest komponen yang **diinstall oleh script** — dipakai uninstall agar
hanya menghapus miliknya sendiri:

```json
{ "installed": { "ytdlp": true, "ffmpeg": true } }
```

## Skema `history.json`

Riwayat unduhan **sukses** (terbaru di depan, maks 500 entri — yang terlama
dibuang otomatis). Dipakai halaman **Riwayat**:

```json
[
  {
    "title": "Judul Video",
    "url": "https://www.youtube.com/watch?v=...",
    "path": "downloads\\Judul Video.mp4",
    "kind": "single",
    "fmt": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "time": "2026-10-03 14:22:01",
    "acodec": "mp3",
    "aquality": "192"
  }
]
```

| Field | Keterangan |
|---|---|
| `title` | Judul video/audio |
| `url` | URL sumber |
| `path` | Path file hasil, **relatif ke folder project** bila memungkinkan |
| `kind` | `"single"` (tanpa prefix) atau `"playlist"` (prefix NN) |
| `fmt` | Selector format yt-dlp yang dipakai |
| `time` | Waktu unduhan selesai (`YYYY-MM-DD HH:MM:SS`) |
| `acodec` / `aquality` | *(opsional)* codec & kualitas audio — hanya untuk unduhan audio |

## Skema `settings.json`

Preferensi GUI yang tersimpan antar sesi (dibuat oleh `yt_gui.py`):

```json
{
  "resolution": "720p",
  "fmt": "video",
  "audio_codec": "MP3",
  "audio_quality": "192 kbps (bawaan)",
  "queue_delay": "10",
  "cookies": "Tidak ada"
}
```

Menghapus file ini aman — GUI kembali memakai nilai bawaan.

## Yang tidak boleh di-commit

`.gitignore` mengecualikan: `downloads/`, `log/`, `tools/`,
`prereq-state.json`, `failed-videos.json`, `history.json`, `settings.json`,
`__pycache__/`, `.zcode/`.
Semua itu artefak lokal — bukan bagian distribusi.
(Icon di `assets/` **ikut** di-commit — bagian distribusi.)
