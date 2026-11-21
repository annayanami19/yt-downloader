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
   - **Volume** — Mati (asli) · Normalisasi (Loudnorm) — lihat bawah.
   - **Channel** — Stereo (asli) · Mono.
   - **Metadata & cover art** — centang untuk menanam judul/artist/uploader
     dan thumbnail sebagai cover di file audio.
3. Biarkan bawaan (**MP3 192 kbps**) kalau tidak ada kebutuhan khusus.
4. Klik **⬇ Mulai Unduh**.

### Via CLI

Menu `2` → paste URL → pilih format `[2] Audio — codec/kualitas bisa
dipilih (bawaan MP3 192)`. CLI kini punya submenu yang sama dengan GUI:
format audio (MP3/M4A/Opus/FLAC), kualitas (320/256/192/128 kbps, VBR
q0/q2), normalisasi volume (y/N), dan channel (stereo/mono).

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

## Normalisasi volume (Loudnorm)

Volume video YouTube tidak seragam — ada yang pelan, ada yang keras. Pilih
**Volume → Normalisasi (Loudnorm)** agar hasil audio diseragamkan ke
**-16 LUFS** (standar umum streaming, EBU R128; true peak -1.5 dB).

- Bekerja saat ekstrak audio (satu kali re-encode — tanpa proses tambahan).
- Cocok untuk podcast/playlist campuran yang volumenya tidak konsisten.
- Untuk musik yang sudah di-master dengan baik, biarkan **Mati (asli)**.

## Channel: Stereo / Mono

Pilih **Mono** untuk menggabungkan kanal kiri-kanan jadi satu — berguna
untuk rekaman suara/podcast yang akan diputar di speaker tunggal, atau
menghemat bitrate. Bawaan tetap **Stereo (asli)**.

## Bahasa track audio (video multi-audio)

Beberapa video punya lebih dari satu track audio (mis. YouTube
multi-language: dubbing + audio asli). Satu link tetap satu video — yang
beda hanya track audio di dalamnya.

1. Paste URL → klik **Cek Info** — dropdown **Bahasa** terisi otomatis
   daftar track audio yang tersedia, mis. `en — Original`,
   `en — Dubbed`, `ja — Original` (kode bahasa + nama track).
2. Pilih track-nya → unduh seperti biasa. Bawaan **Asli (auto)** = track
   default video.
3. Track dipilih lewat **format_id persis** — jadi dua track berkode bahasa
   sama (audio asli vs dubbing/audio deskripsi) tetap bisa dibedakan.
4. Kalau track yang dipilih ternyata tidak ada, unduhan jatuh ke track
   default (fallback otomatis di selector).

Catatan:

- Untuk **audio MP3/M4A**, hasilnya satu file dari track terpilih.
- Dropdown bahasa **tidak tersimpan** di settings — isinya khusus per-video;
  setiap Cek Info memperbarui daftarnya.
- Tanpa Cek Info, unduhan tetap jalan memakai track asli.
- CLI: pada submenu audio, isi kode bahasa saat ditanya
  `Kode bahasa track audio (kosong = asli)`.

> Batas kualitas sumber: saat memilih CBR (mis. 128 kbps), aplikasi
> otomatis memilih stream audio sumber ≤ bitrate itu (`bestaudio[abr<=N]`)
> — unduhan tidak membawa stream terbesar yang ujungnya hanya akan
> dibuang saat konversi.

## Metadata & cover art

Centang **Metadata & cover art** untuk menanam ke file hasil:

- **Metadata** — judul, artist/uploader (tag ID3 di MP3, atom di M4A).
- **Cover art** — thumbnail video menjadi sampul album di player.

File thumbnail sementara otomatis dihapus setelah ditanam.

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
