# How-to: Audio & Kualitas

Cara mengunduh audio saja — memilih codec (MP3/M4A/Opus/…), bitrate CBR,
atau VBR — dan kapan sebaiknya memakai yang mana.

---

## Unduh audio saja (paling umum: MP3)

### Via GUI

1. Paste URL → pilih format **🎵 Audio (MP3)** di kartu unduhan.
2. Baris opsi audio akan muncul:
   - **Format audio** — MP3 · M4A (AAC) · Opus · Vorbis (OGG) · FLAC ·
     ALAC · WAV.
   - **Kualitas** — 320/256/192/128/96/64 kbps, atau VBR q0/q2/q5.
3. Biarkan bawaan (**MP3 192 kbps**) kalau tidak ada kebutuhan khusus.
4. Klik **⬇ Mulai Unduh**.

### Via CLI

Menu `2` → paste URL → pilih format `[2] Audio saja (MP3 192 kbps)`.
CLI memakai MP3 192 kbps (tanpa opsi codec/bitrate — itu fitur GUI).

> Hasil MP3 diekstrak oleh ffmpeg, jadi pastikan ffmpeg sudah terpasang
> (chip `ffmpeg ✔` / menu `1`).

## Pilih codec yang tepat

| Codec | Ekstensi | Kelebihan | Catatan |
|---|---|---|---|
| **MP3** | `.mp3` | Paling kompatibel — semua perangkat memutar | Bawaan; bitrate tinggi ≈ boros |
| **M4A (AAC)** | `.m4a` | Kualitas lebih baik dari MP3 di bitrate sama | Kompatibel luas (Apple/Android) |
| **Opus** | `.opus` | Terbaik untuk bitrate rendah (≤128 kbps) | Sebagian player lama tidak mengenal |
| **Vorbis (OGG)** | `.ogg` | Alternatif open-source | Kompatibilitas menengah |
| **FLAC** | `.flac` | Lossless — kualitas master | Ukuran besar |
| **ALAC** | `.alac`/`.m4a` | Lossless versi Apple | Ukuran besar |
| **WAV** | `.wav` | Lossless tanpa kompresi | Paling besar; untuk editing |

## Kualitas: CBR vs VBR

**CBR (bitrate tetap)** — angka 64–320 kbps. Semakin tinggi semakin bagus
dan semakin besar filenya. Contoh pemakaian:

- **320 kbps** — arsip musik, speaker bagus
- **192 kbps** — bawaan; keseimbangan bagus untuk sehari-hari
- **128 kbps** — cukup untuk didengar di HP/earphone biasa
- **64–96 kbps** — hemat ruang; cocok untuk podcast/rekaman suara

**VBR (variable bitrate)** — `q0` (terbaik) / `q2` (rekomendasi) / `q5`
(sedang). Bitrate menyesuaikan kerumitan audio per detik; ukuran file lebih
efisien pada kualitas setara.

> 🔒 **FLAC/ALAC/WAV bersifat lossless** — menu kualitas otomatis nonaktif
> (tidak berlaku). Yang disimpan adalah audio asli dari YouTube.

## Setelan audio di Queue & Riwayat Gagal

Pilihan codec/bitrate **ikut tersimpan** pada item Queue dan entri Riwayat
Gagal (field `acodec`/`aquality`). Artinya:

- Menambahkan MP3 320 kbps ke Queue → saat dijalankan memakai MP3 320 kbps.
- Video audio yang gagal diunduh ulang → memakai setelan yang sama seperti
  saat gagal.

## Tips

- Ingin **menghemat kuota/ruang**: Opus 96 kbps atau MP3 128 kbps.
- Ingin **kualitas mendekati asli**: FLAC (jika sumbernya memang berkualitas)
  atau MP3 320 kbps.
- Unduh audio dari **playlist besar**: gunakan Queue + jeda anti-bot — lihat
  [Playlist & Queue](playlist-dan-queue.md).
- Hasil audio diberi nama `<judul>.<ext>` — untuk playlist tetap dengan
  prefix nomor di folder playlist. Detail: [Struktur File](../reference/struktur-file.md).
