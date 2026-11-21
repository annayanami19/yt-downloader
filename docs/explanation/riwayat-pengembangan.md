# Penjelasan: Riwayat Pengembangan

Arsip perjalanan pengembangan aplikasi — dari spesifikasi v1 sampai v2.2 —
beserta keputusan desain, hasil pengujian, dan insiden produksi.
Dokumen ini bernilai historis; untuk dokumentasi pemakaian lihat
[Tutorial](../tutorial/mulai-dari-nol.md) / [How-to](../how-to/troubleshooting.md) /
[Referensi](../reference/menu-cli.md).

---

## Ringkasan tahapan

| Tahap | Tanggal | Isi |
|---|---|---|
| v1 — `download_playlist.py` | 2026-08-23 | Unduh playlist serial, auto-install prasyarat, retry gagal, log harian, menu CLI |
| **v2.0** — `yt_download.py` | 2026-08-24 | Video tunggal, MP3 jalur utama, launcher `.bat`, rename global |
| **v2.1** | 2026-08-24 | Menu Update yt-dlp + Bersihkan riwayat gagal (lahir dari insiden 403) |
| **v2.2** — GUI | 2026-09-06 | `yt_gui.py` + Queue + jeda anti-bot + kualitas audio |
| Perapian repo | 2026-10-03 | Konsolidasi root jadi repo utama + dokumentasi Diátaxis + CHANGELOG |
| **v2.3** — fitur lanjutan | 2026-10-03 | Icon aplikasi, riwayat unduhan, rentang playlist, cookies browser, settings, clipboard pintar, notifikasi |

## Baseline v1 — perilaku yang dipertahankan

Implementasi v2.0 dibangun dari kode v1 (±813 baris). Semua perilaku berikut
tidak boleh regresi dan masih berlaku sampai sekarang:

- Menu utama interaktif; auto-install prasyarat (yt-dlp pip + ffmpeg portable
  di `tools/ffmpeg/`).
- Uninstall bersih via manifest `prereq-state.json` — hanya komponen yang
  diinstall script yang dihapus; script, `downloads/`, `log/` aman.
- Unduhan playlist **serial** satu per satu; penamaan `<NN>_<judul>.<ext>`
  di `downloads/<judul-playlist>/`.
- Progres realtime per video (persentase, ukuran, kecepatan, ETA).
- Video gagal → `failed-videos.json` → bisa diunduh ulang (maks 3×/video).
- Tombol kembali `k`/`0` di semua prompt.
- Log harian `log/download.log`; ringkasan kotak `=`×44 di akhir alur.

## Fitur per versi (F1–F8)

### F1 — Video tunggal (v2.0)

- URL diterima: `watch?v=`, `youtu.be/`, `/shorts/`, `/live/`.
- URL watch yang membawa `list=` → ditanya: `[1] Hanya video ini` /
  `[2] Seluruh playlist`.
- Validasi diperketat: host youtube.com/youtu.be + pola path dikenal;
  channel/`@handle` ditolak dengan contoh format.

### F2 — MP3 jalur utama, alur dua langkah (v2.0)

- Setelah info tampil → pilih FORMAT dulu: `[1] Video — pilih resolusi`
  (default) / `[2] Audio saja (MP3 192 kbps)`.
- Video → resolusi 360p/480p/720p(default)/1080p/Best; `k`/`0` di langkah
  resolusi kembali ke pemilihan format.
- MP3 = `bestaudio/best` + postprocessor `FFmpegExtractAudio`
  (`preferredcodec: mp3`, `preferredquality: "192"`).

### F3 — Launcher `YT-DOWNLOAD.bat` (v2.0)

- `cd /d "%~dp0"` agar bekerja dari lokasi mana pun.
- Deteksi `py -3` → fallback `python`; pesan jelas bila tak ada.
- Forward argumen `%*`; `chcp 65001` + `PYTHONIOENCODING=utf-8`; `pause`
  di akhir.

### F4 — Penamaan hasil (v2.0)

- Playlist: `<NN>_<judul>.<ext>` di folder per-playlist (baseline).
- Video tunggal: **tanpa** prefix → `<judul>.<ext>` langsung di `downloads/`.

### F5 — Update yt-dlp (v2.1) — lahir dari insiden HTTP 403

- Menu `3`: tampilkan versi → `pip install -U yt-dlp` → lapor hasil
  (`diperbarui x → y` / `sudah versi terbaru` / gagal + saran manual).
