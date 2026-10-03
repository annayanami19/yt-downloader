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
│  [➕ Tambah ke Queue] [⬇ Mulai Unduh] [Batalkan]           │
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
| Kolom URL | Input URL; **klik-kanan** → Paste / Copy / Pilih Semua; `Ctrl+A` pilih semua |
| **Cek Info** | Ambil metadata (judul/uploader/durasi) tanpa mengunduh — opsional |
| **Cakupan** | `🎬 Video ini saja` / `📂 Seluruh playlist` — muncul untuk URL watch+list |
| **Format** | `🎬 Video (MP4)` / `🎵 Audio (MP3)` |
| **Resolusi** | 360p/480p/720p/1080p/Best — tampil saat format Video |
| **Format audio** | MP3 · M4A (AAC) · Opus · Vorbis (OGG) · FLAC · ALAC · WAV — tampil saat format Audio |
| **Kualitas** | 320/256/192/128/96/64 kbps atau VBR q0/q2/q5 — nonaktif untuk lossless |
| **➕ Tambah ke Queue** | Masukkan URL + setelan terpilih sebagai item queue (tanpa akses network; duplikat ditolak) |
| **⬇ Mulai Unduh** | Mulai unduhan (single/playlist sesuai URL & cakupan) |
| **Batalkan** | Hentikan unduhan/queue berjalan (tidak dicatat sebagai gagal) |
| Baris **Total** | Progres batch keseluruhan + posisi item (`Item i/n` untuk playlist/queue) |
| Baris **File** | Progres video yang sedang berjalan + status fase ffmpeg |

## Tab

### ⚠ Riwayat Gagal

| Elemen | Fungsi |
|---|---|
| Daftar + checkbox | Pilih video gagal (judul, penanda `(single)`, percobaan) |
| **🔄 Muat ulang** | Baca ulang `failed-videos.json` |
| **⬇ Unduh ulang terpilih** | Unduh ulang video yang dicentang (maks 3×) |
| **⬇ Unduh ulang semua** | Unduh ulang semua entri |
| **🗑 Bersihkan riwayat** | Hapus `failed-videos.json` (hasil unduhan tidak disentuh) |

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
