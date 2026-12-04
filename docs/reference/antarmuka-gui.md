# Referensi: Antarmuka GUI

Daftar lengkap elemen antarmuka `yt_gui.py` (GUI HTML — pywebview/WebView2).
Untuk panduan pemakaian lihat [Tutorial](../tutorial/mulai-dari-nol.md) dan
[How-to](../how-to/playlist-dan-queue.md).

> Tampilan lama (CustomTkinter) tetap tersedia sebagai **fallback** lewat
> `legacy\YT-DOWNLOAD-GUI-LEGACY.bat` (`legacy/yt_gui_legacy.py`) — fiturnya sama.

---

## Tata letak jendela

```text
┌──────────────┬──────────────────────────────────────────────┐
│ ⬇ YT DOWNLOAD        [yt-dlp: ✔] [ffmpeg: ✔]  ← chip status │
│──────────────│──────────────────────────────────────────────│
│ ▶ Unduh      │  KARTU URL                                   │
│ ≡ Queue   (2)│   [ URL ............... ] [📋 Paste] [Cek Info]│
│ ✓ Riwayat (5)│   📎 Info video/playlist                     │
│ ! Gagal   (1)│   Cakupan / Format / Resolusi / opsi audio   │
│ ≡ Log        │   ▸ Opsi lanjutan (cookies & jaringan)       │
│──────────────│──────────────────────────────────────────────│
│ 🧰 Install   │  KARTU PROGRES                               │
│ 🔄 Update    │   Status: Siap.                              │
│ 📁 Buka      │   Total [████████░░░░] …  File [████░░░░] …  │
│ 🧹 Bersihkan │   [⬇ Mulai Unduh] [➕ Queue] [✖ Batalkan] [⏸] │
│ Uninstall    │                                              │
└──────────────┴──────────────────────────────────────────────┘
```

Navigasi lewat **sidebar kiri**: 6 halaman (Unduh, Queue, Riwayat, Gagal,
Log, Pengaturan) + grup tombol alat di bagian bawah sidebar. Badge angka di
Queue, Riwayat, dan Gagal menunjukkan jumlah item.

## Chip status (kanan atas)

| Elemen | Fungsi |
|---|---|
| Chip `yt-dlp …` | Status yt-dlp terpasang (`✔` hijau / `belum ada ✖` merah) |
| Chip `ffmpeg …` | Status ffmpeg (`✔` hijau / `✖` kuning) |

## Halaman Unduh

| Elemen | Fungsi |
|---|---|
| Kolom URL | Input URL; **📋 Paste** mengisi dari clipboard; URL YouTube di clipboard otomatis diisi saat jendela kembali fokus (bila kolom kosong); `Enter` = Cek Info |
| **Cek Info** | Ambil metadata (judul/uploader/durasi/track audio) tanpa mengunduh — opsional |
| Info box | 🎧/📂 hasil Cek Info (judul, uploader, durasi / jumlah video playlist) |
| **Cakupan** | `🎬 Video ini saja` / `📂 Seluruh playlist` — tampil untuk URL watch+list |
| **Format** | `🎬 Video (MP4)` / `🎵 Audio (MP3)` |
| **Resolusi** | 360p/480p/720p/1080p/Best — tampil saat format Video |
| **Format audio** | MP3 · M4A (AAC) · Opus · Vorbis (OGG) · FLAC · ALAC · WAV — tampil saat format Audio |
| **Kualitas** | 320/256/192/128/96/64 kbps atau VBR q0/q2/q5 — nonaktif untuk lossless; saat CBR dipilih, kualitas sumber otomatis dibatasi (`bestaudio[abr<=N]`) |
| **Volume** | `Mati (asli)` / `Normalisasi (Loudnorm)` — seragamkan volume ke -16 LUFS (EBU R128) |
| **Channel** | `Stereo (asli)` / `Mono` — mono menggabungkan kanal kiri-kanan |
| **Bahasa** | `Asli (auto)` / daftar track audio — pilih track utk video multi-bahasa; daftar terisi dari hasil Cek Info, dipilih per format_id persis |
| **Metadata & cover art** | Checkbox — tanam judul/artist/uploader + thumbnail sebagai cover |
| **Opsi lanjutan** (section lipat) | 🍪 Cookies — `Tidak ada` (default) / `Cookies tersimpan` (diatur & divalidasi di **Pengaturan**; terkunci sampai lolos validasi) + 🌐 Jaringan (Paksa IPv4 utk WARP) |
| **➕ Tambah ke Queue** | Masukkan URL + setelan terpilih sebagai item queue (tanpa akses network; duplikat ditolak) |
| **⬇ Mulai Unduh** | Mulai unduhan (single/playlist sesuai URL & cakupan) |
| **✖ Batalkan** | Hentikan unduhan/queue berjalan (tidak dicatat sebagai gagal) |
| **⏸ Jeda** | Jeda/lanjut kooperatif — berhenti di antara potongan file, antar video playlist & antar item queue (yt-dlp tidak mendukung pause mid-chunk) |
| Baris **Total** | Progres batch keseluruhan + posisi item (`Video 3/10 · 45%`) |
| Baris **File** | Progres video yang sedang berjalan + status fase ffmpeg |