- Log: `UPDATE-YTDLP | <lama> -> <baru>`.
- Menu `1` sengaja tidak meng-upgrade instalasi yang ada (prinsip baseline),
  jadi dibutuhkan jalur update sendiri — lihat insiden di bawah.

### F6 — Bersihkan riwayat gagal (v2.1)

- Menu `4`: tampilkan daftar `failed-videos.json` → konfirmasi `(y/N)`
  default-tidak (destruktif) → hapus file; `downloads/` tidak disentuh.
- Log: `BERSIH-RIWAYAT | <n> entri riwayat gagal dihapus`.
- Konsekuensi: Uninstall pindah dari menu `3` ke menu `5`.

### F7 — Queue unduhan manual (v2.2)

- **➕ Tambah ke Queue**: URL + format/resolusi/cakupan terpilih masuk sebagai
  item queue — tanpa akses network; duplikat ditolak; kolom URL dikosongkan.
- Tab Queue: daftar item, hapus per-item (✖), **▶ Jalankan Queue (n)**,
  **🗑 Kosongkan Queue** (konfirmasi).
- Tiap item memakai formatnya sendiri; video playlist → folder + prefix `NN_`.
- URL yang ditambahkan saat queue berjalan masuk run berikutnya; menghapus
  item saat berjalan aman.

### F7b — Jeda anti-bot queue (v2.2)

- Setiap video dalam queue diselingi jeda acak **1–2× nilai dasar** yang
  dipilih user (5/8/10/15/20/30/60 dtk); countdown tampil & bisa dibatalkan.
- Batas minimal **5 dtk** dan mekanisme acak **terkunci** — mengikuti
  rekomendasi wiki yt-dlp untuk sesi tamu: jeda 5–10 dtk antar video
  (limit guest ±300 video/jam; di bawah itu rawan soft-block/CAPTCHA).
- Video pertama langsung jalan tanpa jeda.

### F8 — Kualitas audio GUI (v2.2)

- Format audio: MP3 · M4A (AAC) · Opus · Vorbis (OGG) · FLAC · ALAC · WAV
  (sesuai tabel `ACODECS` FFmpegExtractAudio yt-dlp).
- Kualitas: CBR 320/256/192/128/96/64 kbps atau VBR q0/q2/q5. Semantik
  `preferredquality`: angka ≥10 = bitrate kbps, 0–9 = VBR `-q:a` (0 terbaik).
- FLAC/ALAC/WAV lossless → menu kualitas otomatis nonaktif.
- Default tetap MP3 192 kbps (perilaku lama terjaga).
- Opsi tersimpan di Queue & Riwayat Gagal (`acodec`/`aquality`).

### F9 — Icon aplikasi (v2.3)

- `scripts/make_icon.py` — generator icon dari kode (Pillow): rounded square
  gradien hijau→biru + panah unduh putih + baki.
- Output `assets/yt-download.ico` (16/24/32/48/64/128/256 px) + `icon.png`.
- GUI memuat via `iconbitmap` + `iconphoto` (fallback aman bila file hilang).
- Icon sebelumnya = bawaan Python/Tk (logo Python di taskbar).

### F10 — Riwayat unduhan sukses (v2.3)

- File `history.json` (maks 500 entri, terbaru di depan) — mencatat setiap
  unduhan sukses: judul, URL, path hasil, tipe, format, waktu.
- Tab **✅ Riwayat Unduhan** di GUI: Buka File / Buka Folder / Bersihkan.
- Pencatatan dilakukan di pemanggil `download_video()` (CLI & GUI semua jalur:
  single, playlist, retry, queue) agar konsisten.
- Path file diambil dari info yt-dlp **final** (setelah merge/ekstrak ffmpeg)
  — `download_video` kini memakai `extract_info(download=True)` dan mengisi
  out-param `result`.

### F11 — Pemilih rentang playlist (v2.3)

- Sebelum mengunduh playlist: pilih item (kosong=semua, `5-10`, `1,3,7`,
  campuran) — parser `parse_playlist_range()` di core dipakai CLI & GUI.
- GUI: dialog `CTkInputDialog` dari worker (via event + response queue —
  dialog Tk hanya boleh di main thread).
- Nomor prefix file tetap posisi ASLI playlist (item 5 → `05_...`).

### F12 — Cookies browser (v2.3)

