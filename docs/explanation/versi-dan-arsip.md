# Penjelasan: Versi & Arsip

Kebijakan penomoran versi dan cara membuat arsip rilis — menggantikan pola
"folder kit arsip per versi" yang dipakai sebelum 2026-10-03.

---

## Penomoran versi

Project memakai **Semantic Versioning** (modifikasi ringan):

| Naik | Kapan | Contoh |
|---|---|---|
| **Major** (x.0.0) | Perombakan besar / tidak kompatibel mundur | v1 → v2 (video tunggal + launcher); v2 → v3 (migrasi tampilan GUI ke HTML) |
| **Minor** (x.y.0) | Fitur baru, tetap kompatibel | v2.0 → v2.1 (menu baru) → v2.2 (GUI) |
| **Patch** (x.y.z) | Perbaikan bug saja | *(belum pernah)* |

Catatan: karena ini **aplikasi akhir** (bukan library), kompatibilitas yang
dijaga adalah **format data lokal** (`failed-videos.json`,
`prereq-state.json`) dan **cara pakai** (menu, argumen, nama file hasil).

## Riwayat versi

| Versi | Tanggal | Tema |
|---|---|---|
| v1.0 | 2026-08-23 | `download_playlist.py` — unduh playlist |
| v2.0 | 2026-08-24 | `yt_download.py` — video tunggal + MP3 + launcher |
| v2.1 | 2026-08-24 | Update yt-dlp + bersihkan riwayat gagal |
| v2.2 | 2026-09-06 | GUI + Queue + jeda anti-bot + kualitas audio |
| v2.3 | 2026-10-03 | Icon + riwayat unduhan + rentang playlist + cookies + settings |
| v2.4 | 2026-11-08 | Fitur audio lengkap (loudnorm/mono/metadata) + pause + 14 perbaikan bug |
| **v3.0** | 2026-11-22 | **Migrasi tampilan GUI ke HTML (pywebview/WebView2) — sidebar dark modern; CustomTkinter jadi fallback** |

Detail perubahan per versi: [CHANGELOG.md](../../CHANGELOG.md).

## Di mana riwayat versi dicatat?

| Kebutuhan | Tempat |
|---|---|
| "Apa yang berubah di v2.2?" | [CHANGELOG.md](../../CHANGELOG.md) (format Keep a Changelog) |
| "Mengapa fitur ini dibuat?" | [Riwayat Pengembangan](riwayat-pengembangan.md) (konteks & insiden) |
| "Kode versi lama?" | Riwayat git (`git log`, `git tag`) — lihat di bawah |

## Kebijakan arsip (sejak 2026-10-03)

**Lama:** setiap rilis disalin ke folder `KIT-ARSIP-vX.Y/` lalu di-zip `.rar`.
Masalahnya: file aplikasi terduplikasi (rawan divergen — kode terbaru di root
tapi repo git justru berisi versi lama), dan arsip mencampur kode, dokumen,
dan .rar dalam satu folder.

**Baru — git sebagai mesin arsip:**

1. Root project adalah **satu-satunya** salinan kerja; tidak ada lagi folder
   kit duplikat.
2. Setiap rilis diberi **tag git** (`git tag v2.2`) — arsip versi lama bisa
   diambil kapan saja tanpa duplikasi file:

   ```bat
   git tag -a v2.2 -m "Rilis v2.2: GUI + Queue + kualitas audio"
   git push origin main --tags          :: bila ingin ke GitHub
   git checkout v2.1                    :: lihat isi versi lama
   git checkout main                    :: kembali ke versi kerja
   ```

3. Perubahan dicatat **hanya** di `CHANGELOG.md` (tidak ada dokumen versi
   terpisah).
4. Bila butuh arsip **file** untuk dibagikan (mis. kirim ke orang lain),
   buat dari git — bukan salinan manual:

   ```bat
   git archive --format=zip --output=yt-download-v2.2.zip v2.2
   ```

   Hasilnya berisi hanya file yang di-track (tanpa `downloads/`, `log/`,
   artefak runtime) — persis isi distribusi yang diinginkan.

## Checklist rilis (untuk versi berikutnya)

1. Selesaikan fitur/perbaikan; pastikan `python -m py_compile` lolos.
2. Perbarui **CHANGELOG.md** — tambah section versi baru di atas (format
   Keep a Changelog: Added / Changed / Fixed).
3. Perbarui tabel "Riwayat versi" di dokumen ini + README (bagian Versi).
4. Commit, lalu beri tag: `git tag -a vX.Y -m "..."`.
5. (Opsional) push: `git push origin main --tags`.
6. (Opsional) bagikan: `git archive --format=zip --output=yt-download-vX.Y.zip vX.Y`.

> ⚠️ Sebelum rilis: pastikan tidak ada kredensial/artefak lokal yang ikut
> ter-commit — `.gitignore` sudah mengecualikan `downloads/`, `log/`,
> `tools/`, `*.json` runtime, `__pycache__/`, `.zcode/`. Verifikasi dengan
> `git status`.
