# Referensi: Menu & CLI

Daftar lengkap menu interaktif, pintasan CLI, dan perilaku input.
Fakta teknis — untuk panduan langkah demi langkah lihat
[How-to](../how-to/troubleshooting.md) atau [Tutorial](../tutorial/mulai-dari-nol.md).

---

## Menu utama (interaktif)

```text
============================================
   YT DOWNLOAD — Unduh Video & Playlist
============================================
   1. Install prasyarat
   2. Mulai unduh
   3. Update yt-dlp
   4. Bersihkan riwayat gagal
   5. Uninstall
   0. Keluar
--------------------------------------------
  Pilih menu [1/2/3/4/5/0]:
```

| Menu | Fungsi |
|---|---|
| `1` | Install prasyarat yang belum ada (yt-dlp via pip + ffmpeg/ffprobe portable Windows) |
| `2` | Sub-menu unduh: `[1] Unduh baru` · `[2] Unduh ulang yang gagal` · `[0] Kembali` |
| `3` | Update yt-dlp: tampilkan versi → `pip install -U yt-dlp` → lapor hasil |
| `4` | Bersihkan riwayat gagal (`failed-videos.json`) — konfirmasi `(y/N)` default **tidak** |
| `5` | Uninstall prasyarat yang diinstall script (script, `downloads/`, `log/` aman) |
| `0` | Keluar |

### Sub-menu `2. Mulai unduh`

```text
  MULAI UNDUH — pilih jenis:
    [1] Unduh baru (video tunggal atau playlist)
    [2] Unduh ulang yang gagal (n video gagal terdata)
    [0] Kembali ke menu utama
```

### Alur unduh baru

1. Prompt URL → paste URL YouTube (video tunggal atau playlist).
2. Info video/playlist ditampilkan (judul, uploader, durasi / jumlah video).
3. **(Khusus playlist)** Pilih rentang item yang mau diunduh:
   - Kosongkan (Enter) → semua video
   - `5-10` → rentang · `1,3,7` → beberapa · `2-4,9,11-12` → campuran
4. **Pilih format**:
   - `[1] Video — pilih resolusi` (default, Enter)
   - `[2] Audio — codec/kualitas bisa dipilih (bawaan MP3 192)`:

     ```text
     Format audio : [1] MP3 (default)  [2] M4A  [3] Opus  [4] FLAC
     Kualitas     : [1] 320  [2] 256  [3] 192 (default)  [4] 128  [5] VBR q0  [6] VBR q2
     Normalisasi  : y/N (loudnorm -16 LUFS)
     Channel      : [1] Stereo (default)  [2] Mono
     Bahasa track : kode bahasa (kosong = asli; mis. en/ja) — utk video multi-audio
     ```
5. Bila Video → pilih resolusi:

   ```text
   [1] 360p   [2] 480p   [3] 720p (default)   [4] 1080p   [5] Best   [0] Kembali
   ```

6. Konfirmasi → unduhan berjalan dengan progres realtime.

## Pintasan CLI (non-interaktif)

| Perintah | Efek |
|---|---|
| `YT-DOWNLOAD.bat` | Buka menu interaktif |
| `YT-DOWNLOAD.bat <URL>` | Langsung unduh URL (lewati menu; tetap ditanya format) |
| `YT-DOWNLOAD.bat --setup` | Install prasyarat (= menu `1`) |
| `YT-DOWNLOAD.bat --uninstall` | Uninstall prasyarat (= menu `5`) |
| `python yt_download.py <URL>` | Sama seperti di atas tanpa launcher .bat |

Argumen `python yt_download.py`:

| Argumen | Deskripsi |
|---|---|
| `url` (posisional, opsional) | URL YouTube video tunggal / playlist — lewati menu utama |
| `--setup` | Pintasan menu 1: install prasyarat |
| `--uninstall` | Pintasan menu 5: hapus prasyarat (script tetap ada) |

## URL yang diterima

| Bentuk | Contoh |
|---|---|
| Video standar | `https://www.youtube.com/watch?v=<ID>` |
| Pendek | `https://youtu.be/<ID>` |
| Shorts | `https://www.youtube.com/shorts/<ID>` |
| Live | `https://www.youtube.com/live/<ID>` |
| Playlist | `https://www.youtube.com/playlist?list=<ID>` |
| Watch di dalam playlist | `watch?v=<ID>&list=<ID>` → ditanya cakupan |

**Ditolak** (dengan contoh format): URL channel/`@handle`, host non-YouTube.

## Navigasi & input

- **`k` atau `0`** = kembali/batal — berlaku di **semua** prompt
  (konstanta `BACK_INPUTS`).
- Prompt konfirmasi `(y/N)` — Enter = **tidak** (aman, karena destruktif).
- `Ctrl+C` / `Ctrl+Z` / stdin habis (piped) → keluar rapi tanpa traceback
  (guard `EOFError`).

## Perilaku unduhan

- Playlist diunduh **serial** satu per satu; video tunggal langsung.
- Progres per video: persentase, ukuran, kecepatan, ETA.
- Video gagal dicatat ke `failed-videos.json`; unduh ulang maks
  **3 percobaan** per video (`MAX_RETRIES = 3`); entri sukses dibuang.
- Log harian ditulis ke `log/download.log`; ringkasan kotak `=`×44 di akhir
  tiap alur.
