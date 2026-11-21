# Referensi: Antarmuka GUI

Daftar lengkap elemen antarmuka `yt_gui.py` (CustomTkinter).
Untuk panduan pemakaian lihat [Tutorial](../tutorial/mulai-dari-nol.md) dan
[How-to](../how-to/playlist-dan-queue.md).

---

## Tata letak jendela

```text
┌────────────────────────────────────────────────────────────┐
│ ⬇ YT DOWNLOAD                  [yt-dlp: ✔] [ffmpeg: ✔]     │  ← Header + chip status
├────────────────────────────────────────────────────────────┤
│ KARTU UNDUHAN                                              │
│  [ URL ...................... ] [Cek Info]                 │
│  📎 Info akan tampil di sini setelah URL dicek…            │
│  Cakupan: [🎬 Video ini saja ▾]   Format: [🎬 Video (MP4) ▾]│
│  Resolusi: [720p ▾]    (baris audio muncul bila Audio)     │
│  [➕ Tambah ke Queue] [⬇ Mulai Unduh] [Batalkan] [⏸ Jeda]   │
│  Status: Siap.                                             │
│  Total [████████░░░░] …    File [██████░░░░░░] …           │  ← Bar progres
├────────────────────────────────────────────────────────────┤
│ TAB: [⚠ Riwayat Gagal] [📜 Log] [📋 Queue]                  │
├────────────────────────────────────────────────────────────┤
│ [🧰 Install Prasyarat] [🔄 Update yt-dlp] [📁 Buka Folder] │  ← Footer
│ [🧹 Bersihkan Tampilan] [Uninstall prasyarat]              │
└────────────────────────────────────────────────────────────┘
```

## Header

| Elemen | Fungsi |
|---|---|
| Chip `yt-dlp: …` | Status yt-dlp terpasang (`✔` hijau / `belum ada ✖` merah) |
| Chip `ffmpeg: …` | Status ffmpeg (`✔` hijau / `✖` kuning) |

## Kartu unduhan

| Elemen | Fungsi |
|---|---|
| Kolom URL | Input URL; **klik-kanan** → Paste / Copy / Pilih Semua; `Ctrl+A` pilih semua; URL YouTube di clipboard otomatis diisi saat jendela kembali fokus (bila kolom kosong) |
| **📋 Paste** | Tempel isi clipboard ke kolom URL sekali klik |
| **Cek Info** | Ambil metadata (judul/uploader/durasi) tanpa mengunduh — opsional |
| **Cakupan** | `🎬 Video ini saja` / `📂 Seluruh playlist` — muncul untuk URL watch+list |
| **Format** | `🎬 Video (MP4)` / `🎵 Audio (MP3)` |
| **Resolusi** | 360p/480p/720p/1080p/Best — tampil saat format Video |
| **Format audio** | MP3 · M4A (AAC) · Opus · Vorbis (OGG) · FLAC · ALAC · WAV — tampil saat format Audio |
| **Kualitas** | 320/256/192/128/96/64 kbps atau VBR q0/q2/q5 — nonaktif untuk lossless; saat CBR dipilih, kualitas sumber otomatis dibatasi (`bestaudio[abr<=N]`) |
| **Volume** | `Mati (asli)` / `Normalisasi (Loudnorm)` — seragamkan volume ke -16 LUFS (EBU R128) — baris kedua opsi audio |
| **Channel** | `Stereo (asli)` / `Mono` — mono menggabungkan kanal kiri-kanan |
| **Bahasa** | `Asli (auto)` / daftar track audio (`en — Original`, `en — Dubbed`, …) — pilih track utk video multi-bahasa; daftar terisi dari hasil Cek Info, dipilih per format_id persis |
| **Metadata & cover art** | Checkbox — tanam judul/artist/uploader + thumbnail sebagai cover (MP3/M4A/dll.) |
| **🍪 Cookies** | `Tidak ada` / Chrome / Edge / Firefox / Brave / Opera / Vivaldi — pakai cookies login browser utk video age-restricted/butuh akun |
| **➕ Tambah ke Queue** | Masukkan URL + setelan terpilih sebagai item queue (tanpa akses network; duplikat ditolak) |
| **⬇ Mulai Unduh** | Mulai unduhan (single/playlist sesuai URL & cakupan) |
| **Batalkan** | Hentikan unduhan/queue berjalan (tidak dicatat sebagai gagal) |
| **⏸ Jeda** | Jeda/lanjut kooperatif — berhenti di antara potongan file, antar video playlist & antar item queue (yt-dlp tidak mendukung pause mid-chunk) |
| Baris **Total** | Progres batch keseluruhan + posisi item (`Item i/n` untuk playlist/queue) |
| Baris **File** | Progres video yang sedang berjalan + status fase ffmpeg |

> **Pemilih rentang playlist:** saat mengunduh playlist, muncul dialog untuk
> memilih item: kosongkan = semua; `5-10` = rentang; `1,3,7` = beberapa;
> `2-4,9,11-12` = campuran.

## Tab

### ⚠ Riwayat Gagal

| Elemen | Fungsi |
|---|---|
| Daftar + checkbox | Pilih video gagal (judul, penanda `(single)`, percobaan) |
| **🔄 Muat ulang** | Baca ulang `failed-videos.json` |
| **⬇ Unduh ulang terpilih** | Unduh ulang video yang dicentang (maks 3×) |
| **⬇ Unduh ulang semua** | Unduh ulang semua entri |
| **🗑 Bersihkan riwayat** | Hapus `failed-videos.json` (hasil unduhan tidak disentuh) |