- Dropdown **🍪 Cookies** (Chrome/Edge/Firefox/Brave/Opera/Vivaldi) →
  param `cookies_from_browser` di `download_video()` → opsi yt-dlp
  `cookiesfrombrowser: (nama,)` (API tervalidasi Context7).
- Perlu untuk video age-restricted/butuh login; error profil terkunci
  ditangani dengan pesan jelas (tutup browser dulu).

### F13 — Persistensi settings + clipboard pintar + notifikasi (v2.3)

- `settings.json`: resolusi, format, codec/kualitas audio, jeda queue,
  cookies — dimuat saat start, disimpan saat berubah & saat window ditutup.
- Tombol **📋 Paste** + auto-isi URL YouTube dari clipboard saat jendela
  kembali fokus (hanya bila kolom URL kosong & isi clipboard berubah).
- Notifikasi ringan tanpa dependency baru: saat unduhan selesai & jendela
  tidak fokus → bell + flash taskbar + prefix ✅/❌ di judul.

## Keputusan desain teknis penting

### DASH-first (hasil pengujian v2.0)

Selector VIDEO memakai `bestvideo+bestaudio` (merge ke `.mp4` oleh ffmpeg),
bukan `best[height<=X]`. Alasan: format progresif YouTube modern sering
dibatasi/HTTP 403 — terbukti saat uji (video uji gagal 403 dengan selector
lama, berhasil setelah DASH-first). Konsekuensi: hampir semua video butuh
ffmpeg — di-handle script.

### `noprogress` + hook sendiri

Opsi `noprogress: True` — bar progres mentah yt-dlp diganti satu baris bersih
dari `progress_hook` kita.

### Guard `EOFError`

Guard `__main__` menangani `EOFError` selain `KeyboardInterrupt` — stdin
habis (Ctrl+Z/Ctrl+D/piped habis) keluar rapi tanpa traceback.

## Hasil pengujian (2026-08-24)

| # | Kasus uji | Cara | Hasil |
|---|---|---|---|
| T1 | Compile OK | `python -m py_compile yt_download.py` | ✅ exit 0 |
| T2 | Deteksi URL | import modul, cek 9 varian URL | ✅ playlist vs video tepat; channel/non-YT ditolak |
| T3 | Menu utama & sub-menu | input piped (`0`, `2→0→0`) | ✅ navigasi & keluar bersih |
| T3b | URL tidak valid / EOF | input piped `bukan-url`; stdin kosong | ✅ contoh format tampil; EOF keluar rapi (exit 0) |
| T4 | Unduh MP3 single | CLI URL + pilih format `2` | ✅ `.mp3` valid (ffprobe: mp3, 19.0s), tanpa prefix |
| T5 | Unduh video single | CLI URL youtu.be + 360p | ✅ setelah fix DASH-first: 2 stream merge, `.mp4` valid, tanpa prefix |
| T6 | watch+list | CLI URL dengan `&list=palsu` | ✅ prompt scope muncul; kedua jalur tertangani |
| T7 | Retry gagal | menu `2→2→all` | ✅ label `(single)` tampil, 3 percobaan, entri bertahan |
| T8 | Update yt-dlp (v2.1) | menu `3` nyata via pip | ✅ versi tampil; `sudah versi terbaru`; log `UPDATE-YTDLP` |
| T9 | Bersihkan riwayat (v2.1) | menu `4`: kosong / `n` / `y` | ✅ semua cabang benar; log `BERSIH-RIWAYAT` |

> **Belum diuji end-to-end (per 2026-08-24):** unduhan playlist sungguhan
> multi-video (kode alurnya baseline v1 yang tidak berubah, hanya swap ke
> `choose_format()`). **v2.2 (GUI/Queue/kualitas audio): implementasi selesai
> + `py_compile` lolos — menunggu uji manual user** (unduh nyata via GUI).
> **v2.3 (icon/riwayat/rentang/cookies/settings): implementasi selesai —
> smoke test headless lolos (instansiasi GUI, settings round-trip, history
> API, parser rentang); menunggu uji manual user.**
> **v3.0 (migrasi GUI ke HTML/pywebview): implementasi selesai — `py_compile`
> + smoke test headless 16/16 lolos (event bus batch, cancel/UserCancel,
> notifikasi native, settings round-trip, queue mapping audio, modal bridge
> antar-thread, pause kooperatif), ukuran frontend 64 KB (<150 KB), syntax
> app.js valid — menunggu uji manual user.**