> **Pemilih rentang playlist:** saat mengunduh playlist, muncul modal untuk
> memilih item: kosongkan = semua; `5-10` = rentang; `1,3,7` = beberapa;
> `2-4,9,11-12` = campuran.

## Halaman Queue

| Elemen | Fungsi |
|---|---|
| Daftar item | URL + label format per item; tombol ✖ hapus per-item |
| **⏱ Jeda antar video** | Nilai dasar 5/8/10/15/20/30/60 dtk — jeda acak 1–2×; minimal 5 dtk terkunci (dijaga backend) |
| **▶ Jalankan Queue (n)** | Proses semua item berurutan dalam satu klik |
| **🗑 Kosongkan Queue** | Hapus semua item (dengan konfirmasi) |

## Halaman Riwayat

Daftar unduhan **sukses** (dari `history.json`, terbaru di atas): judul,
waktu, tipe (`single`/`playlist`), format audio (bila ada), dan path file.

| Elemen | Fungsi |
|---|---|
| Checkbox | Pilih entri — **bisa banyak** sekaligus |
| **🔄 Muat ulang** | Baca ulang `history.json` |
| **📂 Buka File** | Buka file hasil di aplikasi default (aktif saat **tepat 1** entri dipilih) |
| **📁 Buka Folder** | Buka folder tempat file tersimpan di Explorer (aktif saat **tepat 1** entri dipilih) |
| **📋 Salin Link** | Salin URL entri terpilih ke clipboard — 1 entri: satu URL; banyak entri: satu URL per baris |
| **⬇ Unduh ulang** | Unduh ulang entri terpilih — **format bisa diganti**: modal pilih Video (resolusi apa pun) atau Audio (MP3/M4A/Opus/FLAC + kualitas). Contoh: video MP4 yang sudah ada → buat versi MP3-nya |
| **➕ Tambah ke Queue** | Masukkan entri terpilih kembali ke **Queue** (tanpa paste ulang URL), memakai format terakhir yang tercatat. Duplikat otomatis dilewati |
| **🗑 Bersihkan riwayat** | Hapus daftar riwayat (file hasil unduhan **tidak** disentuh) |

> 💡 **Alur khas:** "Video ini ternyata mau saya simpan sebagai MP3 juga" →
> halaman Riwayat → centang videonya → **⬇ Unduh ulang** → pilih 🎵 Audio MP3
> → Unduh ulang.
>
> 💡 **Alur khas 2:** "Saya mau unduh ulang beberapa video lama sekaligus" →
> centang beberapa entri → **➕ Tambah ke Queue** → halaman Queue →
> **▶ Jalankan Queue**.
>
> 💡 **Alur khas 3:** "Saya mau link video itu lagi" → centang entri →
> **📋 Salin Link** → tempel (Ctrl+V) di mana saja. Beberapa entri sekaligus =
> beberapa link, satu per baris.
>
> 💡 Unduhan ulang dari riwayat tetap **mencatat entri baru** di riwayat
> (unduhan lama tidak diubah/dihapus).

## Halaman Gagal

| Elemen | Fungsi |
|---|---|
| Daftar + checkbox | Pilih video gagal (judul, penanda `(single)`) |
| **🔄 Muat ulang** | Baca ulang `failed-videos.json` |
| **⬇ Unduh ulang terpilih** | Unduh ulang video yang dicentang (maks 3×/video) |
| **⬇ Unduh ulang semua** | Unduh ulang semua entri |
| **🗑 Bersihkan riwayat** | Hapus `failed-videos.json` (hasil unduhan tidak disentuh) |