### ✅ Riwayat Unduhan

Daftar unduhan **sukses** (dari `history.json`, terbaru di atas): judul,
waktu, tipe (`single`/`playlist`), format audio (bila ada), dan path file.

| Elemen | Fungsi |
|---|---|
| Checkbox | Pilih entri — **bisa banyak** sekaligus |
| **🔄 Muat ulang** | Baca ulang `history.json` |
| **📂 Buka File** | Buka file hasil di aplikasi default (aktif saat **tepat 1** entri dipilih) |
| **📁 Buka Folder** | Buka folder tempat file tersimpan di Explorer (aktif saat **tepat 1** entri dipilih) |
| **📋 Salin Link** | Salin URL entri terpilih ke clipboard — 1 entri: satu URL; banyak entri: satu URL per baris |
| **⬇ Unduh ulang** | Unduh ulang entri terpilih — **format bisa diganti**: dialog pilih Video (resolusi apa pun) atau Audio (MP3/M4A/Opus/FLAC + kualitas). Contoh: video MP4 yang sudah ada → buat versi MP3-nya |
| **➕ Tambah ke Queue** | Masukkan entri terpilih kembali ke **📋 Queue** (tanpa paste ulang URL), memakai format terakhir yang tercatat. Duplikat otomatis dilewati |
| **🗑 Bersihkan riwayat** | Hapus daftar riwayat (file hasil unduhan **tidak** disentuh) |

> 💡 **Alur khas:** "Video ini ternyata mau saya simpan sebagai MP3 juga" →
> buka tab ✅ Riwayat Unduhan → centang videonya → **⬇ Unduh ulang** →
> pilih 🎵 Audio MP3 → Unduh ulang.
>
> 💡 **Alur khas 2:** "Saya mau unduh ulang beberapa video lama sekaligus" →
> centang beberapa entri → **➕ Tambah ke Queue** → tab Queue →
> **▶ Jalankan Queue**.
>
> 💡 **Alur khas 3:** "Saya mau link video itu lagi" (kirim ke teman / simpan
> di catatan / tempel di tempat lain) → centang entri → **📋 Salin Link** →
> tempel (Ctrl+V) di mana saja. Beberapa entri sekaligus = beberapa link,
> satu per baris.
>
> 💡 Unduhan ulang dari riwayat tetap **mencatat entri baru** di riwayat
> (unduhan lama tidak diubah/dihapus).

### 📜 Log

Menampilkan log aktivitas aplikasi (log harian tetap ditulis ke
`log/download.log` oleh core).

### 📋 Queue

| Elemen | Fungsi |
|---|---|
| Daftar item | URL + label format per item; tombol ✖ hapus per-item |
| **⏱ Jeda antar video** | Nilai dasar 5/8/10/15/20/30/60 dtk — jeda acak 1–2×; minimal 5 dtk terkunci |
| **▶ Jalankan Queue (n)** | Proses semua item berurutan dalam satu klik |
| **🗑 Kosongkan Queue** | Hapus semua item (dengan konfirmasi) |

## Footer

| Tombol | Fungsi |
|---|---|
| **🧰 Install Prasyarat** | Pasang yt-dlp + ffmpeg portable yang belum ada |
| **🔄 Update yt-dlp** | `pip install -U yt-dlp` |
| **📁 Buka Folder Unduhan** | Buka `downloads/` di File Explorer |
| **🧹 Bersihkan Tampilan** | Kosongkan URL/info/log/progres — **file di disk tidak disentuh** |
| **Uninstall prasyarat** | Hapus komponen yang diinstall script (script & hasil unduhan aman) |

## Catatan perilaku

- Pekerjaan berat berjalan di **worker thread**; UI di-update lewat
  `queue.Queue` + polling `after()` (aman dari aturan single-thread Tkinter).
- Setelah selesai, bar berhenti di **100%** dan baru direset saat unduhan
  berikutnya dimulai.
- Fase ffmpeg (merge/ekstrak MP3) tanpa persen ditandai status + baris File
  berputar — supaya tidak terlihat macet di ujung unduhan.
- Menutup jendela saat ada pekerjaan berjalan akan memunculkan konfirmasi.
- **Notifikasi selesai:** bila jendela sedang tidak fokus → bell + flash
  taskbar + prefix ✅/❌ di judul; dialog hasil tetap muncul.
- **Settings tersimpan** (`settings.json`): resolusi, format, codec/kualitas,
  volume (normalisasi), channel, metadata & cover art
  audio, jeda queue, dan cookies — dipulihkan otomatis saat aplikasi dibuka.
- **Icon aplikasi** dimuat dari `assets/yt-download.ico` (di-generate oleh
  `scripts/make_icon.py`; entri **BMP** multi-resolusi — dibaca andal oleh
  Tk & taskbar). Aplikasi juga men-set **AppUserModelID**
  (`AnnaYanami.YTDownload.2`) sebelum window dibuat, supaya taskbar Windows
  menampilkan icon aplikasi ini — bukan icon Python bawaan `pythonw.exe`.
  Bila file icon tidak ada, aplikasi tetap jalan dengan icon default.
  > Catatan: bila icon di taskbar masih terlihat lama, itu **cache icon
  > Windows** — coba: tutup semua jendela aplikasi, restart Explorer
  > (Task Manager → Windows Explorer → Restart), atau logout/login sekali.
