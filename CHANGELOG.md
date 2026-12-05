# Changelog

Semua perubahan penting pada project ini didokumentasikan di file ini.

Format mengikuti [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
dan project ini menggunakan penomoran versi bergaya
[Semantic Versioning](https://semver.org/spec/v2.0.0.html)
(modifikasi: urutan fitur dalam satu versi, tanpa jaminan kompatibilitas API
publik karena ini aplikasi akhir, bukan library).

## [Unreleased]

Perapian repo & dokumentasi mengikuti Community Standards GitHub.

### Added

- Standarisasi repo: LICENSE (MIT), CONTRIBUTING.md, SECURITY.md, template
  issue & PR, CODEOWNERS, dan CI GitHub Actions (ruff + backend smoke test
  di windows-latest, Python 3.9 & 3.13).
- pyproject.toml (PEP 621): metadata, floor dependensi (`yt-dlp>=2024.12.13`,
  `pywebview>=6.0`, `customtkinter>=5.2`), opsi dev (ruff, pytest), serta
  konfigurasi ruff & pytest. `.editorconfig` ditambahkan; requirements.txt
  diselaraskan dengan pyproject.
- README bilingual: README.md kini berbahasa Inggris, konten Bahasa
  Indonesia pindah ke README.id-ID.md; keduanya memuat badge CI/Python/
  License dan tree struktur terbaru.

### Changed

- GUI legacy (CustomTkinter) + launcher-nya dipindah ke folder `legacy/`;
  `legacy/yt_gui_legacy.py` kini bootstrap path dari root repo sehingga
  assets & settings tetap dibaca dari root.
- .gitignore: pola `cookies.txt` diperbaiki (komentar inline tidak valid di
  gitignore sehingga pola tidak pernah match — kini benar-benar ter-ignore)
  plus tambahan ignore cache pytest/ruff/coverage/node_modules/build.

### Fixed

- Kompatibilitas Python 3.9: penyimpanan `cookies.txt` memakai
  `Path.write_text(..., newline=)` — argumen `newline` baru ada di Python
  3.10+ sehingga TypeError di 3.9. Kini memakai `open()` eksplisit dengan
  perilaku LF yang sama. Ditemukan oleh CI (job Python 3.9), diverifikasi
  di 3.9 & 3.13.

## [3.1] - 2026-11-22

Menu **Pengaturan** + cookies login manual yang divalidasi + toggle
auto-paste clipboard.

### Added

- **Halaman Pengaturan** (sidebar ⚙):
  - **Isi otomatis URL dari clipboard** — ON/OFF (bawaan ON). Saat window
    kembali fokus, URL YouTube di clipboard langsung mengisi kolom URL;
    ketikan manual tidak pernah ditimpa; clipboard berisi teks bukan URL
    kini diberi status penjelas (fitur tidak lagi "diam").
  - **Cookies login YouTube manual** — tempel cookies (format **Netscape
    cookies.txt** dari ekstensi "Get cookies.txt LOCALLY" **atau header**
    "name=value; ..." dari DevTools, auto-detect) lalu klik **Cek Cookies**:
    divalidasi lokal (instan, offline) — wajib ada cookie login YouTube
    khas (SID / __Secure-1PSID / __Secure-3PSID / LOGIN_INFO). Valid →
    tersimpan di `cookies.txt` (lokal, di-gitignore) dan bisa dipilih di
    halaman Unduh; tidak valid → dropdown terkunci. Default: **Tidak ada**.
- Perbaikan fitur paste: pemicu fokus native pywebview (bila tersedia) +
  fallback polling `document.hasFocus()`; clipboard win32 kini deklarasikan
  `argtypes/restype` 64-bit (handle `HGLOBAL` terpotong di Windows x64
  membuat clipboard selalu terbaca kosong) dan `OpenClipboard` di-retry
  bila dipegang aplikasi lain.

### Changed

- Dropdown **🍪 Cookies** di halaman Unduh kini berisi "Tidak ada" /
  "Cookies tersimpan" (dari Pengaturan) — menggantikan daftar nama browser
  (fitur cookies-from-browser tidak lagi dipilih dari GUI; API core
  `cookies_from_browser` tetap ada).
- `core.download_video` bertambah param opsional **`cookiefile`** (path
  cookies.txt Netscape) — CLI tidak berubah.

### Security

- `cookies.txt` berisi sesi login — masuk `.gitignore`, isinya tidak pernah
  dicetak ke log/UI; validasi dilakukan lokal tanpa mengirim ke mana pun.

## [3.0] - 2026-11-22

Migrasi tampilan GUI dari CustomTkinter ke **HTML (pywebview/WebView2)** —
desain dark modern dengan navigasi sidebar. Logika unduh (`yt_download.py`)
TIDAK berubah; semua fitur GUI lama dipertahankan dengan perilaku yang sama.
Tampilan lama tetap tersedia sebagai fallback.

### Added

- **GUI HTML baru** (`ui/index.html` + `ui/styles.css` + `ui/app.js`) —
  tampilan dark modern tanpa framework/CDN (total <150 KB), window native
  via pywebview memakai **WebView2** (runtime bawaan Windows 10/11 — tanpa
  browser bundel, tanpa build step).
- **Layout sidebar** — 5 halaman fokus (Unduh, Queue, Riwayat, Gagal, Log)
  dengan badge jumlah item + grup tombol alat di bawah sidebar; opsi
  cookies/jaringan masuk section "Opsi lanjutan" yang bisa dilipat.
- **Toast + badge** — notifikasi ringan di pojok dan badge angka di sidebar;
  ditambah bell + flash taskbar + prefix ✅/❌ di judul window (paritas
  notifikasi GUI lama).
- **Fallback GUI lama** — `yt_gui_legacy.py` (CustomTkinter) dipertahankan;
  jalankan lewat `YT-DOWNLOAD-GUI-LEGACY.bat` bila GUI HTML bermasalah.
- `pywebview` masuk `requirements.txt`; `YT-DOWNLOAD-GUI.bat` kini
  auto-install pywebview sekali saja.

### Changed

- **Arsitektur event dipertahankan** — GUI baru memakai pola worker thread +
  queue event yang sama dengan GUI lama; semua 20 jenis event (log, status,
  file_progress, postprocess, summary, modal, dll.) dikirim ke tampilan
  dalam SATU panggilan batch `evaluate_js` per ~80 ms (bukan 1 call per
  event, bukan polling HTTP).
- **Dialog GUI → modal web** — pemilih rentang playlist, konfirmasi
  (install/uninstall/bersihkan riwayat/kosongkan queue), dan pemilih format
  unduh ulang kini modal HTML; semantik timeout 300 dtk tetap.
- **Clipboard** via win32 API (ctypes) — salin/paste tanpa dialog permission
  browser.
- `docs/reference/antarmuka-gui.md` ditulis ulang utk layout sidebar;
  `README.md`, `docs/reference/struktur-file.md`, troubleshooting, dan
  dokumen explanation ikut disesuaikan.

### Fixed

- Setiap perubahan opsi GUI kini tersinkron ke `settings.json` tanpa flag
  `_settings_ready` (GUI baru membaca settings via bootstrap, bukan widget).

### Removed

- `customtkinter` bukan lagi dependensi GUI utama (hanya untuk fallback
  legacy).

## [2.4] - 2026-11-08

Rilis fitur audio lengkap (normalisasi volume, channel, metadata & cover art,
pause) + perbaikan 14 bug.

### Added

- **Normalisasi volume (Loudnorm)** — opsi `Volume → Normalisasi (Loudnorm)`
  di baris audio: hasil audio diseragamkan ke -16 LUFS (EBU R128, true peak
  -1.5 dB) via filter `loudnorm` ffmpeg saat ekstrak audio (tanpa
  double-encode). Tersedia di GUI dan CLI.
- **Pilihan channel Stereo/Mono** — opsi `Channel → Mono` menggabungkan
  kanal kiri-kanan (`-ac 1`); bawaan Stereo (asli). GUI dan CLI.
- **Metadata & cover art** — checkbox di baris audio: menanam tag
  judul/artist/uploader (`FFmpegMetadata`) dan thumbnail sebagai cover art
  (`EmbedThumbnail`) ke file hasil (MP3/M4A/Opus/FLAC/dll.).
- **Batas kualitas sumber audio** — saat bitrate CBR dipilih (mis. 128 kbps),
  stream sumber otomatis dibatasi `bestaudio[abr<=N]` sehingga tidak
  mengunduh stream terbesar yang ujungnya dibuang saat konversi.
- **Pause (jeda) kooperatif** — tombol **⏸ Jeda / ▶ Lanjut** di samping
  Batalkan: berhenti di antara potongan file, antar video playlist, antar
  item queue, dan saat countdown jeda anti-bot (yt-dlp tidak mendukung pause
  mid-chunk). Bisa dibatalkan saat dijeda.
- **CLI parity audio** — menu CLI kini punya submenu format audio
  (MP3/M4A/Opus/FLAC), kualitas (320/256/192/128/VBR q0/q2), normalisasi
  volume, dan channel — sebelumnya hardcoded MP3 192 kbps.
- **Pilih bahasa track audio (video multi-audio)** — dropdown `Bahasa` di
  baris audio (terisi otomatis dari hasil Cek Info, bawaan `Asli (auto)`)
  memilih track audio tertentu pada video multi-bahasa. Track dibedakan per
  kombinasi bahasa + nama track (`audio_track_name`) dan dipilih lewat
  `format_id` persis — dua track berkode bahasa sama (asli vs dubbing)
  tetap bisa dibedakan; fallback ke track default bila track hilang. CLI
  menyediakan prompt kode bahasa yang sama.
- Setelan `volume`, `channels`, `audio_tags` tersimpan di `settings.json`.

### Fixed

- **Kritikal: dropdown audio tak terlihat** — baris opsi audio (codec +
  kualitas/bitrate) bertabrakan grid dengan baris jaringan pada row yang
  sama di kartu unduhan sehingga tertutup dan tak bisa diklik. Baris kartu
  dinomori ulang.
- Menutup aplikasi saat proses berjalan kini benar-benar membatalkan worker;
  riwayat unduhan/kegagalan sesi itu tidak lagi hilang.
- Worker yang crash di tengah queue/playlist/retry kini tetap menyimpan
  history & daftar gagal yang sudah terkumpul (flush `finally`).
- Unduh ulang lewat CLI tidak lagi mengubah codec/kualitas audio (sebelumnya
  selalu jatuh ke MP3 192); entri gagal duplikat kini diperbarui, bukan diabaikan.
- Pembatalan tidak lagi tercetak sebagai "error tak terduga" + traceback;
  file sumber yang sudah utuh tapi tertinggal saat cancel di tengah ekstrak
  audio ikut dibersihkan (`.part` disisakan untuk resume).
- Item queue berupa playlist kosong/tidak terbaca kini dihitung gagal (bukan
  sukses kosong); item yang dibatalkan user tidak lagi dicatat gagal.
- Pembacaan widget cookies dari worker thread (unduh ulang riwayat) dipindah
  ke main thread — mencegah error `main thread is not in main loop`.
- Pilihan cakupan (playlist) tidak lagi bocor ke URL berikutnya; `input()`
  di jalankan update yt-dlp dihapus (bisa memblokir worker selamanya).
- Video sukses yang sempat di-cancel di ekor proses tetap masuk riwayat;
  teks summary tidak lagi langsung tertimpa "Siap."; tombol Bersihkan
  Tampilan dinonaktifkan saat sibuk; slot playlist tanpa id tetap memajukan
  bar progres; log untuk entri queue tanpa id.

## [2.3] - 2026-10-03

Rilis fitur: icon aplikasi, riwayat unduhan sukses, pemilih rentang playlist,
cookies browser, persistensi settings, clipboard pintar & notifikasi.

### Added

- **Unduh ulang dari riwayat (format bebas)** — di tab ✅ Riwayat Unduhan,
  centang entri → **⬇ Unduh ulang** → dialog pilih format: video (resolusi
  apa pun) atau audio (MP3/M4A/Opus/FLAC + kualitas). Format boleh BEDA dari
  unduhan aslinya — mis. video MP4 yang sudah diunduh bisa dibuat versi MP3.
  Hasilnya tercatat sebagai entri baru di riwayat.
- **Tambah ke Queue dari riwayat** — centang entri (bisa banyak) →
  **➕ Tambah ke Queue**: URL masuk kembali ke queue tanpa paste ulang,
  memakai format terakhir yang tercatat. Duplikat otomatis dilewati.
- **📋 Salin Link dari riwayat** — centang entri (bisa banyak) → salin URL
  ke clipboard (satu link per baris) — siap ditempel ke chat/catatan/kolom
  URL lain tanpa membuka ulang halaman YouTube.
- Riwayat kini **multi-pilih (checkbox)**; tombol Buka File/Folder aktif saat
  tepat 1 entri dipilih; Salin Link/Unduh ulang/Tambah ke Queue menerima
  banyak entri sekaligus.
- **Icon aplikasi** — `assets/yt-download.ico` (multi-resolusi 16–256 px)
  + generator `scripts/make_icon.py` (Pillow). Icon tampil di taskbar Windows,
  bukan lagi logo Python bawaan.
- **Tab ✅ Riwayat Unduhan (sukses)** — daftar video/audio yang berhasil
  diunduh (judul, waktu, tipe, path) dengan tombol **📂 Buka File** /
  **📁 Buka Folder** / **🗑 Bersihkan riwayat**. Disimpan di `history.json`
  (maks 500 entri, terbaru di depan).
- **Pemilih rentang playlist** — sebelum mengunduh playlist, pilih sebagian
  item saja: `5-10` (rentang), `1,3,7` (beberapa), `2-4,9,11-12` (campuran),
  atau kosong = semua. Berlaku di GUI (dialog) & CLI (prompt).
- **🍪 Cookies browser** — dropdown di GUI untuk memakai cookies login dari
  Chrome/Edge/Firefox/Brave/Opera/Vivaldi; perlu untuk video age-restricted
  atau yang butuh akun.
- **Persistensi settings** — preferensi GUI (resolusi, format, codec/kualitas
  audio, jeda queue, cookies) tersimpan di `settings.json` dan dipulihkan
  otomatis saat aplikasi dibuka lagi.
- **Clipboard pintar** — tombol **📋 Paste** + deteksi otomatis: saat jendela
  kembali fokus dan kolom URL kosong, URL YouTube di clipboard langsung diisi.
- **Notifikasi ringan** — saat unduhan selesai & jendela tidak fokus:
  bell + flash taskbar + prefix ✅/❌ di judul (tanpa dependency baru).

### Changed

- `download_video()` bertambah param opsional `cookies_from_browser` (tuple
  browser utk yt-dlp) & `result` (out-param berisi info + path file hasil).
- Unduhan memakai `extract_info(download=True)` — info final (setelah
  merge/ekstrak ffmpeg) dipakai mencatat path hasil ke riwayat.
- `.gitignore` menambah `history.json` & `settings.json` (artefak runtime).

### Fixed

- Konsistensi log playlist saat memakai rentang: nomor urut log mengikuti
  urutan unduhan (`seq`), bukan posisi asli di playlist.
- **Icon taskbar Windows** — window masih tampil dengan icon Python bawaan
  karena (a) taskbar mengelompokkan window ke grup `pythonw.exe` dan
  (b) entri ICO tersimpan sebagai PNG-compressed yang tidak dibaca Tk/taskbar.
  Fix: `SetCurrentProcessExplicitAppUserModelID` (ctypes, dipanggil sebelum
  window dibuat) + ICO disimpan dengan entri **BMP** (`bitmap_format="bmp"`)
  + icon dipasang ulang setelah window ter-map.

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

[2.3]: https://github.com/annayanami19/yt-downloader/compare/v2.2...v2.3
[2.2]: https://github.com/annayanami19/yt-downloader/compare/v2.1...v2.2
[2.1]: https://github.com/annayanami19/yt-downloader/compare/v2.0...v2.1
[2.0]: https://github.com/annayanami19/yt-downloader/compare/v1.0...v2.0
[1.0]: https://github.com/annayanami19/yt-downloader/releases/tag/v1.0
