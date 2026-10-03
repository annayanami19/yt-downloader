# How-to: Playlist & Queue

Cara mengunduh seluruh playlist dan mengumpulkan banyak URL untuk diunduh
sekaligus — plus cara memakai jeda anti-bot dengan aman.

---

## Unduh seluruh playlist

1. Copy URL playlist dari browser (mis.
   `https://www.youtube.com/playlist?list=...`).
2. Paste ke kolom URL di GUI → klik **Cek Info** untuk melihat judul playlist
   dan jumlah video.
3. Pastikan cakupan **📂 Seluruh playlist** terpilih.
4. Pilih format/resolusi (berlaku untuk semua video di playlist).
5. Klik **⬇ Mulai Unduh**.

Hasilnya masuk ke `downloads/<judul-playlist>/` dengan penomoran urut
`01_<judul>.mp4`, `02_<judul>.mp4`, dst. Video diunduh **satu per satu
(serial)** — biarkan aplikasi terbuka sampai selesai.

> 💡 URL halaman **watch yang membawa `list=`** (mis. kamu klik video dari
> dalam playlist) akan ditanya: *Video ini saja* atau *Seluruh playlist* —
> pilih sesuai kebutuhan.

## Queue: unduh banyak URL sekaligus

Queue cocok saat kamu punya banyak video **lepas** (bukan satu playlist),
atau campuran video + playlist dengan format berbeda-beda.

1. Paste URL pertama → atur format/resolusi/cakupan sesuai keinginan →
   klik **➕ Tambah ke Queue**. Kolom URL otomatis dikosongkan.
2. Ulangi untuk semua URL berikutnya — **tiap item boleh beda format**
   (mis. item 1 MP4 1080p, item 2 MP3, item 3 seluruh playlist).
3. Buka tab **📋 Queue** untuk meninjau daftar; hapus item yang salah
   dengan tombol ✖.
4. Klik **▶ Jalankan Queue (n)** — semua item diproses berurutan dalam satu
   klik. Tombol **Batalkan** berlaku juga untuk queue.

Catatan:

- URL duplikat ditolak otomatis saat ditambahkan.
- URL yang ditambahkan **saat queue sedang berjalan** tidak ikut run berjalan
  — masuk ke run berikutnya. Menghapus item saat berjalan aman.
- Video yang gagal tetap masuk tab **⚠ Riwayat Gagal** dan bisa diunduh ulang.

## Atur jeda anti-bot (penting untuk queue panjang)

Di tab **📋 Queue** ada menu **⏱ Jeda antar video** (5/8/10/15/20/30/60 dtk).
Setiap video diselingi jeda **acak 1–2× nilai dasar** yang kamu pilih, dengan
countdown yang tampil di status dan bisa dibatalkan. Video pertama langsung
jalan tanpa jeda.

**Mengapa ada batas minimal 5 detik?** YouTube membatasi sesi tamu (±300
video/jam). Terlalu cepat beruntun rawan soft-block/CAPTCHA. Angka ini
mengikuti rekomendasi wiki yt-dlp untuk sesi tamu: jeda 5–10 dtk antar video.
Batas minimal dan mekanisme acaknya sengaja **terkunci** — tidak bisa
diubah dari UI.

Rekomendasi praktis:

| Situasi | Nilai dasar |
|---|---|
| Beberapa video saja (< 10) | 5 dtk (bawaan) |
| Queue puluhan video | 10–15 dtk |
| Playlist besar / pernah kena CAPTCHA | 20–30 dtk |

## Batal di tengah jalan

Tombol **Batalkan** menghentikan unduhan/queue yang sedang berjalan. Video
yang dibatalkan **tidak** dicatat sebagai gagal; file `.part` yang tertinggal
boleh dihapus manual.

## Lihat hasilnya

Klik **📁 Buka Folder Unduhan** di footer. Struktur hasil:

- Video tunggal → `downloads/<judul>.mp4` (tanpa prefix)
- Playlist → `downloads/<judul-playlist>/01_<judul>.mp4` (berprefix nomor)
- MP3 → `<judul>.mp3` di lokasi yang sama seperti di atas

Detail lengkap penamaan & folder: [Referensi: Struktur File](../reference/struktur-file.md).
