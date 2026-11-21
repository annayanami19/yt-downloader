# Tutorial: Mulai dari Nol

Panduan langkah demi langkah untuk kamu yang **belum pernah** memakai
YT DOWNLOAD. Ikuti berurutan dari atas; di akhir kamu akan berhasil
mengunduh video YouTube pertama.

Estimasi waktu: **±10 menit** (termasuk instalasi Python bila belum ada).

---

## 1. Pastikan Python sudah terpasang

Buka **Command Prompt** (tekan `Win + R`, ketik `cmd`, Enter) dan jalankan:

```bat
py -3 --version
```

- **Muncul** seperti `Python 3.12.4` → lanjut ke langkah 2. ✅
- **Tidak muncul / error** → Python belum ada:
  1. Buka <https://www.python.org/downloads/> dan unduh Python 3.9+.
  2. Saat instalasi, **centang** ☑ *"Add python.exe to PATH"*.
  3. Tutup Command Prompt, buka lagi, ulangi `py -3 --version`.

> 💡 Belum pernah pakai Command Prompt? Cukup buka lewat `Win + R` → `cmd`.
> Untuk menjalankan aplikasi kita tidak perlu Command Prompt — ini hanya
> untuk memastikan Python terpasang.

## 2. Buka aplikasinya

Masuk ke folder YT DOWNLOAD, lalu **double-click**:

| Launcher | Tampilan | Untuk siapa |
|---|---|---|
| `YT-DOWNLOAD-GUI.bat` | Jendela grafis | **Disarankan** — lebih nyaman, ada Queue |
| `YT-DOWNLOAD.bat` | Jendela hitam menu teks | Kalau GUI tidak jalan / suka CLI |

Saat pertama kali dibuka, GUI akan otomatis memasang tampilan
(customtkinter) — tunggu sebentar, itu hanya sekali.

## 3. Pasang prasyarat (sekali saja)

Di GUI: klik tombol **🧰 Install Prasyarat** di bagian bawah jendela.
Di CLI: pilih menu `1` lalu Enter.

Proses ini mengunduh:

- `yt-dlp` — mesin pengunduh video (via pip),
- `ffmpeg` + `ffprobe` portable — untuk menggabungkan video+audio dan
  mengekstrak MP3 (otomatis di Windows).

Tunggu sampai selesai. Ini **hanya perlu dilakukan sekali**; setelah itu
langsung bisa unduh.

> ✔ Tanda berhasil: chip di pojok atas GUI berubah jadi `yt-dlp ✔` dan
> `ffmpeg ✔`.

## 4. Unduh video pertamamu

1. Buka video YouTube di browser, **copy URL-nya** (mis.
   `https://www.youtube.com/watch?v=...`).
2. Di GUI, **paste** ke kolom URL (klik kanan → Paste, atau `Ctrl+V`).
3. Biarkan format **🎬 Video (MP4)** dan resolusi **720p** (default).
4. Klik **⬇ Mulai Unduh**.

Kamu akan melihat bar progres bergerak: persen, kecepatan, dan ETA.
Kalau video di YouTube memakai format terpisah (umum), baris status akan
menampilkan *"Menggabungkan video + audio (ffmpeg)"* di akhir — itu normal.

5. Setelah selesai, klik **📁 Buka Folder Unduhan** — video kamu ada di
   folder `downloads/`.

🎉 **Selamat!** Kamu sudah berhasil mengunduh video pertama.

## 5. Langkah berikutnya

Sekarang kamu bisa:

- **Unduh audio saja** (MP3) → [How-to: Audio & Kualitas](../how-to/audio-dan-kualitas.md)
- **Kumpulkan banyak URL lalu unduh sekaligus** → [How-to: Playlist & Queue](../how-to/playlist-dan-queue.md)
- **Pakai menu teks (CLI)** → [Referensi: Menu & CLI](../reference/menu-cli.md)
- **Ada error?** → [How-to: Troubleshooting](../how-to/troubleshooting.md)

> Kalau nanti semua unduhan mendadak gagal, hal pertama yang dicoba:
> **Update yt-dlp** (tombol di bawah sidebar GUI / menu `3` di CLI). YouTube sering
> berubah dan versi lama akan ditolak.
