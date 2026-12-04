# How-to: Troubleshooting

Solusi untuk masalah yang paling sering terjadi. Asumsinya kamu sudah pernah
memakai aplikasinya (kalau belum, mulai dari
[Tutorial: Mulai dari Nol](../tutorial/mulai-dari-nol.md)).

---

## Semua unduhan gagal mendadak (HTTP 403)

**Gejala:** unduhan yang tadinya lancar tiba-tiba gagal semua dengan
`HTTP Error 403: Forbidden`, biasanya di tengah unduhan dan menyisakan file
`.part`. Video satu playlist gagal beruntun.

**Penyebab:** YouTube mengubah cara menyajikan video; versi yt-dlp-mu
kedaluwarsa dan URL stream-nya ditolak.

**Solusi:**

1. Jalankan **Update yt-dlp** — GUI: tombol `🔄 Update yt-dlp` di bawah
   sidebar; CLI: menu `3`.
2. Tunggu sampai laporan *"diperbarui x → y"* atau *"sudah versi terbaru"*.
3. Unduh ulang video yang gagal — GUI: halaman **Gagal** → *Unduh ulang
   semua*; CLI: menu `2` → `2`.

> 📌 Ini penyebab paling umum kegagalan massal. Kalau semua unduhan gagal,
> **update yt-dlp dulu** sebelum menelusuri hal lain.

## "Python tidak ditemukan" saat membuka launcher

**Gejala:** jendela hitam muncul sebentar dan menampilkan pesan
`[X] Python tidak ditemukan di sistem ini.`

**Solusi:**

1. Install Python 3.9+ dari <https://www.python.org/downloads/>.
2. Saat instalasi, **centang** ☑ *"Add python.exe to PATH"*.
3. Tutup semua jendela Command Prompt yang terbuka, lalu buka launcher lagi.

Verifikasi cepat: `py -3 --version` di Command Prompt harus menampilkan versi.

## Merge/MP3 error — diminta ffmpeg

**Gejala:** unduhan selesai tapi gagal saat menyatukan video+audio
(`Merger` error) atau saat mengekstrak MP3 (`ffmpeg not found`).

**Penyebab:** ffmpeg belum terpasang. Hampir semua unduhan video butuh
ffmpeg karena YouTube memakai format terpisah (DASH).

**Solusi:** jalankan **Install Prasyarat** (GUI: `🧰 Install Prasyarat`;
CLI: menu `1`) — ffmpeg portable Windows diunduh otomatis. Cek chip
`ffmpeg ✔` di GUI setelahnya.

> Di macOS/Linux: install ffmpeg manual via package manager
> (`brew install ffmpeg` / `sudo apt install ffmpeg`), karena auto-download
> portable hanya untuk Windows.

## Video age-restricted / butuh login gagal diunduh

**Gejala:** video gagal dengan pesan *"Sign in to confirm your age"* atau
*"This video is only available to Music Premium members"* / butuh akun.

**Solusi:** pakai cookies login manual di GUI (v3.1):

1. Pastikan kamu **sudah login** ke youtube.com di browser.
2. Ekspor cookies pakai ekstensi **"Get cookies.txt LOCALLY"** (format
   Netscape) — atau copy header cookie dari DevTools (tab Network → request
   youtube.com → `cookie:` → nilai `name=value; ...`).
3. Buka halaman **⚙ Pengaturan** → tempel di kolom **Cookies login YouTube**
   → **🔍 Cek Cookies**. Status harus **✔ Valid** (terdeteksi cookie login
   YouTube khas) — bila ✖, ekspor ulang saat benar-benar login.
4. Di halaman Unduh → **Opsi lanjutan** → **🍪 Cookies** → pilih
   **Cookies tersimpan** → unduh lagi.

**Bila cookies tiba-tiba gagal lagi** (sebelumnya jalan): cookie sesi
YouTube di-**rotasi** oleh YouTube — ekspor ulang cookies, idealnya dari
browser yang tidak ikut dipakai browsing sehari-hari.

> Cookies disimpan lokal di `cookies.txt` dan dipakai hanya oleh yt-dlp di
> komputermu sendiri — tidak dikirim ke mana pun selain YouTube. Setelah
> selesai, pilih **"Tidak ada"** (atau 🗑 Hapus Cookies di Pengaturan) bila
> tidak diperlukan lagi.

## File `.part` tertinggal / daftar gagal menumpuk

- File `.part` adalah sisa unduhan yang terputus — **boleh dihapus manual**
  dari folder `downloads/`; tidak akan dipakai lagi.
- Riwayat gagal dibersihkan lewat GUI: halaman **Gagal** →
  *🗑 Bersihkan riwayat*; CLI: menu `4`. Ini **hanya** menghapus daftar
  `failed-videos.json` — hasil unduhan di `downloads/` tidak disentuh.
- Sebelum membersihkan, pertimbangkan *Unduh ulang semua* dulu supaya video
  yang bisa diselamatkan tidak hilang dari daftar.

## Unduhan lambat / video tertentu selalu gagal

- Coba **resolusi lebih rendah** (360p/480p) — stream 1080p+ kadang dibatasi.
- Video **usia-terbatas / khusus member** tidak bisa diunduh tanpa login;
  tool ini memakai sesi tamu (tanpa cookies).
- Untuk playlist besar, beri **jeda anti-bot** (halaman Queue) supaya tidak
  kena soft-block — lihat [Playlist & Queue](playlist-dan-queue.md).

## GUI tidak muncul / langsung tertutup

1. Pastikan Python terpasang — buka `YT-DOWNLOAD-GUI.bat`, ia akan mencoba
   memasang **pywebview** otomatis saat pertama jalan (tampilan HTML GUI
   memakai WebView2 yang sudah ada di Windows 10/11).
2. Kalau masih gagal, jalankan lewat Command Prompt untuk melihat pesan
   errornya:
   ```bat
   cd /d "folder-yt-download"
   python yt_gui.py
   ```
3. Fallback: **tampilan lama** (`legacy\YT-DOWNLOAD-GUI-LEGACY.bat`,
   CustomTkinter) atau mode CLI (`YT-DOWNLOAD.bat`) — fitur unduh intinya sama.

## Masih bermasalah?

1. Buka halaman **Log** di GUI (atau file `log/download.log`) — cari baris
   terakhir yang bertanda `GAGAL`; pesan error aslinya ada di sana.
2. Catat pesan error + langkah yang kamu lakukan, lalu laporkan ke pembuat
   aplikasi.