## Halaman Log

Menampilkan log aktivitas aplikasi (maks ~500 baris terakhir di layar;
log harian tetap ditulis penuh ke `log/download.log` oleh core).

## Halaman Pengaturan

| Elemen | Fungsi |
|---|---|
| **Isi otomatis URL dari clipboard** | ON/OFF (bawaan ON) — saat window kembali fokus, URL YouTube di clipboard langsung mengisi kolom URL halaman Unduh; ketikan manual tidak pernah ditimpa; clipboard berisi teks non-URL diberi status penjelas |
| **Cookies login YouTube** | Tempel cookies (auto-detect: **Netscape cookies.txt** dari ekstensi "Get cookies.txt LOCALLY", atau **header** "name=value; ..." dari DevTools) → **🔍 Cek Cookies** — validasi lokal (instan, offline): wajib ada cookie login YouTube (SID / `__Secure-1PSID` / `__Secure-3PSID` / LOGIN_INFO) |
| Status cookies | ✔ Valid (N cookie) — bisa dipilih di halaman Unduh · ✖ alasan tidak valid · **🗑 Hapus Cookies** |
| Penyimpanan | `cookies.txt` di folder aplikasi — **lokal**, masuk `.gitignore`, isinya tidak pernah dicetak ke log/UI, dan tidak dikirim ke mana pun selain YouTube saat mengunduh |

> 💡 YouTube me-rotasi cookie sesi — ekspor dari browser yang tidak ikut
> dipakai browsing, dan perbarui cookies bila unduhan tiba-tiba minta login lagi.

## Tombol alat (sidebar bawah)

| Tombol | Fungsi |
|---|---|
| **🧰 Install Prasyarat** | Pasang yt-dlp + ffmpeg portable yang belum ada |
| **🔄 Update yt-dlp** | `pip install -U yt-dlp` |
| **📁 Buka Folder** | Buka `downloads/` di File Explorer |
| **🧹 Bersihkan Tampilan** | Kosongkan URL/info/log/progres — **file di disk tidak disentuh** |
| **Uninstall prasyarat** | Hapus komponen yang diinstall script (script & hasil unduhan aman) |

## Catatan perilaku

- Pekerjaan berat berjalan di **worker thread** (pola sama dgn GUI legacy);
  UI di-update lewat **event batch** — semua event dikumpulkan lalu dikirim
  ke tampilan dalam SATU panggilan per ~80 ms (ringan, bukan polling HTTP).
- Setelah selesai, bar berhenti di **100%** dan baru direset saat unduhan
  berikutnya dimulai.
- Fase ffmpeg (merge/ekstrak MP3) tanpa persen ditandai status + baris File
  berputar (animasi indeterminate) — supaya tidak terlihat macet di ujung
  unduhan; baris Total tetap deterministik.
- Menutup jendela saat ada pekerjaan berjalan akan memunculkan modal
  konfirmasi; proses dibatalkan & settings tetap tersimpan bila dilanjutkan.
- **Notifikasi selesai:** bell + flash taskbar + prefix ✅/❌ di judul
  window + toast di pojok — hasil unduhan tak terlewat walau user sedang
  tidak melihat window.
- **Settings tersimpan** (`settings.json`): resolusi, format, codec/kualitas,
  volume (normalisasi), channel, metadata & cover art, jeda queue, cookies,
  dan mode jaringan — dipulihkan otomatis saat aplikasi dibuka.
- **Tema gelap modern** — vanilla HTML/CSS/JS di folder `ui/` (tanpa
  framework, tanpa CDN, total <150 KB); ditampilkan via pywebview memakai
  WebView2 (runtime bawaan Windows 10/11 — tanpa browser bundel).
- **Icon aplikasi** dimuat dari `assets/yt-download.ico` (parameter `icon`
  di `webview.start`). Aplikasi juga men-set **AppUserModelID**
  (`AnnaYanami.YTDownload.3`) sebelum window dibuat, supaya taskbar Windows
  menampilkan icon aplikasi ini — bukan icon Python bawaan `pythonw.exe`.
  Bila file icon tidak ada, aplikasi tetap jalan dengan icon default.
  > Catatan: bila icon di taskbar masih terlihat lama, itu **cache icon
  > Windows** — coba: tutup semua jendela aplikasi, restart Explorer
  > (Task Manager → Windows Explorer → Restart), atau logout/login sekali.