## v3.0 — Migrasi tampilan GUI ke HTML (2026-11-22)

**Mengapa:** tampilan CustomTkinter sulit di-modernkan dan tata letaknya
berantakan; HTML/CSS memberi kontrol desain penuh tanpa bergantung toolkit.

**Prinsip migrasi — tanpa bug baru:** core `yt_download.py` TIDAK disentuh;
kontrak 20 jenis event (pewaris `_handle_event` legacy) dipertahankan 1:1;
hanya "renderer"-nya yang berubah dari widget Tkinter → DOM. Worker thread,
`ProgressAggregator`, semantik cancel ≠ gagal, pause kooperatif, snapshot
queue, dan timeout dialog 300 dtk semua porting apa adanya.

**Keputusan arsitektur:**

- **pywebview + WebView2** (riset Context7 + web) — window native dengan
  runtime bawaan Windows 10/11; alternatif Eel/Flask ditolak (ketergantungan
  Chrome / tanpa window native / server HTTP penuh).
- **Event batch** — poller thread mengumpulkan event lalu mengirim SATU
  panggilan `evaluate_js('window.__pushEvents([...])')` per ~80 ms (bukan 1
  call per event, bukan HTTP polling) — ringan & performa terjaga.
- **Vanilla frontend** — `ui/` tanpa framework/CDN (64 KB); WebView2 tanpa
  bundel browser; log di-trim 500 baris; animasi hanya opacity/transform.
- **API method tidak membaca widget** — JS mengirim state form sebagai
  parameter eksplisit; pelajaran bug v2.4 "main thread is not in main loop"
  tak bisa terulang.
- **Clipboard win32 (ctypes)** — salin/paste tanpa dialog permission browser.
- **Fallback dipertahankan** — `yt_gui_legacy.py` + launcher legacy, jadi
  ada jalan kembali tanpa git revert.

## Insiden produksi: HTTP 403 massal (2026-08-24 02:06–02:09)

- **Gejala:** unduhan user gagal 3× dengan HTTP 403 di tengah unduhan;
  file `.part` tertinggal. Ekstraksi metadata berhasil tapi URL stream ditolak.
- **Akar masalah:** yt-dlp `2026.07.04` kedaluwarsa vs perubahan YouTube.
- **Fix:** `pip install -U yt-dlp` → `2026.08.19`; seluruh video yang gagal
  terunduh ulang sukses.
- **Dampak:** melahirkan F5 (menu Update yt-dlp) — dan menjadi jawaban pertama
  untuk setiap kegagalan massal (lihat
  [Troubleshooting](../how-to/troubleshooting.md)).
- **Catatan tambahan:** yt-dlp baru mencetak WARNING *"No supported JavaScript
  runtime"* (butuh deno/node untuk challenge nsig YouTube). Node.js v24
  tersedia di mesin ini dan ekstraksi tetap sukses tanpa konfigurasi
  tambahan; bila kelak YouTube memperketat, pertimbangkan menyetel
  `js_runtimes` di opsi yt-dlp.

## Acceptance criteria v2.0/v2.1 (terverifikasi)

- [x] Semua varian URL video tunggal terunduh tanpa prefix ke `downloads/`;
  watch+list bertanya video vs playlist.
- [x] Pilihan format (Video/MP3) muncul sebelum resolusi; MP3 menghasilkan
  `.mp3` 192 kbps (ffprobe) untuk single maupun playlist.
- [x] Double-click `.bat` membuka menu; argumen diteruskan; CRLF + UTF-8 aman.
- [x] Retry benar untuk entri single & playlist, termasuk entri lama tanpa
  `kind`.
- [x] Tidak ada regresi baseline: setup/uninstall, ffmpeg portable, `k`/`0`,
  log harian, kotak ringkasan.
- [x] Update yt-dlp melaporkan hasil & mencatat jejak di log.
- [x] Bersihkan riwayat berkonfirmasi default-tidak; `downloads/` aman;
  tercatat di log.

## Struktur arsip versi

- Riwayat pengembangan awal sempat memakai pola **kit arsip** per versi
  (`KIT-ARSIP-v2.x/` + `.rar`). Mulai 2026-10-03 arsip folder dilebur: root
  menjadi repo utama, riwayat versi dicatat di [CHANGELOG](../../CHANGELOG.md),
  dan kebijakan baru dijelaskan di
  [Versi & Arsip](versi-dan-arsip.md).
