#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YT DOWNLOAD — GUI (antarmuka grafis untuk yt_download.py)

Fitur:
  - Tempel URL video/playlist -> Cek Info -> MP4 + resolusi, atau audio:
    codec (MP3/M4A/Opus/Vorbis/FLAC/ALAC/WAV) + bitrate kbps / VBR q0-q9
  - Progres realtime: bar total (playlist), bar per-file, kecepatan & ETA
  - URL watch+list: pilih cakupan "Video ini saja" / "Seluruh playlist"
  - Batalkan unduhan di tengah jalan (tidak dicatat sebagai gagal)
  - Tab Riwayat Gagal: pilih video -> unduh ulang (maks MAX_RETRIES/video)
  - Queue unduhan manual: tambahkan banyak URL ke queue (format/resolusi
    boleh berbeda per item) lalu jalankan semuanya dalam SATU klik —
    diproses berurutan tanpa perlu satu-satu
  - Bersihkan riwayat gagal, Install prasyarat, Update yt-dlp,
    Buka folder unduhan, Uninstall — semuanya tanpa konsol
  - Semua log aktivitas tampil di tab Log (log harian tetap ditulis yt_download)

Perilaku progres:
  - Baris "Total" menampilkan posisi batch + persen, dan ikut bergerak
    mengikuti video yang SEDANG berjalan (bukan hanya saat video selesai).
  - Baris "File" menampilkan persen video berjalan. Untuk video DASH
    (video+audio terpisah) kedua stream digabung jadi satu persen oleh
    core.ProgressAggregator, jadi bar tidak menyentuh 100% lalu turun lagi.
  - Fase ffmpeg (merge/ekstrak MP3) tanpa persen ditandai status + baris File
    berputar, supaya tidak terlihat macet di ujung unduhan.
  - Setelah selesai, bar berhenti di 100% dan baru direset saat unduhan
    berikutnya dimulai.

Arsitektur:
  - Logika unduh/prasyarat 100% dari yt_download.py (dipakai ulang, tanpa duplikasi)
  - Pekerjaan berat jalan di threading.Thread; UI di-update lewat queue.Queue
    yang dipolling dengan after() — aman dari aturan single-thread Tkinter
  - Progres yt-dlp masuk lewat callback (core.download_video(progress_cb=...))
    yang mengirim event: download / postprocess / done (lihat _progress_cb)

Launcher Windows: klik ganda YT-DOWNLOAD-GUI.bat (auto-install customtkinter).
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

# Saat dijalankan via pythonw (tanpa konsol), stdout/stderr = None.
# Arahkan ke devnull supaya print() internal library tidak pernah error.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# File ini tinggal di legacy/, sedangkan inti aplikasi & seluruh data
# runtime tetap di root repo. Tambahkan root ke sys.path dan jadikan
# SEMUA path modul ini relatif ke root — bukan ke folder file ini.
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


def _ensure_customtkinter() -> bool:
    """Pastikan customtkinter tersedia; install sendiri bila belum ada."""
    try:
        import customtkinter  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-U", "customtkinter"],
            check=False,
        )
        import customtkinter  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


if not _ensure_customtkinter():
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0,
            "Gagal menyiapkan tampilan GUI (customtkinter).\n"
            "Jalankan manual di CMD:\n\n    pip install -U customtkinter\n\n"
            "lalu buka lagi YT-DOWNLOAD-GUI.bat",
            "YT DOWNLOAD — GUI",
            0x10,
        )
    except Exception:  # noqa: BLE001
        pass
    sys.exit(1)

import customtkinter as ctk  # noqa: E402
from tkinter import Menu, messagebox  # noqa: E402

import yt_download as core  # noqa: E402

ASSETS_DIR = REPO_ROOT / "assets"
SETTINGS_FILE = REPO_ROOT / "settings.json"
REFRESH_MS = 80  # interval polling queue event -> UI

# AppUserModelID — identitas aplikasi utk taskbar Windows. WAJIB di-set
# SEBELUM window dibuat (sumber: docs pywin32 SetCurrentProcessExplicitAppUserModelID)
# agar window TIDAK digabung ke grup pythonw.exe (yang bericon Python).
APP_USER_MODEL_ID = "AnnaYanami.YTDownload.2"


def set_app_user_model_id() -> bool:
    """Set AppUserModelID proses (ctypes, tanpa dependency baru).

    Tanpa ini, taskbar Windows mengelompokkan window ke tombol pythonw.exe
    dan menampilkan icon Python — walaupun window sudah punya icon sendiri.
    Harus dipanggil early, sebelum window Tk dibuat.
    """
    try:
        import ctypes
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        hr = shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        return hr == 0  # S_OK
    except Exception:  # noqa: BLE001 - non-Windows / API tak ada: abaikan
        return False

# Pilihan cookies browser — utk video age-restricted/butuh login.
COOKIES_CHOICES = ["Tidak ada", "Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi"]

# Jaringan: Cloudflare WARP mode "Traffic & DNS (HTTPS)" mengembalikan alamat
# IPv6 lebih dulu; YouTube membalas "Sign in to confirm you're not a bot" bila
# koneksi lewat jalur itu. Memaksa IPv4 (lihat core.enable_force_ipv4) membuat
# aplikasi tetap jalan tanpa perlu mematikan WARP.
IPV4_CHOICES = ["Paksa IPv4 (untuk WARP)", "Otomatis (IPv4/IPv6)"]
COOKIES_MAP = {
    "Chrome": "chrome", "Edge": "edge", "Firefox": "firefox",
    "Brave": "brave", "Opera": "opera", "Vivaldi": "vivaldi",
}

# Jeda anti-bot khusus queue — rekomendasi wiki yt-dlp untuk sesi tamu (tanpa
# cookies): 5-10 dtk antar video; di bawah itu rawan soft-block/CAPTCHA
# (limit guest +-300 video/jam). Batas minimal TIDAK bisa diubah dari UI.
QUEUE_DELAY_MIN_S = 5.0
QUEUE_DELAY_CHOICES = ["5", "8", "10", "15", "20", "30", "60"]  # nilai dasar (dtk)

# Opsi audio GUI — codec sesuai tabel ACODECS FFmpegExtractAudio yt-dlp;
# kualitas: angka >=10 = bitrate kbps (CBR), 0-9 = VBR -q:a (0 terbaik).
AUDIO_CODEC_LABELS = ["MP3", "M4A (AAC)", "Opus", "Vorbis (OGG)",
                      "FLAC (lossless)", "ALAC (lossless)", "WAV (lossless)"]
AUDIO_CODEC_MAP = {
    "MP3": "mp3", "M4A (AAC)": "m4a", "Opus": "opus", "Vorbis (OGG)": "vorbis",
    "FLAC (lossless)": "flac", "ALAC (lossless)": "alac", "WAV (lossless)": "wav",
}
AUDIO_QUALITY_LABELS = [
    "320 kbps (terbaik)", "256 kbps", "192 kbps (bawaan)", "128 kbps",
    "96 kbps", "64 kbps (hemat)",
    "VBR q0 (terbaik)", "VBR q2 (rekomendasi)", "VBR q5 (sedang)",
]
VOLUME_LABELS = ["Mati (asli)", "Normalisasi (Loudnorm)"]
CHANNEL_LABELS = ["Stereo (asli)", "Mono"]
AUDIO_LANG_AUTO = "Asli (auto)"  # pilihan bawaan dropdown bahasa track audio


def parse_quality_value(label: str) -> str:
    """Label kualitas audio GUI -> nilai `preferredquality` yt-dlp.

    Angka >=10 = bitrate kbps (CBR); 0-9 = VBR -q:a (0 terbaik).
    """
    m = re.search(r"VBR q(\d+)", label)
    if m:
        return m.group(1)
    m = re.search(r"(\d+)\s*kbps", label)
    return m.group(1) if m else "192"


# UserCancel tinggal di core (yt_download.UserCancel) supaya download_video
# bisa membedakan cancel dari error tak terduga — GUI hanya melemparnya.
UserCancel = core.UserCancel


class FormatChoiceDialog(ctk.CTkToplevel):
    """Dialog modal: pilih format utk unduh ulang dari riwayat.

    Hasil `.result`: dict {"fmt": <selector yt-dlp>, "codec": ..., "quality":
    ..., "label": <teks>} atau None bila dibatalkan. Format bisa BEDA dari
    unduhan aslinya — mis. riwayat video MP4 mau diunduh ulang sebagai MP3.
    """

    def __init__(self, master, title_text: str, current_label: str = ""):
        super().__init__(master)
        self.title("Unduh ulang — pilih format")
        self.geometry("460x330")
        self.resizable(False, False)
        self.result: dict | None = None

        ctk.CTkLabel(
            self, text=title_text, font=("Segoe UI", 13, "bold"),
            wraplength=420, justify="left", anchor="w",
        ).pack(fill="x", padx=18, pady=(14, 2))
        if current_label:
            ctk.CTkLabel(
                self, text=f"Format asli: {current_label}",
                font=("Segoe UI", 11), text_color=("#6b7280", "#9ca3af"),
                anchor="w",
            ).pack(fill="x", padx=18)

        # Mode: Video / Audio (radio)
        self.mode_var = ctk.StringVar(value="video")
        modes = ctk.CTkFrame(self, fg_color="transparent")
        modes.pack(fill="x", padx=18, pady=(12, 0))
        ctk.CTkRadioButton(
            modes, text="🎬 Video", variable=self.mode_var, value="video",
            font=("Segoe UI", 12), command=self._sync_mode,
        ).pack(side="left", padx=(0, 20))
        ctk.CTkRadioButton(
            modes, text="🎵 Audio", variable=self.mode_var, value="audio",
            font=("Segoe UI", 12), command=self._sync_mode,
        ).pack(side="left")

        # Baris video: resolusi
        self.video_row = ctk.CTkFrame(self, fg_color="transparent")
        res_labels = [
            core.VIDEO_RESOLUTIONS[k][0] if k != "5" else "Best (tertinggi)"
            for k in ("1", "2", "3", "4", "5")
        ]
        self._res_fmt = {
            core.VIDEO_RESOLUTIONS[k][0] if k != "5" else "Best (tertinggi)":
                core.VIDEO_RESOLUTIONS[k][1]
            for k in ("1", "2", "3", "4", "5")
        }
        ctk.CTkLabel(
            self.video_row, text="Resolusi:", font=("Segoe UI", 12)
        ).pack(side="left")
        self.res_menu = ctk.CTkOptionMenu(
            self.video_row, values=res_labels, height=32, width=170,
            font=("Segoe UI", 12),
        )
        self.res_menu.set("720p")
        self.res_menu.pack(side="left", padx=(8, 0))

        # Baris audio: codec + kualitas
        self.audio_row = ctk.CTkFrame(self, fg_color="transparent")
        ctk.CTkLabel(
            self.audio_row, text="Format:", font=("Segoe UI", 12)
        ).pack(side="left")
        self.codec_menu = ctk.CTkOptionMenu(
            self.audio_row, values=["MP3", "M4A (AAC)", "Opus", "FLAC"],
            height=32, width=130, font=("Segoe UI", 12),
            command=self._on_codec_change,
        )
        self.codec_menu.set("MP3")
        self.codec_menu.pack(side="left", padx=(8, 14))
        ctk.CTkLabel(
            self.audio_row, text="Kualitas:", font=("Segoe UI", 12)
        ).pack(side="left")
        self.quality_menu = ctk.CTkOptionMenu(
            self.audio_row, values=AUDIO_QUALITY_LABELS, height=32, width=190,
            font=("Segoe UI", 12),
        )
        self.quality_menu.set("192 kbps (bawaan)")
        self.quality_menu.pack(side="left", padx=(8, 0))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(20, 14), side="bottom")
        ctk.CTkButton(
            btns, text="Batalkan", width=110,
            fg_color=("#9ca3af", "#4b5563"), hover_color=("#6b7280", "#6b7280"),
            command=self._cancel,
        ).pack(side="left")
        ctk.CTkButton(
            btns, text="⬇ Unduh ulang", width=160,
            font=("Segoe UI", 13, "bold"),
            fg_color=("#16a34a", "#15803d"), hover_color=("#22c55e", "#16a34a"),
            command=self._ok,
        ).pack(side="right")

        self._sync_mode()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.transient(master)
        self.grab_set()
        self.after(50, self._center)

    def _center(self) -> None:
        self.update_idletasks()
        mx, my = self.master.winfo_rootx(), self.master.winfo_rooty()
        mw, mh = self.master.winfo_width(), self.master.winfo_height()
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{mx + (mw - w) // 2}+{my + (mh - h) // 2}")

    def _sync_mode(self) -> None:
        """Tampilkan baris sesuai mode terpilih (video / audio)."""
        self.video_row.pack_forget()
        self.audio_row.pack_forget()
        if self.mode_var.get() == "audio":
            self.audio_row.pack(fill="x", padx=18, pady=(12, 0))
            self._on_codec_change(self.codec_menu.get())
        else:
            self.video_row.pack(fill="x", padx=18, pady=(12, 0))

    def _on_codec_change(self, value: str) -> None:
        """FLAC (lossless): pilihan kualitas tidak berlaku."""
        self.quality_menu.configure(
            state="disabled" if value == "FLAC" else "normal")

    def _ok(self) -> None:
        if self.mode_var.get() == "audio":
            codec = {"MP3": "mp3", "M4A (AAC)": "m4a", "Opus": "opus",
                     "FLAC": "flac"}.get(self.codec_menu.get(), "mp3")
            self.result = {
                "fmt": core.AUDIO_FMT,
                "codec": codec,
                "quality": parse_quality_value(self.quality_menu.get()),
                "label": f"🎵 Audio ({self.codec_menu.get()})",
            }
        else:
            res_label = self.res_menu.get()
            self.result = {
                "fmt": self._res_fmt.get(
                    res_label, core.VIDEO_RESOLUTIONS["3"][1]),
                "codec": None,
                "quality": None,
                "label": f"🎬 Video ({res_label})",
            }
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


class QueueWriter:
    """Stream penulisan -> queue event "log"/"status".

    Dipakai utk redirect_stdout() saat memanggil fungsi CLI (setup/update)
    di worker thread, supaya print()-nya tampil di tab Log GUI.
    """

    def __init__(self, q: queue.Queue):
        self.q = q

    def write(self, s: str) -> None:
        for part in re.split(r"[\r\n]", s):
            text = part.strip()
            if not text:
                continue
            if re.match(r"^\d+\s*%", text):  # progres unduhan ffmpeg (murni %)
                self.q.put(("status", f"⏳ Mengunduh ffmpeg portable... {text}"))
            else:
                self.q.put(("log", text))

    def flush(self) -> None:
        pass


class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()  # pause kooperatif (Fitur Jeda)
        self._info_cache: dict | None = None  # hasil Cek Info utk URL sama
        self._failed_rows: list[dict] = []
        self._hist_rows: list[dict] = []
        self._queue_items: list[dict] = []  # antrean URL tambahan manual
        # Peta label track audio -> format_id-nya (dari hasil Cek Info)
        self._audio_tracks: dict[str, list[str]] = {}

        # Pelacak progres (dipakai worker thread lewat _progress_cb)
        self._stream_done_bytes = 0  # byte stream yt-dlp yang sudah selesai
        # Pelacak progres (dipakai main thread saat menangani event queue)
        self._total_frac = 0.0      # progres batch keseluruhan (0-1)
        self._seq_index = 0         # nomor video ke- dalam satu batch (0 = video tunggal)
        self._seq_total = 0         # jumlah video dalam batch (0 = video tunggal)
        self._seq_prefix = "Video"  # label baris Total: "Video" / "Item"

        self.title("YT DOWNLOAD — Unduh Video & Playlist YouTube")
        self.geometry("960x730")
        self.minsize(880, 640)
        self._center(960, 730)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self._set_window_icon()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_download_card()
        self._build_tabs()
        self._build_footer()

        self.after(REFRESH_MS, self._poll)
        self.refresh_status()
        self.refresh_failed_list()
        self.refresh_queue_list()
        self.refresh_history_list()
        self._settings_ready = False
        self._load_settings()
        self._settings_ready = True
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._last_clipboard = ""
        self.bind("<FocusIn>", self._on_focus_in)
        threading.excepthook = self._thread_excepthook
        self.log("Selamat datang! Tempel URL lalu klik Mulai Unduh — atau "
                 "➕ Tambah ke Queue untuk mengunduh banyak URL sekaligus.")

    def _set_window_icon(self) -> None:
        """Pasang icon aplikasi (taskbar Windows) bila file tersedia.

        .ico multi-size adalah sumber utama (Windows memilih ukuran sesuai
        DPI; taskbar membaca WM_SETICON dari iconbitmap). iconphoto dipakai
        HANYA sebagai fallback bila iconbitmap gagal — supaya PNG 1 ukuran
        tidak menimpa .ico yang multi-ukuran.
        Icon dipasang ulang via after() setelah window ter-map: Tk kadang
        menimpa icon saat window pertama muncul.
        """
        ico = ASSETS_DIR / "yt-download.ico"
        ok = False
        if ico.exists():
            try:
                self.iconbitmap(str(ico))
                ok = True
                self.after(250, lambda: self._reapply_icon(str(ico)))
            except Exception:  # noqa: BLE001 - lanjut ke fallback
                pass
        if not ok:
            png = ASSETS_DIR / "icon.png"
            if png.exists():
                try:
                    from tkinter import PhotoImage
                    self._icon_img = PhotoImage(file=str(png))  # simpan referensi
                    self.iconphoto(True, self._icon_img)
                except Exception:  # noqa: BLE001
                    pass

    def _reapply_icon(self, ico_path: str) -> None:
        """Pasang ulang icon setelah window ter-map (taskbar Windows)."""
        try:
            self.iconbitmap(ico_path)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------

    def _center(self, w: int, h: int) -> None:
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"+{(sw - w) // 2}+{max((sh - h) // 2 - 20, 0)}")

    def _build_header(self) -> None:
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        head.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(head, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            left, text="⬇ YT DOWNLOAD", font=("Segoe UI", 24, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            left,
            text="Unduh video tunggal atau seluruh playlist YouTube — MP4 / MP3",
            font=("Segoe UI", 12),
            text_color=("#6b7280", "#9ca3af"),
        ).pack(anchor="w")

        chips = ctk.CTkFrame(head, fg_color="transparent")
        chips.grid(row=0, column=1, sticky="ne")
        self.chip_ytdlp = ctk.CTkLabel(
            chips, text="yt-dlp: memeriksa...", corner_radius=8,
            fg_color=("#e5e7eb", "#374151"), font=("Segoe UI", 11, "bold"),
        )
        self.chip_ytdlp.pack(anchor="e", pady=(0, 4), padx=4)
        self.chip_ffmpeg = ctk.CTkLabel(
            chips, text="ffmpeg: memeriksa...", corner_radius=8,
            fg_color=("#e5e7eb", "#374151"), font=("Segoe UI", 11, "bold"),
        )
        self.chip_ffmpeg.pack(anchor="e", padx=4)

    def _build_download_card(self) -> None:
        card = ctk.CTkFrame(self, corner_radius=14)
        card.grid(row=1, column=0, sticky="ew", padx=18, pady=8)
        card.grid_columnconfigure(0, weight=1)
        inner = 18

        # Baris URL
        url_row = ctk.CTkFrame(card, fg_color="transparent")
        url_row.grid(row=0, column=0, sticky="ew", padx=inner, pady=(inner, 6))
        url_row.grid_columnconfigure(0, weight=1)
        self.url_entry = ctk.CTkEntry(
            url_row,
            placeholder_text=(
                "Tempel URL di sini — contoh: https://www.youtube.com/watch?v=... "
                "atau https://www.youtube.com/playlist?list=..."
            ),
            height=38,
            font=("Segoe UI", 13),
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.url_entry.bind("<Return>", lambda _e: self.on_check_info())
        self._build_url_menu()
        self.btn_paste = ctk.CTkButton(
            url_row, text="📋 Paste", width=90, height=38,
            command=self.on_paste_clipboard,
        )
        self.btn_paste.grid(row=0, column=1, padx=(0, 6))
        self.btn_info = ctk.CTkButton(
            url_row, text="Cek Info", width=110, height=38, command=self.on_check_info
        )
        self.btn_info.grid(row=0, column=2)

        # Info video/playlist
        self.info_label = ctk.CTkLabel(
            card,
            text="📎 Info akan tampil di sini setelah URL dicek (opsional sebelum unduh).",
            justify="left", anchor="w", wraplength=860, font=("Segoe UI", 12),
            text_color=("#374151", "#d1d5db"),
        )
        self.info_label.grid(row=1, column=0, sticky="ew", padx=inner)

        # Cakupan (hanya utk URL watch yang membawa list=)
        self.scope_seg = ctk.CTkSegmentedButton(
            card,
            values=["🎬 Video ini saja", "📂 Seluruh playlist"],
            height=32,
            font=("Segoe UI", 12),
        )
        self.scope_seg.set("🎬 Video ini saja")

        # Baris format + aksi
        fmt_row = ctk.CTkFrame(card, fg_color="transparent")
        fmt_row.grid(row=3, column=0, sticky="ew", padx=inner, pady=(10, 0))
        self.fmt_seg = ctk.CTkSegmentedButton(
            fmt_row,
            values=["🎬 Video (MP4)", "🎵 Audio (MP3)"],
            height=34, font=("Segoe UI", 12, "bold"),
            command=self._on_fmt_change,
        )
        self.fmt_seg.set("🎬 Video (MP4)")
        self.fmt_seg.grid(row=0, column=0, padx=(0, 10))

        ctk.CTkLabel(
            fmt_row, text="Resolusi:", font=("Segoe UI", 12)
        ).grid(row=0, column=1, padx=(0, 6))
        self._res_labels = [
            core.VIDEO_RESOLUTIONS[k][0] if k != "5" else "Best (tertinggi)"
            for k in ("1", "2", "3", "4", "5")
        ]
        self._res_fmt = {
            core.VIDEO_RESOLUTIONS[k][0] if k != "5" else "Best (tertinggi)":
                core.VIDEO_RESOLUTIONS[k][1]
            for k in ("1", "2", "3", "4", "5")
        }
        self.res_menu = ctk.CTkOptionMenu(
            fmt_row, values=self._res_labels, height=34, width=170,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.res_menu.set("720p")
        self.res_menu.grid(row=0, column=2, padx=(0, 12))

        self.btn_queue_add = ctk.CTkButton(
            fmt_row, text="➕ Tambah ke Queue", width=150, height=38,
            command=self.on_add_to_queue,
        )
        self.btn_queue_add.grid(row=0, column=3, padx=(0, 8))
        self.btn_download = ctk.CTkButton(
            fmt_row, text="⬇  Mulai Unduh", width=150, height=38,
            font=("Segoe UI", 14, "bold"),
            fg_color=("#16a34a", "#15803d"), hover_color=("#22c55e", "#16a34a"),
            command=self.on_start_download,
        )
        self.btn_download.grid(row=0, column=4, padx=(0, 8))
        self.btn_cancel = ctk.CTkButton(
            fmt_row, text="Batalkan", width=100, height=38,
            fg_color=("#9ca3af", "#4b5563"), hover_color=("#6b7280", "#6b7280"),
            state="disabled", command=self.on_cancel,
        )
        self.btn_cancel.grid(row=0, column=5)
        self.btn_pause = ctk.CTkButton(
            fmt_row, text="⏸ Jeda", width=90, height=38,
            fg_color=("#f59e0b", "#b45309"), hover_color=("#fbbf24", "#d97706"),
            state="disabled", command=self.on_pause,
        )
        self.btn_pause.grid(row=0, column=6, padx=(8, 0))

        # Baris opsi audio — tampil hanya saat format Audio dipilih
        self.audio_row = ctk.CTkFrame(card, fg_color="transparent")
        ctk.CTkLabel(
            self.audio_row, text="Format audio:", font=("Segoe UI", 12)
        ).grid(row=0, column=0, padx=(0, 6))
        self.afmt_menu = ctk.CTkOptionMenu(
            self.audio_row, values=AUDIO_CODEC_LABELS, height=32, width=150,
            font=("Segoe UI", 12), command=self._on_audio_change,
        )
        self.afmt_menu.set("MP3")
        self.afmt_menu.grid(row=0, column=1, padx=(0, 14))
        ctk.CTkLabel(
            self.audio_row, text="Kualitas:", font=("Segoe UI", 12)
        ).grid(row=0, column=2, padx=(0, 6))
        self.aq_menu = ctk.CTkOptionMenu(
            self.audio_row, values=AUDIO_QUALITY_LABELS, height=32, width=190,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.aq_menu.set("192 kbps (bawaan)")
        self.aq_menu.grid(row=0, column=3)

        # Baris kedua opsi audio: volume, channel, metadata & cover art
        ctk.CTkLabel(
            self.audio_row, text="Volume:", font=("Segoe UI", 12)
        ).grid(row=1, column=0, padx=(0, 6), pady=(8, 0))
        self.vol_menu = ctk.CTkOptionMenu(
            self.audio_row, values=VOLUME_LABELS, height=32, width=190,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.vol_menu.set("Mati (asli)")
        self.vol_menu.grid(row=1, column=1, pady=(8, 0))
        ctk.CTkLabel(
            self.audio_row, text="Channel:", font=("Segoe UI", 12)
        ).grid(row=1, column=2, padx=(14, 6), pady=(8, 0))
        self.chan_menu = ctk.CTkOptionMenu(
            self.audio_row, values=CHANNEL_LABELS, height=32, width=130,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.chan_menu.set("Stereo (asli)")
        self.chan_menu.grid(row=1, column=3, pady=(8, 0))
        self.tags_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self.audio_row, text="Metadata & cover art",
            variable=self.tags_var, font=("Segoe UI", 12),
            command=self._save_settings,
        ).grid(row=1, column=4, padx=(14, 0), pady=(8, 0))

        # Baris ketiga opsi audio: bahasa track audio (video multi-audio).
        # Nilainya terisi dari hasil Cek Info — tanpa itu hanya "Asli (auto)".
        ctk.CTkLabel(
            self.audio_row, text="Bahasa:", font=("Segoe UI", 12)
        ).grid(row=2, column=0, padx=(0, 6), pady=(8, 0))
        self.alang_menu = ctk.CTkOptionMenu(
            self.audio_row, values=[AUDIO_LANG_AUTO], height=32, width=190,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.alang_menu.set(AUDIO_LANG_AUTO)
        self.alang_menu.grid(row=2, column=1, pady=(8, 0))
        ctk.CTkLabel(
            self.audio_row,
            text="track audio utk video multi-bahasa (asli/dubbing) — klik "
                 "'Cek Info' dulu agar daftar tracknya muncul",
            font=("Segoe UI", 11), anchor="w",
            text_color=("#6b7280", "#9ca3af"),
        ).grid(row=2, column=2, columnspan=3, sticky="w", padx=(14, 0), pady=(8, 0))

        # Baris cookies browser — selalu tampil (utk video age-restricted)
        self.cookies_row = ctk.CTkFrame(card, fg_color="transparent")
        self.cookies_row.grid(row=5, column=0, sticky="ew", padx=inner, pady=(10, 0))
        ctk.CTkLabel(
            self.cookies_row, text="🍪 Cookies:", font=("Segoe UI", 12)
        ).grid(row=0, column=0, padx=(0, 6))
        self.cookies_menu = ctk.CTkOptionMenu(
            self.cookies_row, values=COOKIES_CHOICES, height=32, width=130,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.cookies_menu.set("Tidak ada")
        self.cookies_menu.grid(row=0, column=1, padx=(0, 10))
        ctk.CTkLabel(
            self.cookies_row,
            text="pakai cookies login browser utk video age-restricted/butuh akun "
                 "(browser harus terinstall; tutup browser bila error profil terkunci)",
            font=("Segoe UI", 11), anchor="w",
            text_color=("#6b7280", "#9ca3af"),
        ).grid(row=0, column=2, sticky="w")

        # Baris jaringan — mode IPv4 (kompatibel WARP Traffic & DNS/HTTPS)
        self.network_row = ctk.CTkFrame(card, fg_color="transparent")
        self.network_row.grid(row=6, column=0, sticky="ew", padx=inner, pady=(10, 0))
        ctk.CTkLabel(
            self.network_row, text="🌐 Jaringan:", font=("Segoe UI", 12)
        ).grid(row=0, column=0, padx=(0, 6))
        self.ipv4_menu = ctk.CTkOptionMenu(
            self.network_row, values=IPV4_CHOICES, height=32, width=210,
            font=("Segoe UI", 12), command=self._on_ipv4_change,
        )
        self.ipv4_menu.set(IPV4_CHOICES[0])
        self.ipv4_menu.grid(row=0, column=1, padx=(0, 10))
        ctk.CTkLabel(
            self.network_row,
            text="pilih 'Paksa IPv4' bila memakai WARP Traffic & DNS (HTTPS) — "
                 "video gagal cek info/unduh tanpa ini",
            font=("Segoe UI", 11), anchor="w",
            text_color=("#6b7280", "#9ca3af"),
        ).grid(row=0, column=2, sticky="w")

        # Status + progress
        self.status_label = ctk.CTkLabel(
            card, text="Siap.", anchor="w", justify="left", wraplength=860,
            font=("Segoe UI", 12),
        )
        self.status_label.grid(row=7, column=0, sticky="ew", padx=inner, pady=(10, 2))

        bars = ctk.CTkFrame(card, fg_color="transparent")
        bars.grid(row=8, column=0, sticky="ew", padx=inner, pady=(2, inner))
        bars.grid_columnconfigure(0, weight=1)
        bars.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(bars, text="Total", font=("Segoe UI", 11), width=44,
                     anchor="w").grid(row=0, column=0, sticky="w")
        self.bar_total = ctk.CTkProgressBar(bars, height=14)
        self.bar_total.grid(row=0, column=1, sticky="ew", padx=(2, 8))
        self.bar_total.set(0)
        self.lbl_total = ctk.CTkLabel(bars, text="—", font=("Segoe UI", 11), width=210,
                                      anchor="w")
        self.lbl_total.grid(row=0, column=2, sticky="w")

        ctk.CTkLabel(bars, text="File", font=("Segoe UI", 11), width=44,
                     anchor="w").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.bar_file = ctk.CTkProgressBar(bars, height=14)
        self.bar_file.grid(row=1, column=1, sticky="ew", padx=(2, 8), pady=(4, 0))
        self.bar_file.set(0)
        self.lbl_file = ctk.CTkLabel(bars, text="—", font=("Segoe UI", 11), width=210,
                                     anchor="w")
        self.lbl_file.grid(row=1, column=2, sticky="w", pady=(4, 0))

    def _build_tabs(self) -> None:
        tabs = ctk.CTkTabview(self, corner_radius=14)
        tabs.grid(row=2, column=0, sticky="nsew", padx=18, pady=8)
        self.tabs = tabs

        # --- Tab Riwayat Gagal ---
        tab_g = tabs.add("⚠ Riwayat Gagal")
        tab_g.grid_columnconfigure(0, weight=1)
        tab_g.grid_rowconfigure(0, weight=1)

        self.fail_scroll = ctk.CTkScrollableFrame(tab_g, fg_color="transparent")
        self.fail_scroll.grid(row=0, column=0, sticky="nsew")

        btns_g = ctk.CTkFrame(tab_g, fg_color="transparent")
        btns_g.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.btn_fail_reload = ctk.CTkButton(
            btns_g, text="🔄 Muat ulang", width=110, command=self.refresh_failed_list
        )
        self.btn_fail_reload.pack(side="left")
        self.btn_fail_retry_sel = ctk.CTkButton(
            btns_g, text="⬇ Unduh ulang terpilih", width=170,
            command=self.on_retry_selected, state="disabled",
        )
        self.btn_fail_retry_sel.pack(side="left", padx=(8, 0))
        self.btn_fail_retry_all = ctk.CTkButton(
            btns_g, text="⬇ Unduh ulang semua", width=160,
            command=self.on_retry_all, state="disabled",
        )
        self.btn_fail_retry_all.pack(side="left", padx=(8, 0))
        self.btn_fail_clear = ctk.CTkButton(
            btns_g, text="🗑 Bersihkan riwayat", width=150,
            fg_color=("#dc2626", "#991b1b"), hover_color=("#ef4444", "#b91c1c"),
            command=self.on_clear_history, state="disabled",
        )
        self.btn_fail_clear.pack(side="right")

        # --- Tab Riwayat Unduhan (sukses) ---
        tab_h = tabs.add("✅ Riwayat Unduhan")
        tab_h.grid_columnconfigure(0, weight=1)
        tab_h.grid_rowconfigure(0, weight=1)

        self.hist_scroll = ctk.CTkScrollableFrame(tab_h, fg_color="transparent")
        self.hist_scroll.grid(row=0, column=0, sticky="nsew")

        # Baris tombol 1: lihat & salin
        btns_h = ctk.CTkFrame(tab_h, fg_color="transparent")
        btns_h.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.btn_hist_reload = ctk.CTkButton(
            btns_h, text="🔄 Muat ulang", width=110, command=self.refresh_history_list
        )
        self.btn_hist_reload.pack(side="left")
        self.btn_hist_open_file = ctk.CTkButton(
            btns_h, text="📂 Buka File", width=110,
            command=self.on_hist_open_file, state="disabled",
        )
        self.btn_hist_open_file.pack(side="left", padx=(8, 0))
        self.btn_hist_open_folder = ctk.CTkButton(
            btns_h, text="📁 Buka Folder", width=120,
            command=self.on_hist_open_folder, state="disabled",
        )
        self.btn_hist_open_folder.pack(side="left", padx=(8, 0))
        self.btn_hist_copy_link = ctk.CTkButton(
            btns_h, text="📋 Salin Link", width=120,
            command=self.on_hist_copy_link, state="disabled",
        )
        self.btn_hist_copy_link.pack(side="left", padx=(8, 0))

        # Baris tombol 2: aksi (unduh ulang / queue / bersihkan)
        btns_h2 = ctk.CTkFrame(tab_h, fg_color="transparent")
        btns_h2.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.btn_hist_redownload = ctk.CTkButton(
            btns_h2, text="⬇ Unduh ulang", width=130,
            font=("Segoe UI", 12, "bold"),
            fg_color=("#16a34a", "#15803d"), hover_color=("#22c55e", "#16a34a"),
            command=self.on_hist_redownload, state="disabled",
        )
        self.btn_hist_redownload.pack(side="left")
        self.btn_hist_to_queue = ctk.CTkButton(
            btns_h2, text="➕ Tambah ke Queue", width=160,
            command=self.on_hist_to_queue, state="disabled",
        )
        self.btn_hist_to_queue.pack(side="left", padx=(8, 0))
        self.btn_hist_clear = ctk.CTkButton(
            btns_h2, text="🗑 Bersihkan riwayat", width=150,
            fg_color=("#dc2626", "#991b1b"), hover_color=("#ef4444", "#b91c1c"),
            command=self.on_hist_clear, state="disabled",
        )
        self.btn_hist_clear.pack(side="right")

        # --- Tab Log ---
        tab_l = tabs.add("📜 Log")
        tab_l.grid_columnconfigure(0, weight=1)
        tab_l.grid_rowconfigure(0, weight=1)
        self.log_box = ctk.CTkTextbox(
            tab_l, font=("Consolas", 12), wrap="word", state="disabled"
        )
        self.log_box.grid(row=0, column=0, sticky="nsew")

        # --- Tab Queue ---
        tab_q = tabs.add("📋 Queue")
        tab_q.grid_columnconfigure(0, weight=1)
        tab_q.grid_rowconfigure(0, weight=1)

        self.queue_scroll = ctk.CTkScrollableFrame(tab_q, fg_color="transparent")
        self.queue_scroll.grid(row=0, column=0, sticky="nsew")

        # Baris pengaturan jeda anti-bot (khusus queue)
        delay_row = ctk.CTkFrame(tab_q, fg_color="transparent")
        delay_row.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ctk.CTkLabel(
            delay_row, text="⏱ Jeda antar video:", font=("Segoe UI", 12)
        ).pack(side="left")
        self.queue_delay_menu = ctk.CTkOptionMenu(
            delay_row, values=QUEUE_DELAY_CHOICES, height=30, width=100,
            font=("Segoe UI", 12), command=lambda _v: self._save_settings(),
        )
        self.queue_delay_menu.set(QUEUE_DELAY_CHOICES[0])
        self.queue_delay_menu.pack(side="left", padx=(6, 8))
        ctk.CTkLabel(
            delay_row,
            text="dtk — diacak 1–2× per video. Minimal 5 dtk sesuai rekomendasi "
                 "yt-dlp (sesi tamu); jeda acak & batas minimal tetap, tidak bisa diubah.",
            font=("Segoe UI", 11), anchor="w",
            text_color=("#6b7280", "#9ca3af"),
        ).pack(side="left")

        btns_q = ctk.CTkFrame(tab_q, fg_color="transparent")
        btns_q.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.btn_queue_run = ctk.CTkButton(
            btns_q, text="▶ Jalankan Queue (0)", width=180, height=34,
            font=("Segoe UI", 12, "bold"),
            fg_color=("#16a34a", "#15803d"), hover_color=("#22c55e", "#16a34a"),
            command=self.on_run_queue, state="disabled",
        )
        self.btn_queue_run.pack(side="left")
        self.btn_queue_clear = ctk.CTkButton(
            btns_q, text="🗑 Kosongkan Queue", width=150,
            fg_color=("#dc2626", "#991b1b"), hover_color=("#ef4444", "#b91c1c"),
            command=self.on_clear_queue, state="disabled",
        )
        self.btn_queue_clear.pack(side="right")

    def _build_footer(self) -> None:
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=18, pady=(2, 14))

        self.btn_setup = ctk.CTkButton(
            foot, text="🧰 Install Prasyarat", width=150, command=self.on_setup
        )
        self.btn_setup.pack(side="left")
        self.btn_update = ctk.CTkButton(
            foot, text="🔄 Update yt-dlp", width=140, command=self.on_update_ytdlp
        )
        self.btn_update.pack(side="left", padx=(8, 0))
        self.btn_open = ctk.CTkButton(
            foot, text="📁 Buka Folder Unduhan", width=180,
            command=self.on_open_downloads,
        )
        self.btn_open.pack(side="left", padx=(8, 0))
        self.btn_clear_screen = ctk.CTkButton(
            foot, text="🧹 Bersihkan Tampilan", width=170,
            command=self.on_clear_screen,
        )
        self.btn_clear_screen.pack(side="left", padx=(8, 0))

        self.btn_uninstall = ctk.CTkButton(
            foot, text="Uninstall prasyarat", width=140,
            fg_color=("#9ca3af", "#374151"), hover_color=("#6b7280", "#4b5563"),
            text_color=("#111827", "#d1d5db"), command=self.on_uninstall,
        )
        self.btn_uninstall.pack(side="right")

    # ------------------------------------------------------------------
    # Util UI
    # ------------------------------------------------------------------

    def log(self, message: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] {message}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def _indeterminate(self, on: bool) -> None:
        if on:
            for bar in (self.bar_total, self.bar_file):
                bar.configure(mode="indeterminate")
                bar.start()  # API CustomTkinter: tanpa argumen (bukan ttk.start(ms))
        else:
            for bar in (self.bar_total, self.bar_file):
                bar.stop()
                bar.configure(mode="determinate")
                # Nilai TIDAK direset di sini: bar yang sudah penuh harus tetap
                # terlihat penuh setelah unduhan selesai. Reset dilakukan saat
                # unduhan berikutnya dimulai (lihat _reset_progress).

    def _ensure_determinate(self) -> None:
        """Kembalikan kedua bar ke mode determinate begitu progres nyata masuk.

        Selama persiapan, bar dipasang mode indeterminate (berputar). Bar
        indeterminate MENGABAIKAN nilai set(), jadi tanpa ini bar akan terus
        berputar dan persen unduhan tidak pernah terlihat bergerak.
        """
        for bar in (self.bar_total, self.bar_file):
            if bar.cget("mode") != "determinate":
                bar.stop()
                bar.configure(mode="determinate")

    def _indeterminate_file(self, on: bool) -> None:
        """Putar HANYA baris File (fase ffmpeg).

        Fase merge/ekstrak tidak punya persen, jadi baris File diputar sebagai
        penanda "sedang bekerja". Baris Total dibiarkan deterministik karena
        posisinya dalam batch (mis. "Video 3/10") tetap bermakna.
        """
        if on:
            self.bar_file.configure(mode="indeterminate")
            self.bar_file.start()
        else:
            self.bar_file.stop()
            self.bar_file.configure(mode="determinate")

    def _reset_progress(self) -> None:
        """Kosongkan progres untuk unduhan/batch yang baru dimulai."""
        self._total_frac = 0.0
        self._seq_index = 0
        self._seq_total = 0
        self._seq_prefix = "Video"
        self.bar_total.set(0)
        self.bar_file.set(0)
        self.lbl_total.configure(text="—")
        self.lbl_file.configure(text="—")

    def _refresh_total_bar(self) -> None:
        """Perbarui baris Total dari progres batch yang sedang berjalan.

        Nilai fraksi batch dibawa tiap event progres (lihat _progress_cb),
        jadi video yang SEDANG berjalan ikut terhitung — bukan hanya melompat
        saat sebuah video selesai.
        """
        frac = min(max(self._total_frac, 0.0), 1.0)
        self.bar_total.set(frac)
        if self._seq_total > 0 and self._seq_index > 0:
            self.lbl_total.configure(
                text=f"{self._seq_prefix} {self._seq_index}/{self._seq_total}"
                     f" · {frac*100:.1f}%"
            )
        else:
            self.lbl_total.configure(text=f"{frac*100:.1f}%")

    def _set_busy(self, on: bool, task: str = "") -> None:
        self.busy = on
        state = "disabled" if on else "normal"
        for btn in (
            self.btn_download, self.btn_info, self.btn_setup, self.btn_update,
            self.btn_uninstall, self.btn_fail_reload, self.btn_fail_clear,
            self.btn_fail_retry_sel, self.btn_fail_retry_all,
            self.btn_queue_run, self.btn_queue_clear, self.queue_delay_menu,
            self.btn_paste, self.cookies_menu,
            self.btn_hist_reload, self.btn_hist_open_file,
            self.btn_hist_open_folder, self.btn_hist_clear,
            self.btn_hist_redownload, self.btn_hist_to_queue,
            self.btn_hist_copy_link, self.btn_clear_screen,
        ):
            btn.configure(state=state)
        self.btn_cancel.configure(state="normal" if on else "disabled")
        self.btn_pause.configure(state="normal" if on else "disabled")
        # Tugas baru mulai dalam keadaan tidak dijeda.
        self.pause_event.clear()
        self.btn_pause.configure(text="⏸ Jeda")
        if on:
            self.set_status(f"⏳ {task}")
            # Mulai dari nol untuk tugas baru; bar tetap di 100% setelah selesai
            # (lihat _indeterminate) supaya hasil akhirnya terlihat jelas.
            self._reset_progress()
            self._indeterminate(True)
        else:
            self.btn_cancel.configure(state="disabled")
            self._indeterminate(False)
            self._refresh_total_bar()
        self._update_fail_buttons_state()
        self._update_queue_buttons_state()
        self._update_hist_buttons_state()

    def _update_fail_buttons_state(self) -> None:
        if self.busy:
            return
        has = bool(self._failed_rows)
        self.btn_fail_retry_all.configure(
            state="normal" if has else "disabled")
        self.btn_fail_clear.configure(state="normal" if has else "disabled")
        any_checked = any(r["var"].get() for r in self._failed_rows)
        self.btn_fail_retry_sel.configure(
            state="normal" if any_checked else "disabled")

    # ------------------------------------------------------------------
    # Polling queue -> UI (dipanggil di main thread)
    # ------------------------------------------------------------------

    def _poll(self) -> None:
        try:
            while True:
                ev = self.q.get_nowait()
                try:
                    self._handle_event(ev)
                except Exception:  # noqa: BLE001 - 1 event gagal tak boleh mematikan UI
                    self.log("✖ Error pembaruan UI:\n" + traceback.format_exc())
        except queue.Empty:
            pass
        self.after(REFRESH_MS, self._poll)

    def report_callback_exception(self, exc, val, tb) -> None:  # type: ignore[override]
        """Error callback Tkinter (terlihat tidak apa-apa di pythonw) -> tab Log."""
        try:
            detail = "".join(traceback.format_exception(exc, val, tb))
            self.log(f"✖ UI error tak tertangani: {val!r}\n{detail}")
        except Exception:  # noqa: BLE001
            pass

    def _thread_excepthook(self, args: threading.ExceptHookArgs) -> None:
        """Thread yang mati di luar wrapper worker -> catat ke tab Log."""
        try:
            self.q.put(("log", f"✖ Thread error tak tertangani: {args.exc_value!r}"))
        except Exception:  # noqa: BLE001
            pass

    def _handle_event(self, ev: tuple) -> None:
        kind = ev[0]
        if kind == "log":
            self.log(ev[1])
        elif kind == "status":
            self.set_status(ev[1])
        elif kind == "info_video":
            up, dur, title = ev[1], ev[2], ev[3]
            tracks = ev[4] if len(ev) > 4 else []
            bits = [b for b in (up, core.format_duration(dur) if dur else "") if b]
            meta = f" ({' · '.join(bits)})" if bits else ""
            self.info_label.configure(text=f"🎬 Video ditemukan: “{title}”{meta}")
            # Dropdown track audio: isi dari video yang dicek (multi-audio) —
            # tiap track punya format_id sendiri walau kodenya bahasa sama.
            if hasattr(self, "alang_menu"):
                self._audio_tracks = {
                    t["label"]: t["format_ids"] for t in (tracks or [])
                }
                values = [AUDIO_LANG_AUTO] + list(self._audio_tracks)
                self.alang_menu.configure(values=values)
                if self.alang_menu.get() not in values:
                    self.alang_menu.set(AUDIO_LANG_AUTO)
            self.tabs.set("📜 Log")
        elif kind == "info_playlist":
            title, count = ev[1], ev[2]
            self.info_label.configure(
                text=f"📂 Playlist “{title}” — berisi {count} video."
            )
            self.tabs.set("📜 Log")
        elif kind == "show_scope":
            self.scope_seg.grid(row=2, column=0, sticky="w", padx=18, pady=(8, 0))
        elif kind == "hide_scope":
            self.scope_seg.grid_forget()
            # Reset ke default — pilihan scope URL lama tidak boleh bocor ke
            # URL berikutnya yang kebetulan watch+list juga.
            self.scope_seg.set("🎬 Video ini saja")
        elif kind == "video_start":
            i, total, title = ev[1], ev[2], ev[3]
            self._seq_index, self._seq_total = i, total
            self._seq_prefix = "Video"
            self._refresh_total_bar()
            self.set_status(f"⏳ [{i}/{total}] {title}")
        elif kind == "item_start":
            i, total, title = ev[1], ev[2], ev[3]
            self._seq_index, self._seq_total = i, total
            self._seq_prefix = "Item"
            self._refresh_total_bar()
            self.set_status(f"⏳ [{i}/{total}] {title}")
        elif kind == "video_done":
            i, total, title, ok = ev[1], ev[2], ev[3], ev[4]
            mark = "✅" if ok else "❌"
            self.log(f"{mark} [{i}/{total}] {title}")
        elif kind == "overall":
            self._total_frac = ev[1]
            self._refresh_total_bar()
        elif kind == "file_progress":
            _, pct, done, total, speed, eta, batch = ev
            self._ensure_determinate()  # bar berputar -> ikut persen
            self.bar_file.set(pct)
            bits = [f"{pct*100:.1f}%"]
            if done and total:
                bits.append(f"{done}/{total}")
            if speed:
                bits.append(speed)
            if eta is not None:
                bits.append(f"ETA {core.format_duration(eta)}")
            self.lbl_file.configure(text=" · ".join(bits))
            if batch is not None:
                self._total_frac = batch
                self._refresh_total_bar()
        elif kind == "file_done":
            # Unduhan video ini tuntas (termasuk merge/ekstrak ffmpeg).
            self._ensure_determinate()
            self.bar_file.set(1.0)
            self.lbl_file.configure(text="100.0% · selesai")
            if ev[1] is not None:
                self._total_frac = ev[1]
                self._refresh_total_bar()
        elif kind == "postprocess":
            _, status, label = ev
            if status == "started":
                # ffmpeg tidak melaporkan persen: tampilkan fase + putar baris
                # File supaya tidak terlihat macet di ujung unduhan. Baris Total
                # dibiarkan deterministik (posisi batch tetap bermakna).
                self.set_status(f"⚙ {label}...")
                self.lbl_file.configure(text=f"⚙ {label}...")
                self._indeterminate_file(True)
            else:
                self._indeterminate_file(False)
                self.set_status("⏳ Menyelesaikan...")
        elif kind == "file_reset":
            self._indeterminate_file(False)
            self.bar_file.set(0)
            self.lbl_file.configure(text="—")
        elif kind == "summary":
            text, is_error = ev[1], ev[2]
            self._last_summary = text  # worker_done tak boleh menimpanya
            self.set_status(text)
            self.log(text)
            self.notify("YT DOWNLOAD", text, is_error)
        elif kind == "failed_refresh":
            self.refresh_failed_list()
        elif kind == "history_refresh":
            self.refresh_history_list()
        elif kind == "ask_playlist_range":
            total, resp = ev[1], ev[2]
            try:
                picked = self._dialog_playlist_range(total)
            except Exception:  # noqa: BLE001 - dialog gagal tak boleh menggantung worker
                picked = None
            try:
                resp.put_nowait(picked)
            except queue.Full:
                pass
        elif kind == "queue_advance":
            url = ev[1]
            self._queue_items = [it for it in self._queue_items if it["url"] != url]
            self.refresh_queue_list()
        elif kind == "status_refresh":
            self.refresh_status()
        elif kind == "worker_done":
            self._set_busy(False)
            # Summary (event sebelum worker_done dlm batch yg sama) menang —
            # jangan ditimpa "Siap." sebelum sempat terbaca.
            self.set_status(getattr(self, "_last_summary", None) or "Siap.")
            self.refresh_status()

    # ------------------------------------------------------------------
    # Worker helpers (threading)
    # ------------------------------------------------------------------

    def _start_worker(self, task: str, target) -> bool:
        if self.busy:
            messagebox.showinfo(
                "Sedang sibuk",
                "Ada proses yang sedang berjalan.\nTunggu sampai selesai atau klik Batalkan.",
            )
            return False
        self.cancel_event.clear()
        self._set_busy(True, task)

        def wrap():
            try:
                target()
            except Exception as exc:  # noqa: BLE001 - laporkan apa pun ke GUI
                self.q.put(("log", "✖ Error tak terduga:\n" + traceback.format_exc()))
                self.q.put(("summary", f"Terjadi error: {exc}", True))
            finally:
                self.q.put(("worker_done",))

        threading.Thread(target=wrap, daemon=True).start()
        return True

    def _progress_cb(self, fmt: str = "", batch_fn=None):
        """Callback progres yt-dlp utk GUI + titik pembatalan.

        fmt: selector format yt-dlp — dipakai menebak awal jumlah stream
        (selector gabungan "+" = video+audio terpisah).
        batch_fn: fungsi (pct_video 0-1) -> fraksi batch 0-1, dipakai
        menerjemahkan progres video ini ke posisinya dalam keseluruhan
        batch/queue. None = baris Total tidak diikutkan dari sini (mis. saat
        pemanggil punya perhitungan sendiri). Dengan cara ini video yang
        SEDANG berjalan ikut terhitung, bukan hanya melompat saat selesai.

        Satu pemanggilan = satu video, jadi agregator stream dibuat di sini
        dan dipakai untuk seluruh stream video tersebut (DASH video+audio).
        """
        agg = core.ProgressAggregator(expected=core.expected_streams(fmt))

        def cb(d: dict) -> None:
            self._wait_if_paused()  # jeda kooperatif di antara potongan
            if self.cancel_event.is_set():
                raise UserCancel()
            kind = d.get("kind")

            if kind == "postprocess":
                self.q.put(("postprocess", d.get("status"), d.get("label")))
                return
            if kind == "done":
                self.q.put(("file_done", batch_fn(1.0) if batch_fn else None))
                return

            status = d.get("status")
            if status not in ("downloading", "finished"):
                return
            # Agregator memetakan stream (video+audio) ke satu persen supaya
            # bar tidak menyentuh 100% lalu jatuh saat stream kedua mulai.
            pct, done, tot = agg.update(d)
            self.q.put((
                "file_progress", pct,
                core.format_size(done) if done else "",
                core.format_size(tot) if tot else "",
                core.format_speed(d.get("speed")), d.get("eta"),
                batch_fn(pct) if batch_fn else None,
            ))

        return cb

    def _get_url(self) -> str | None:
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning(
                "URL kosong",
                "Tempel dulu URL video/playlist YouTube ke kolom URL.",
            )
            return None
        if not core.is_youtube_url(url):
            messagebox.showwarning(
                "URL tidak dikenali",
                "URL tidak terlihat seperti video/playlist YouTube.\n\n"
                "Contoh video   : https://www.youtube.com/watch?v=dQw4w9WgXcQ\n"
                "                  https://youtu.be/dQw4w9WgXcQ\n"
                "Contoh playlist: https://www.youtube.com/playlist?list=PL...",
            )
            return None
        return url

    def _resolve_scope(self, url: str) -> str:
        """'video' | 'playlist' — dari pilihan cakupan / jenis URL."""
        if core.is_watch_with_playlist(url):
            return "playlist" if "Seluruh playlist" in self.scope_seg.get() else "video"
        return core.detect_url_kind(url)

    def _on_fmt_change(self, value: str) -> None:
        """Video -> resolusi; Audio -> tampil opsi format & kualitas audio."""
        is_audio = "MP3" in value
        self.res_menu.configure(state="disabled" if is_audio else "normal")
        if is_audio:
            self.audio_row.grid(row=4, column=0, sticky="ew", padx=18, pady=(10, 0))
        else:
            self.audio_row.grid_forget()
        if getattr(self, "_settings_ready", False):
            self._save_settings()

    def _on_audio_change(self, value: str) -> None:
        """FLAC/ALAC/WAV lossless: pilihan bitrate/VBR tidak berlaku."""
        self.aq_menu.configure(state="disabled" if "lossless" in value else "normal")
        if getattr(self, "_settings_ready", False):
            self._save_settings()

    def _picked_audio(self) -> tuple[str, str]:
        """(codec, quality) utk postprocessor FFmpegExtractAudio yt-dlp."""
        codec = AUDIO_CODEC_MAP.get(self.afmt_menu.get(), "mp3")
        label = self.aq_menu.get()
        m = re.search(r"VBR q(\d+)", label)
        if m:
            return codec, m.group(1)  # 0-9 -> VBR (-q:a), 0 = terbaik
        m = re.search(r"(\d+)\s*kbps", label)
        return codec, (m.group(1) if m else "192")  # >=10 -> bitrate kbps (CBR)

    def _picked_audio_extra(self) -> dict:
        """Opsi audio tambahan utk core.download_video.

        audio_normalize: loudnorm; audio_channels: 'normal'|'mono';
        audio_tags: metadata + cover art.
        """
        sel = self.alang_menu.get()
        # Track spesifik (label hasil Cek Info) = format_id persis — lebih
        # presisi dari kode bahasa, karena dua track bisa satu bahasa.
        track_ids = self._audio_tracks.get(sel) if sel != AUDIO_LANG_AUTO else None
        return {
            "audio_normalize": "Loudnorm" in self.vol_menu.get(),
            "audio_channels": (
                "mono" if self.chan_menu.get() == "Mono" else "normal"
            ),
            "audio_tags": bool(self.tags_var.get()),
            "audio_lang": (
                sel if (sel != AUDIO_LANG_AUTO and not track_ids) else None
            ),
            "audio_track_ids": track_ids,
        }

    def _picked_format(self) -> str:
        if "MP3" in self.fmt_seg.get():
            return core.AUDIO_FMT
        return self._res_fmt.get(self.res_menu.get(), core.VIDEO_RESOLUTIONS["3"][1])

    # ------------------------------------------------------------------
    # Persistensi settings (settings.json)
    # ------------------------------------------------------------------

    def _on_ipv4_change(self, _value: str | None = None) -> None:
        """Mode jaringan diubah user -> terapkan + simpan."""
        self._apply_ipv4_mode()
        self._save_settings()

    def _apply_ipv4_mode(self) -> None:
        """Terapkan pilihan mode IPv4 ke modul inti (core)."""
        if self.ipv4_menu.get() == IPV4_CHOICES[0]:
            core.enable_force_ipv4()
        else:
            core.disable_force_ipv4()

    def _load_settings(self) -> None:
        """Terapkan preferensi tersimpan ke widget (dipanggil sekali saat start)."""
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        res = data.get("resolution")
        if res in self._res_labels:
            self.res_menu.set(res)
        if data.get("fmt") == "audio":
            self.fmt_seg.set("🎵 Audio (MP3)")
        codec = data.get("audio_codec")
        if codec in AUDIO_CODEC_LABELS:
            self.afmt_menu.set(codec)
        quality = data.get("audio_quality")
        if quality in AUDIO_QUALITY_LABELS:
            self.aq_menu.set(quality)
        vol = data.get("volume")
        if vol in VOLUME_LABELS:
            self.vol_menu.set(vol)
        chan = data.get("channels")
        if chan in CHANNEL_LABELS:
            self.chan_menu.set(chan)
        tags = data.get("audio_tags")
        if isinstance(tags, bool):
            self.tags_var.set(tags)
        delay = data.get("queue_delay")
        if delay in QUEUE_DELAY_CHOICES:
            self.queue_delay_menu.set(delay)
        cookies = data.get("cookies")
        if cookies in COOKIES_CHOICES:
            self.cookies_menu.set(cookies)
        force_ipv4 = data.get("force_ipv4")
        if isinstance(force_ipv4, bool):
            self.ipv4_menu.set(IPV4_CHOICES[0] if force_ipv4 else IPV4_CHOICES[1])
            self._apply_ipv4_mode()
        # Sinkronkan tampilan dgn format terpilih (audio_row/lossless state)
        self._on_fmt_change(self.fmt_seg.get())
        self._on_audio_change(self.afmt_menu.get())

    def _save_settings(self) -> None:
        """Simpan preferensi widget ke settings.json (best-effort)."""
        try:
            data = {
                "resolution": self.res_menu.get(),
                "fmt": "audio" if "MP3" in self.fmt_seg.get() else "video",
                "audio_codec": self.afmt_menu.get(),
                "audio_quality": self.aq_menu.get(),
                "volume": self.vol_menu.get(),
                "channels": self.chan_menu.get(),
                "audio_tags": bool(self.tags_var.get()),
                "queue_delay": self.queue_delay_menu.get(),
                "cookies": self.cookies_menu.get(),
                "force_ipv4": self.ipv4_menu.get() == IPV4_CHOICES[0],
            }
            SETTINGS_FILE.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except (OSError, AttributeError):
            pass  # settings hilang bukan error fatal

    def _picked_cookies(self) -> str | None:
        """Nama browser utk cookiesfrombrowser; None = sesi tamu."""
        return COOKIES_MAP.get(self.cookies_menu.get())

    # ------------------------------------------------------------------
    # Aksi user
    # ------------------------------------------------------------------

    def on_check_info(self) -> None:
        url = self._get_url()
        if url is None:
            return
        if not core.ytdlp_installed():
            messagebox.showwarning(
                "Prasyarat belum ada",
                "yt-dlp belum terinstall di komputer ini.\n"
                "Klik '🧰 Install Prasyarat' dulu, lalu coba lagi.",
            )
            return
        if core.is_watch_with_playlist(url):
            self.q.put(("show_scope",))
        else:
            self.q.put(("hide_scope",))
        self._start_worker("Mengambil info...", lambda: self._worker_info(url))

    def on_start_download(self) -> None:
        url = self._get_url()
        if url is None:
            return
        if not core.ytdlp_installed():
            if messagebox.askyesno(
                "Prasyarat belum ada",
                "yt-dlp belum terinstall di komputer ini.\nInstall sekarang?",
            ):
                self._start_worker("Menginstall prasyarat...", self._worker_setup)
            return

        scope = self._resolve_scope(url)
        if core.is_watch_with_playlist(url):
            self.q.put(("show_scope",))
        else:
            self.q.put(("hide_scope",))
        fmt = self._picked_format()
        if fmt == core.AUDIO_FMT:
            acodec, aquality = self._picked_audio()
            audio_extra = self._picked_audio_extra()
        else:
            acodec = aquality = None
            audio_extra = None
        cookies = self._picked_cookies()

        if not (core.ffmpeg_path() and core.ffprobe_path()):
            self.q.put((
                "log",
                "⚠️ ffmpeg/ffprobe tidak terdeteksi lengkap — mode ini kemungkinan "
                "MEMBUTUHKAN ffmpeg (merge video+audio / ekstrak MP3). "
                "Gunakan tombol 'Install Prasyarat' bila unduhan gagal.",
            ))

        if scope == "playlist":
            self._start_worker(
                "Mengambil daftar playlist...",
                lambda: self._worker_playlist(
                    url, fmt, acodec, aquality, cookies, audio_extra))
        else:
            self._start_worker(
                "Menyiapkan unduhan...",
                lambda: self._worker_single(
                    url, fmt, acodec, aquality, cookies, audio_extra))

    def on_cancel(self) -> None:
        self.cancel_event.set()
        self.btn_cancel.configure(state="disabled")
        self.set_status("⏳ Membatalkan setelah potongan file selesai...")

    def on_pause(self) -> None:
        """Jeda/lanjut (kooperatif): worker berhenti di antara potongan file.

        yt-dlp tidak mendukung pause di tengah potongan unduhan — jeda efektif
        di antara potongan/chunk, antar video playlist, dan antar item queue.
        """
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.btn_pause.configure(text="⏸ Jeda")
            self.set_status("▶ Melanjutkan unduhan...")
        else:
            self.pause_event.set()
            self.btn_pause.configure(text="▶ Lanjut")
            self.set_status(
                "⏸ Dijeda — berhenti setelah potongan berjalan selesai...")

    def _wait_if_paused(self) -> None:
        """Titik tunggu pause kooperatif — HANYA dipanggil dari worker thread."""
        while self.pause_event.is_set() and not self.cancel_event.is_set():
            time.sleep(0.2)

    def on_setup(self) -> None:
        self._start_worker("Menginstall prasyarat...", self._worker_setup)

    def on_update_ytdlp(self) -> None:
        self._start_worker("Memperbarui yt-dlp...", self._worker_update)

    def on_open_downloads(self) -> None:
        core.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(core.DOWNLOADS_DIR))  # noqa: S606 - Windows Explorer

    def on_paste_clipboard(self) -> None:
        """Isi kolom URL dari clipboard (tombol 📋 Paste)."""
        self.url_entry.delete(0, "end")
        self._paste_to_url()
        text = self.url_entry.get().strip()
        if text:
            self.set_status("📋 URL ditempel dari clipboard.")
        else:
            self.set_status("📋 Clipboard kosong / bukan teks.")

    def _on_focus_in(self, _event=None) -> None:
        """Auto-deteksi URL YouTube di clipboard saat jendela kembali fokus.

        Hanya bila kolom URL KOSONG dan isi clipboard berubah sejak terakhir
        dicek — supaya tidak menimpa ketikan user atau mengisi berulang.
        """
        if self.busy or self.url_entry.get().strip():
            return
        try:
            text = self.clipboard_get().strip()
        except Exception:  # noqa: BLE001 - clipboard kosong/bukan teks
            return
        if not text or text == self._last_clipboard:
            return
        self._last_clipboard = text
        if core.is_youtube_url(text):
            self.url_entry.insert(0, text)
            self.set_status("📋 URL YouTube terdeteksi di clipboard — langsung diisi.")
            self.log("📋 URL YouTube dari clipboard diisi otomatis ke kolom URL.")

    def notify(self, title: str, message: str, is_error: bool = False) -> None:
        """Notifikasi ringan tanpa dependency baru.

        Window fokus -> messagebox biasa. Window TIDAK fokus -> bell + flash
        taskbar + prefix ✅/❌ di judul (messagebox tetap ditampilkan agar
        hasilnya tak terlewat saat user kembali).
        """
        focused = False
        try:
            focused = self.focus_displayof() is not None or self.focus_get() is not None
        except Exception:  # noqa: BLE001
            pass
        if not focused:
            try:
                self.bell()
                self.attributes("-topmost", True)
                self.after(1500, lambda: self.attributes("-topmost", False))
                self.title(f"{'❌' if is_error else '✅'} {title}")
                self.after(6000, lambda: self.title(
                    "YT DOWNLOAD — Unduh Video & Playlist YouTube"))
            except Exception:  # noqa: BLE001
                pass
        (messagebox.showwarning if is_error else messagebox.showinfo)(title, message)

    def on_close(self) -> None:
        """Tutup jendela: konfirmasi bila masih sibuk, simpan settings dulu."""
        if self.busy and not messagebox.askyesno(
            "Masih ada proses",
            "Ada unduhan/proses yang sedang berjalan.\n"
            "Yakin mau keluar sekarang? Proses akan dibatalkan.",
        ):
            return
        if self.busy:
            # Worker daemon tetap berjalan sampai proses mati — beri sinyal
            # cancel supaya worker berhenti dan menyimpan history/failed.
            self.cancel_event.set()
        self._save_settings()
        self.destroy()

    def on_hist_open_file(self) -> None:
        entry = self._picked_hist_entry()
        if entry is None:
            return
        path = core.BASE_DIR / entry.get("path", "")
        if path.is_file():
            os.startfile(str(path))  # noqa: S606
        elif path.is_dir():
            os.startfile(str(path))  # noqa: S606
        else:
            messagebox.showwarning(
                "Buka File",
                "File tidak ditemukan (mungkin sudah dipindah/dihapus):\n\n"
                f"{path}",
            )

    def on_hist_open_folder(self) -> None:
        entry = self._picked_hist_entry()
        if entry is None:
            return
        path = core.BASE_DIR / entry.get("path", "")
        folder = path if path.is_dir() else path.parent
        if folder.exists():
            os.startfile(str(folder))  # noqa: S606
        else:
            messagebox.showwarning("Buka Folder", f"Folder tidak ditemukan:\n\n{folder}")

    def _picked_hist_entry(self) -> dict | None:
        """Entri riwayat yang dipilih (harus tepat 1), atau info bila belum."""
        checked = self._checked_hist_entries()
        if len(checked) == 1:
            return checked[0]
        if len(checked) > 1:
            messagebox.showinfo(
                "Riwayat Unduhan",
                "Aksi ini untuk SATU entri.\n"
                "Pilih tepat satu entri (hilangkan centang yang lain).",
            )
        else:
            messagebox.showinfo("Riwayat Unduhan", "Pilih dulu satu entri riwayat.")
        return None

    def on_hist_redownload(self) -> None:
        """Unduh ulang entri riwayat — boleh dengan format BERBEDA.

        Mis. riwayat video MP4 mau diunduh ulang sebagai MP3. Bila beberapa
        entri dicentang, dialog format muncul sekali dan berlaku untuk semua.
        """
        checked = self._checked_hist_entries()
        if not checked:
            messagebox.showinfo("Unduh ulang", "Centang dulu entri riwayat yang mau diunduh ulang.")
            return
        first = checked[0]
        current_label = self._hist_fmt_label(first)
        if len(checked) == 1:
            title = f"“{first.get('title', '?')}”"
        else:
            title = f"{len(checked)} entri terpilih (berlaku untuk semua)"
        dialog = FormatChoiceDialog(self, title, current_label)
        self.wait_window(dialog)
        choice = dialog.result
        if choice is None:
            return
        self._start_worker(
            f"Unduh ulang {len(checked)} entri...",
            lambda: self._worker_redownload(
                checked, choice, cookies=self._picked_cookies()),
        )

    def _hist_fmt_label(self, entry: dict) -> str:
        """Label ringkas format entri riwayat (utk ditampilkan di dialog)."""
        if entry.get("acodec"):
            q = entry.get("aquality") or "192"
            return f"🎵 Audio ({entry['acodec'].upper()} {q})"
        fmt = entry.get("fmt") or ""
        for label, f in self._res_fmt.items():
            if f == fmt:
                return f"🎬 Video ({label})"
        return f"🎬 Video ({fmt})" if fmt else ""

    def on_hist_to_queue(self) -> None:
        """Masukkan entri riwayat kembali ke Queue — tanpa paste ulang URL.

        Format item queue memakai format TERAKHIR yang tercatat di riwayat;
        bisa diganti nanti lewat '⬇ Unduh ulang' atau edit queue manual.
        """
        checked = self._checked_hist_entries()
        if not checked:
            messagebox.showinfo("Tambah ke Queue", "Centang dulu entri riwayat.")
            return
        added, skipped = 0, 0
        for entry in checked:
            url = entry.get("url") or ""
            if not url:
                skipped += 1
                continue
            if any(it["url"] == url for it in self._queue_items):
                skipped += 1
                continue
            fmt = entry.get("fmt") or core.VIDEO_RESOLUTIONS["3"][1]
            acodec = entry.get("acodec") or "mp3"
            aquality = entry.get("aquality") or "192"
            if entry.get("acodec") or fmt == core.AUDIO_FMT:
                fmt = core.AUDIO_FMT
                label = f"🎵 Audio ({acodec.upper()}) · dari riwayat"
            else:
                label = f"{self._fmt_label(fmt)} · dari riwayat"
            # Scope: URL watch+list dari riwayat diperlakukan sebagai video
            # (riwayat mencatat video yang BENAR-BENAR diunduh).
            self._queue_items.append({
                "url": url, "fmt": fmt, "scope": "video",
                "acodec": acodec if fmt == core.AUDIO_FMT else None,
                "aquality": aquality if fmt == core.AUDIO_FMT else None,
                "label": label,
            })
            added += 1
        self.refresh_queue_list()
        if added:
            self.tabs.set("📋 Queue")
            self.log(f"➕ {added} entri riwayat masuk queue (dari tab Riwayat Unduhan).")
        if skipped:
            self.log(f"ℹ️ {skipped} entri dilewati (URL kosong / sudah ada di queue).")
        if not added and skipped:
            messagebox.showinfo(
                "Tambah ke Queue",
                f"Tidak ada yang ditambahkan — {skipped} entri dilewati "
                "(sudah ada di queue / URL kosong).",
            )

    def on_hist_copy_link(self) -> None:
        """Salin URL entri riwayat terpilih ke clipboard.

        Bila beberapa entri dicentang: semua URL disalin, satu per baris —
        siap ditempel ke mana saja (chat, catatan, kolom URL lain, dsb).
        """
        checked = self._checked_hist_entries()
        if not checked:
            messagebox.showinfo("Salin Link", "Centang dulu entri riwayat.")
            return
        urls = [e.get("url") or "" for e in checked]
        urls = [u for u in urls if u]
        if not urls:
            messagebox.showinfo("Salin Link", "Entri terpilih tidak punya URL.")
            return
        text = "\n".join(urls)
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning("Salin Link", f"Gagal menyalin: {exc}")
            return
        if len(urls) == 1:
            self.log(f"📋 Link disalin: {urls[0]}")
            self.set_status("📋 Link disalin ke clipboard.")
        else:
            self.log(f"📋 {len(urls)} link disalin ke clipboard (satu per baris).")
            self.set_status(f"📋 {len(urls)} link disalin ke clipboard.")

    def on_hist_clear(self) -> None:
        entries = core.load_history()
        if not entries:
            messagebox.showinfo("Bersihkan riwayat", "Riwayat unduhan sudah kosong.")
            return
        if not messagebox.askyesno(
            "Bersihkan riwayat unduhan",
            f"Hapus {len(entries)} riwayat unduhan?\n\n"
            "File hasil unduhan di downloads/ TIDAK disentuh — hanya daftarnya "
            "yang dibersihkan.",
        ):
            return
        self._start_worker("Membersihkan riwayat unduhan...", self._worker_clear_history_success)

    def on_clear_screen(self) -> None:
        """Bersihkan tampilan (URL, info, log, progres) — file di disk TIDAK disentuh."""
        self.url_entry.delete(0, "end")
        self.info_label.configure(
            text="📎 Info akan tampil di sini setelah URL dicek (opsional sebelum unduh)."
        )
        self.scope_seg.grid_forget()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        self.set_status("Siap.")
        self._reset_progress()
        self.log("🧹 Tampilan dibersihkan — file log/riwayat/unduhan di disk tidak disentuh.")

    # ------------------------------------------------------------------
    # Kolom URL: menu klik-kanan & clipboard
    # ------------------------------------------------------------------

    def _build_url_menu(self) -> None:
        """CTkEntry tidak punya menu klik-kanan bawaan — pasang sendiri."""
        self._url_menu = Menu(self, tearoff=0)
        self._url_menu.add_command(label="Paste", command=self._paste_to_url)
        self._url_menu.add_command(label="Copy", command=self._copy_from_url)
        self._url_menu.add_command(label="Pilih Semua", command=self._select_all_url)
        self.url_entry.bind("<Button-3>", self._show_url_menu)
        self.url_entry.bind("<Control-a>", self._on_ctrl_a)

    def _show_url_menu(self, event) -> None:
        try:
            self._url_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._url_menu.grab_release()
        return "break"

    def _on_ctrl_a(self, _event=None) -> str:
        self._select_all_url()
        return "break"  # cegah perilaku bawaan Entry

    def _select_all_url(self) -> None:
        self.url_entry.focus()
        try:
            self.url_entry.select_range(0, "end")
            self.url_entry.icursor("end")
        except AttributeError:  # versi CTkEntry lama: lewat entry internal
            self.url_entry._entry.select_range(0, "end")
            self.url_entry._entry.icursor("end")

    def _paste_to_url(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except Exception:  # noqa: BLE001 - clipboard kosong/bukan teks
            return
        if not text:
            return
        try:
            self.url_entry.delete("sel.first", "sel.last")  # timpa teks terseleksi
        except Exception:  # noqa: BLE001 - tidak ada seleksi
            pass
        self.url_entry.insert("insert", text)

    def _copy_from_url(self) -> None:
        try:
            text = self.url_entry.selection_get()
        except Exception:  # noqa: BLE001 - tidak ada teks terseleksi
            text = ""
        if not text.strip():
            text = self.url_entry.get()
        text = text.strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)

    def on_uninstall(self) -> None:
        installed = core.load_manifest().get("installed", {})
        if not installed:
            messagebox.showinfo(
                "Uninstall",
                "Tidak ada prasyarat yang diinstall oleh aplikasi ini.\n"
                "Tidak ada yang perlu di-uninstall.",
            )
            return
        listing = "\n".join(f"• {name} ({kind})" for name, kind in installed.items())
        if not messagebox.askyesno(
            "Uninstall prasyarat",
            "Hapus komponen berikut?\n\n" + listing +
            "\n\nCatatan: folder downloads/ & log/ TIDAK disentuh.",
        ):
            return
        self._start_worker("Meng-uninstall prasyarat...", self._worker_uninstall)

    def on_retry_selected(self) -> None:
        picked = [r["entry"] for r in self._failed_rows if r["var"].get()]
        if not picked:
            messagebox.showinfo("Unduh ulang", "Centang dulu video yang mau diunduh ulang.")
            return
        cookies = self._picked_cookies()
        self._start_worker(
            f"Unduh ulang {len(picked)} video...",
            lambda: self._worker_retry(picked, cookies),
        )

    def on_retry_all(self) -> None:
        for r in self._failed_rows:
            r["var"].set(True)
        self._update_fail_buttons_state()
        self.on_retry_selected()

    def on_clear_history(self) -> None:
        failed = core.load_failed()
        if not failed:
            messagebox.showinfo("Bersihkan riwayat", "Riwayat gagal sudah kosong.")
            return
        if not messagebox.askyesno(
            "Bersihkan riwayat",
            f"Hapus {len(failed)} riwayat video gagal?\n\n"
            "Hasil unduhan di downloads/ TIDAK disentuh.",
        ):
            return
        self._start_worker("Membersihkan riwayat...", self._worker_clear_history)

    # ------------------------------------------------------------------
    # Worker implementations (thread)
    # ------------------------------------------------------------------

    def _worker_info(self, url: str) -> None:
        try:
            if core.detect_url_kind(url) == "playlist" and not core.is_watch_with_playlist(url):
                title, entries = core.fetch_playlist_info(url)
                self._info_cache = {"url": url, "kind": "playlist"}
                self.q.put(("info_playlist", title, len(entries)))
            else:
                info = core.fetch_video_info(url)
                self._info_cache = {"url": url, "kind": "video", "info": info}
                self.q.put(("info_video", info.get("uploader", ""),
                            info.get("duration") or 0, info["title"],
                            core.audio_track_list(info)))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("log", f"✖ Gagal membaca info: {exc}"))
            self.q.put(("summary",
                        "Gagal membaca info dari URL tersebut.\n"
                        "Periksa URL / koneksi internet, lalu coba lagi.", True))

    def _worker_single(self, url: str, fmt: str, acodec: str | None = None,
                       aquality: str | None = None,
                       cookies: str | None = None,
                       audio_extra: dict | None = None) -> None:
        acodec = acodec or "mp3"
        aquality = aquality or "192"
        # Pakai cache Cek Info bila URL sama (hemat 1x fetch metadata)
        info = None
        if self._info_cache and self._info_cache.get("url") == url \
                and self._info_cache.get("kind") == "video":
            info = self._info_cache.get("info")
        if info is None:
            try:
                info = core.fetch_video_info(url)
            except Exception as exc:  # noqa: BLE001
                self.q.put(("log", f"✖ Gagal membaca info video: {exc}"))
                self.q.put(("summary",
                            "Gagal membaca info video.\n"
                            "Periksa URL / koneksi internet, lalu coba lagi.", True))
                return
        title = info["title"]
        self.q.put(("info_video", info.get("uploader", ""),
                    info.get("duration") or 0, title,
                    core.audio_track_list(info)))

        video_url = (
            f"https://www.youtube.com/watch?v={info['id']}" if info.get("id") else url
        )
        label = f"audio {acodec}" if fmt == core.AUDIO_FMT else "video"
        self.q.put(("status", f"⏳ Mengunduh {label}: {title}"))
        core.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

        start = time.time()
        result: dict = {}
        ok = core.download_video(
            video_url, core.DOWNLOADS_DIR, None, fmt,
            self._progress_cb(fmt, batch_fn=lambda p: p),
            audio_codec=acodec, audio_quality=aquality,
            cookies_from_browser=cookies, result=result,
            **(audio_extra or {}))
        elapsed = time.time() - start
        core.log_line(f"SINGLE | {'OK' if ok else 'GAGAL'} | {title} | {url}")
        failed_store = core.load_failed()
        if ok:
            # File sudah utuh di disk — catat riwayat walau user sempat klik
            # Batalkan di ekor proses (cancel race), jangan buang unduhan.
            core.remove_failed_entry(failed_store, url)
            core.remove_failed_entry(failed_store, video_url)
            core.save_failed(failed_store)
            # Catat ke riwayat unduhan sukses
            history = core.load_history()
            core.add_history_entry(
                history, title, url, result.get("path") or str(core.DOWNLOADS_DIR),
                kind="single", fmt=fmt,
                **({"acodec": acodec, "aquality": aquality}
                   if fmt == core.AUDIO_FMT else {}))
            core.save_history(history)
            self.q.put(("history_refresh",))
            self.q.put(("summary",
                        f"✅ Selesai dalam {core.format_duration(elapsed)}\n"
                        f"📁 Hasil tersimpan di: {core.DOWNLOADS_DIR}", False))
        elif self.cancel_event.is_set():
            self.q.put(("log", "🚫 Unduhan dibatalkan user."))
            self.q.put(("summary", "Unduhan dibatalkan.", False))
        else:
            core.add_failed_entry(
                failed_store, "", 0, title, url, fmt, kind="single",
                **({"acodec": acodec, "aquality": aquality}
                   if fmt == core.AUDIO_FMT else {}))
            core.save_failed(failed_store)
            self.q.put(("log", "❌ Video gagal diunduh — dicatat ke Riwayat Gagal."))
            self.q.put(("summary",
                        "❌ Video gagal diunduh.\n"
                        "Coba lagi lewat tab '⚠ Riwayat Gagal' → Unduh ulang.", True))
        self.q.put(("failed_refresh",))

    def _worker_playlist(self, url: str, fmt: str, acodec: str | None = None,
                         aquality: str | None = None,
                         cookies: str | None = None,
                         audio_extra: dict | None = None) -> None:
        acodec = acodec or "mp3"
        aquality = aquality or "192"
        try:
            playlist_title, entries = core.fetch_playlist_info(url)
        except Exception as exc:  # noqa: BLE001
            self.q.put(("log", f"✖ Gagal mengambil daftar playlist: {exc}"))
            self.q.put(("summary",
                        "Gagal mengambil daftar playlist.\n"
                        "Periksa URL / koneksi internet, lalu coba lagi.", True))
            return
        if not entries:
            self.q.put(("summary", "Playlist kosong atau tidak bisa dibaca.", True))
            return
        self.q.put(("info_playlist", playlist_title, len(entries)))

        # Tanya rentang item yang mau diunduh (dijawab di main thread).
        picked = self._ask_playlist_range(len(entries))
        if picked is None:
            self.q.put(("summary", "Unduhan playlist dibatalkan.", False))
            return
        entries = [(i, entries[i - 1]) for i in picked]

        out_dir = core.DOWNLOADS_DIR / core.safe_name(playlist_title)
        out_dir.mkdir(parents=True, exist_ok=True)
        total = len(entries)
        self.q.put(("status", f"⏳ Mengunduh {total} video secara serial..."))

        start = time.time()
        ok_count = fail_count = 0
        failed_store = core.load_failed()
        history = core.load_history()
        try:
            for seq, (i, entry) in enumerate(entries, start=1):
                self._wait_if_paused()
                if self.cancel_event.is_set():
                    break
                video_id = entry.get("id")
                if not video_id:
                    fail_count += 1
                    core.log_line(f"{playlist_title} | {seq}/{total} | GAGAL | (no id)")
                    # Slot tetap maju di bar Total — jangan ada indeks "hilang".
                    self.q.put(("overall", seq / total))
                    continue
                title = entry.get("title") or f"video-{video_id}"
                self.q.put(("video_start", seq, total, title))
                self.q.put(("file_reset",))
                video_url = f"https://www.youtube.com/watch?v={video_id}"
                result: dict = {}
                ok = core.download_video(
                    video_url, out_dir, i, fmt,
                    self._progress_cb(
                        fmt, batch_fn=lambda p, seq=seq: (seq - 1 + p) / total),
                    audio_codec=acodec, audio_quality=aquality,
                    cookies_from_browser=cookies, result=result,
                    **(audio_extra or {}))
                self.q.put(("video_done", seq, total, title, ok))
                if ok:
                    ok_count += 1
                    core.remove_failed_entry(failed_store, video_url)
                    core.add_history_entry(
                        history, title, video_url, result.get("path") or str(out_dir),
                        kind="playlist", fmt=fmt,
                        **({"acodec": acodec, "aquality": aquality}
                           if fmt == core.AUDIO_FMT else {}))
                elif self.cancel_event.is_set():
                    break
                else:
                    fail_count += 1
                    core.add_failed_entry(
                        failed_store, playlist_title, i, title, video_url, fmt,
                        **({"acodec": acodec, "aquality": aquality}
                           if fmt == core.AUDIO_FMT else {}))
                core.log_line(
                    f"{playlist_title} | {seq}/{total} | {'OK' if ok else 'GAGAL'} | {title} | {video_url}"
                )
                self.q.put(("overall", seq / total))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            core.save_failed(failed_store)
            core.save_history(history)
        self.q.put(("history_refresh",))

        if self.cancel_event.is_set():
            self.q.put((
                "summary",
                f"🚫 Dibatalkan. Sementara itu {ok_count} video sudah terunduh.",
                False,
            ))
        else:
            self.q.put((
                "summary",
                f"✅ Selesai: {ok_count} berhasil · {fail_count} gagal · "
                f"total {core.format_duration(time.time() - start)}\n"
                f"📁 Hasil tersimpan di: {out_dir}",
                fail_count > 0,
            ))
        self.q.put(("failed_refresh",))

    def _ask_playlist_range(self, total: int) -> list[int] | None:
        """Dialog pilih rentang item playlist (dijalankan dari worker via event).

        Mengirim event ke main thread (dialog Tk hanya boleh di main thread)
        dan menunggu jawaban lewat queue sementara.
        """
        resp: queue.Queue = queue.Queue(maxsize=1)
        self.q.put(("ask_playlist_range", total, resp))
        try:
            answer = resp.get(timeout=300)  # user punya 5 menit memutuskan
        except queue.Empty:
            return None
        return answer

    def _dialog_playlist_range(self, total: int) -> list[int] | None:
        """Dialog input rentang (main thread). Return daftar nomor / None."""
        dialog = ctk.CTkInputDialog(
            title="Pilih video playlist",
            text=(f"Playlist berisi {total} video.\n\n"
                  "Masukkan nomor yang mau diunduh:\n"
                  "  • kosongkan = SEMUA video\n"
                  "  • rentang   = 5-10\n"
                  "  • beberapa  = 1,3,7\n"
                  "  • campuran  = 2-4,9,11-12"),
        )
        spec = dialog.get_input()
        if spec is None:  # dialog ditutup
            return None
        picked = core.parse_playlist_range(spec, total)
        while picked is None:
            dialog = ctk.CTkInputDialog(
                title="Format tidak valid",
                text=(f"Nomor harus 1-{total}.\nContoh: 5-10 atau 1,3,7 "
                      "(kosongkan untuk semua):"),
            )
            spec = dialog.get_input()
            if spec is None:
                return None
            picked = core.parse_playlist_range(spec, total)
        return picked

    def _worker_retry(self, entries: list[dict],
                      cookies: str | None = None) -> None:
        self.q.put((
            "status",
            f"⏳ Mengunduh ulang {len(entries)} video (maks {core.MAX_RETRIES}x/video)...",
        ))
        start = time.time()
        ok_count = fail_count = 0
        success_urls: set[str] = set()
        failed_list = core.load_failed()
        history = core.load_history()

        try:
            for n, entry in enumerate(entries, start=1):
                self._wait_if_paused()
                if self.cancel_event.is_set():
                    break
                title = entry.get("title") or "?"
                url = entry.get("url") or ""
                fmt = entry.get("fmt") or core.VIDEO_RESOLUTIONS[core.DEFAULT_RESOLUTION][1]
                acodec = entry.get("acodec")
                aquality = entry.get("aquality")
                kind = entry.get("kind") or "playlist"
                playlist_label = entry.get("playlist") or ""
                if kind == "single" or not playlist_label:
                    out_dir = core.DOWNLOADS_DIR
                    dl_index: int | None = None
                else:
                    out_dir = core.DOWNLOADS_DIR / core.safe_name(playlist_label)
                    dl_index = entry.get("index") or 0
                out_dir.mkdir(parents=True, exist_ok=True)
                self.q.put(("video_start", n, len(entries), title))
                self.q.put(("file_reset",))

                ok = False
                result: dict = {}
                for attempt in range(1, core.MAX_RETRIES + 1):
                    self._wait_if_paused()
                    if self.cancel_event.is_set():
                        break
                    self.q.put(("status", f"⏳ [{n}/{len(entries)}] {title} — percobaan {attempt}/{core.MAX_RETRIES}"))
                    if core.download_video(
                        url, out_dir, dl_index, fmt,
                        self._progress_cb(
                            fmt, batch_fn=lambda p, n=n: (n - 1 + p) / len(entries)),
                        audio_codec=acodec or "mp3", audio_quality=aquality or "192",
                        cookies_from_browser=cookies, result=result):
                        ok = True
                        break
                self.q.put(("video_done", n, len(entries), title, ok))
                if ok:
                    ok_count += 1
                    success_urls.add(url)
                    core.add_history_entry(
                        history, title, url, result.get("path") or str(out_dir),
                        kind=kind, fmt=fmt,
                        **({"acodec": acodec, "aquality": aquality}
                           if fmt == core.AUDIO_FMT and acodec else {}))
                    core.log_line(f"UNDUH-ULANG | OK | {title} | {url}")
                elif self.cancel_event.is_set():
                    break
                else:
                    fail_count += 1
                    core.log_line(f"UNDUH-ULANG | GAGAL ({core.MAX_RETRIES}x) | {title} | {url}")
                self.q.put(("overall", n / len(entries)))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            failed_list[:] = [e for e in failed_list if e.get("url") not in success_urls]
            core.save_failed(failed_list)
            core.save_history(history)
        self.q.put(("history_refresh",))

        if self.cancel_event.is_set():
            self.q.put(("summary", f"🚫 Dibatalkan. {ok_count} video sudah terunduh ulang.", False))
        else:
            self.q.put((
                "summary",
                f"✅ Selesai: {ok_count} berhasil diunduh ulang · {fail_count} tetap gagal · "
                f"{core.format_duration(time.time() - start)}",
                fail_count > 0,
            ))
        self.q.put(("failed_refresh",))

    def _worker_clear_history(self) -> None:
        count = len(core.load_failed())
        try:
            core.FAILED_FILE.unlink(missing_ok=True)
        except OSError as exc:
            self.q.put(("summary", f"Gagal menghapus riwayat: {exc}", True))
            return
        core.log_line(f"BERSIH-RIWAYAT | {count} entri riwayat gagal dihapus")
        self.q.put(("log", f"🗑 {count} riwayat gagal dihapus (downloads/ aman)."))
        self.q.put(("summary", f"✅ {count} riwayat gagal sudah dihapus.", False))

    def _worker_clear_history_success(self) -> None:
        """Hapus riwayat unduhan SUKSES (history.json) — file di disk tidak disentuh."""
        count = len(core.load_history())
        core.clear_history()
        core.log_line(f"BERSIH-RIWAYAT-SUKSES | {count} entri riwayat unduhan dihapus")
        self.q.put(("log", f"🗑 {count} riwayat unduhan dihapus (file di downloads/ aman)."))
        self.q.put(("history_refresh",))
        self.q.put(("summary", f"✅ {count} riwayat unduhan sudah dihapus.", False))

    def _worker_redownload(self, entries: list[dict], choice: dict,
                           cookies: str | None = None) -> None:
        """Unduh ulang entri riwayat dengan format pilihan (boleh beda).

        choice: {"fmt", "codec", "quality", "label"} dari FormatChoiceDialog.
        Entri dicatat ULANG ke riwayat (entri baru di depan) setelah sukses.
        """
        fmt = choice["fmt"]
        acodec = choice.get("codec") or "mp3"
        aquality = choice.get("quality") or "192"
        total = len(entries)
        self.q.put(("status",
                    f"⏳ Unduh ulang {total} entri sebagai {choice['label']}..."))
        start = time.time()
        ok_count = fail_count = 0
        history = core.load_history()
        failed_store = core.load_failed()

        for n, entry in enumerate(entries, start=1):
            self._wait_if_paused()
            if self.cancel_event.is_set():
                break
            title = entry.get("title") or "?"
            url = entry.get("url") or ""
            if not url:
                fail_count += 1
                continue
            # Tujuan: ikuti lokasi asli — entri playlist kembali ke folder
            # playlist (prefix NN), entri single ke downloads/ tanpa prefix.
            path = entry.get("path") or ""
            is_playlist = entry.get("kind") == "playlist" and path.count(os.sep) >= 2
            if is_playlist:
                # path bentuk: downloads\<nama playlist>\NN_<judul>.<ext>
                parts = path.split(os.sep)
                out_dir = core.BASE_DIR / os.sep.join(parts[:-1])
                try:
                    dl_index: int | None = int(parts[-1].split("_", 1)[0])
                except (ValueError, IndexError):
                    dl_index = None
            else:
                out_dir = core.DOWNLOADS_DIR
                dl_index = None
            out_dir.mkdir(parents=True, exist_ok=True)

            self.q.put(("video_start", n, total, title))
            self.q.put(("file_reset",))
            self.q.put(("status",
                        f"⏳ [{n}/{total}] {title} — {choice['label']}"))
            result: dict = {}
            ok = core.download_video(
                url, out_dir, dl_index, fmt,
                self._progress_cb(
                    fmt, batch_fn=lambda p, n=n: (n - 1 + p) / total),
                audio_codec=acodec, audio_quality=aquality,
                cookies_from_browser=cookies, result=result)
            self.q.put(("video_done", n, total, title, ok))
            if ok:
                ok_count += 1
                core.add_history_entry(
                    history, title, url, result.get("path") or str(out_dir),
                    kind=entry.get("kind") or "single", fmt=fmt,
                    **({"acodec": acodec, "aquality": aquality}
                       if fmt == core.AUDIO_FMT else {}))
                core.log_line(f"UNDUH-ULANG-RIWAYAT | OK | {title} | {url}")
            else:
                fail_count += 1
                if not self.cancel_event.is_set():
                    core.add_failed_entry(
                        failed_store, entry.get("playlist") or "",
                        entry.get("index") or 0, title, url, fmt,
                        kind=entry.get("kind") or "single",
                        **({"acodec": acodec, "aquality": aquality}
                           if fmt == core.AUDIO_FMT else {}))
                core.log_line(f"UNDUH-ULANG-RIWAYAT | GAGAL | {title} | {url}")
            self.q.put(("overall", n / total))

        core.save_history(history)
        core.save_failed(failed_store)
        self.q.put(("history_refresh",))
        self.q.put(("failed_refresh",))
        elapsed = core.format_duration(time.time() - start)
        if self.cancel_event.is_set():
            self.q.put(("summary",
                        f"🚫 Dibatalkan. {ok_count} entri sudah terunduh ulang.", False))
        else:
            self.q.put((
                "summary",
                f"✅ Unduh ulang selesai: {ok_count} berhasil · {fail_count} gagal · "
                f"{elapsed}\n{choice['label']}",
                fail_count > 0,
            ))

    def _worker_setup(self) -> None:
        with contextlib.redirect_stdout(QueueWriter(self.q)):
            core.setup_prereqs()
        self.q.put(("status_refresh",))

    def _worker_update(self) -> None:
        if core.ytdlp_version() is None:
            self.q.put(("summary",
                        "yt-dlp belum terinstall.\nGunakan tombol 'Install Prasyarat' dulu.", True))
            return
        with contextlib.redirect_stdout(QueueWriter(self.q)):
            core.update_ytdlp()
        self.q.put(("status_refresh",))

    def _worker_uninstall(self) -> None:
        manifest = core.load_manifest()
        installed = manifest.get("installed", {})
        if "yt-dlp" in installed:
            self.q.put(("log", "⏳ Menghapus yt-dlp (pip uninstall)..."))
            try:
                core.run_pip(["uninstall", "-y", "yt-dlp"])
            except OSError as exc:
                self.q.put(("log", f"✖ Gagal uninstall yt-dlp: {exc}"))
        if "ffmpeg" in installed:
            self.q.put(("log", "⏳ Menghapus ffmpeg portable (tools/ffmpeg/)..."))
            shutil.rmtree(core.FFMPEG_DIR, ignore_errors=True)
            if core.TOOLS_DIR.exists() and not any(core.TOOLS_DIR.iterdir()):
                core.TOOLS_DIR.rmdir()
        core.MANIFEST_FILE.unlink(missing_ok=True)
        core.log_line("UNINSTALL | prasyarat diinstall script sudah dihapus")
        self.q.put(("summary",
                    "✅ Prasyarat yang diinstall aplikasi sudah dihapus.\n"
                    "Folder downloads/ & log/ TETAP ADA.", False))
        self.q.put(("status_refresh",))

    # ------------------------------------------------------------------
    # Refresh data tampilan
    # ------------------------------------------------------------------

    def refresh_status(self) -> None:
        version = core.ytdlp_version()
        if version:
            self.chip_ytdlp.configure(
                text=f"yt-dlp {version} ✔", text_color="#4ade80"
            )
        else:
            self.chip_ytdlp.configure(
                text="yt-dlp: belum ada ✖", text_color="#f87171"
            )
        if core.ffmpeg_path() and core.ffprobe_path():
            self.chip_ffmpeg.configure(text="ffmpeg ✔", text_color="#4ade80")
        else:
            self.chip_ffmpeg.configure(text="ffmpeg ✖", text_color="#fbbf24")

    def refresh_failed_list(self) -> None:
        for w in self.fail_scroll.winfo_children():
            w.destroy()
        self._failed_rows.clear()
        failed = core.load_failed()
        if not failed:
            ctk.CTkLabel(
                self.fail_scroll,
                text="✨ Tidak ada video gagal.\nVideo yang gagal diunduh akan tercatat di sini "
                     "dan bisa diunduh ulang.",
                justify="center", text_color=("#6b7280", "#9ca3af"),
            ).pack(pady=24)
        for n, entry in enumerate(failed, start=1):
            kind = entry.get("kind") or "playlist"
            source = (
                "(single)" if kind == "single" or not entry.get("playlist")
                else entry.get("playlist", "")
            )
            row = ctk.CTkFrame(self.fail_scroll, corner_radius=10)
            row.pack(fill="x", padx=4, pady=4)
            var = ctk.BooleanVar(value=False)
            cb = ctk.CTkCheckBox(row, text="", width=28, variable=var,
                                 command=self._update_fail_buttons_state)
            cb.pack(side="left", padx=(10, 4), pady=10)
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side="left", fill="x", expand=True, pady=8)
            ctk.CTkLabel(
                texts, text=f"{n}. {entry.get('title', '?')}",
                font=("Segoe UI", 12, "bold"), anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                texts, text=f"{source} · {entry.get('url', '?')}",
                font=("Segoe UI", 11), anchor="w",
                text_color=("#6b7280", "#9ca3af"),
            ).pack(anchor="w")
            self._failed_rows.append({"var": var, "entry": entry})
        self._update_fail_buttons_state()

    def refresh_history_list(self) -> None:
        """Render ulang tab ✅ Riwayat Unduhan dari history.json."""
        for w in self.hist_scroll.winfo_children():
            w.destroy()
        self._hist_rows: list[dict] = []
        entries = core.load_history()
        if not entries:
            ctk.CTkLabel(
                self.hist_scroll,
                text="📭 Belum ada riwayat unduhan.\n"
                     "Video/audio yang berhasil diunduh akan tercatat di sini "
                     "beserta tanggal & lokasi filenya.",
                justify="center", text_color=("#6b7280", "#9ca3af"),
            ).pack(pady=24)
        for n, entry in enumerate(entries, start=1):
            row = ctk.CTkFrame(self.hist_scroll, corner_radius=10)
            row.pack(fill="x", padx=4, pady=4)
            var = ctk.BooleanVar(value=False)
            cb = ctk.CTkCheckBox(
                row, text="", width=28, variable=var,
                command=self._update_hist_buttons_state,
            )
            cb.pack(side="left", padx=(10, 4), pady=10)
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side="left", fill="x", expand=True, pady=8)
            ctk.CTkLabel(
                texts, text=f"{n}. {entry.get('title', '?')}",
                font=("Segoe UI", 12, "bold"), anchor="w",
            ).pack(anchor="w")
            kind = "single" if entry.get("kind") == "single" else "playlist"
            fmt_note = ""
            if entry.get("acodec"):
                fmt_note = f" · audio {entry['acodec']}"
            meta = (f"{entry.get('time', '?')} · ({kind}{fmt_note}) · "
                    f"{entry.get('path', '?')}")
            ctk.CTkLabel(
                texts, text=meta, font=("Segoe UI", 11), anchor="w",
                text_color=("#6b7280", "#9ca3af"),
            ).pack(anchor="w")
            self._hist_rows.append({"var": var, "entry": entry})
        self._update_hist_buttons_state()

    def _update_hist_buttons_state(self) -> None:
        if self.busy:
            return
        has = bool(self._hist_rows)
        checked = [r for r in self._hist_rows if r["var"].get()]
        any_checked = bool(checked)
        one_checked = len(checked) == 1
        self.btn_hist_clear.configure(state="normal" if has else "disabled")
        # Buka File/Folder: hanya masuk akal utk 1 entri terpilih
        self.btn_hist_open_file.configure(
            state="normal" if one_checked else "disabled")
        self.btn_hist_open_folder.configure(
            state="normal" if one_checked else "disabled")
        # Salin Link: 1 atau banyak entri sama-sama bisa
        self.btn_hist_copy_link.configure(
            state="normal" if any_checked else "disabled")
        self.btn_hist_redownload.configure(
            state="normal" if any_checked else "disabled")
        self.btn_hist_to_queue.configure(
            state="normal" if any_checked else "disabled")

    def _checked_hist_entries(self) -> list[dict]:
        """Entri riwayat yang dicentang (multi-pilih)."""
        return [r["entry"] for r in self._hist_rows if r["var"].get()]


    # ------------------------------------------------------------------
    # Queue unduhan manual
    # ------------------------------------------------------------------

    def _fmt_label(self, fmt: str) -> str:
        """Label ringkas utk item queue dari kode format yt-dlp."""
        if fmt == core.AUDIO_FMT:
            return "🎵 Audio (MP3)"
        for label, f in self._res_fmt.items():
            if f == fmt:
                return f"🎬 Video ({label})"
        return f"🎬 Video ({fmt})"

    def on_add_to_queue(self) -> None:
        """Tambahkan URL + format terpilih ke queue (tanpa akses network)."""
        url = self._get_url()
        if url is None:
            return
        if core.is_watch_with_playlist(url):
            self.q.put(("show_scope",))
        else:
            self.q.put(("hide_scope",))
        if any(it["url"] == url for it in self._queue_items):
            messagebox.showwarning(
                "Tambah ke Queue",
                "URL ini sudah ada di queue.\n"
                "Hapus dulu entri lamanya bila mau mengganti format.",
            )
            return
        scope = self._resolve_scope(url)
        fmt = self._picked_format()
        if fmt == core.AUDIO_FMT:
            acodec, aquality = self._picked_audio()
            audio_extra = self._picked_audio_extra()
            qtxt = "" if "lossless" in self.afmt_menu.get() \
                else f" · {self.aq_menu.get()}"
            label = f"🎵 Audio ({self.afmt_menu.get()}{qtxt})"
        else:
            acodec = aquality = None
            audio_extra = None
            label = self._fmt_label(fmt)
        if scope == "playlist":
            label += " · 📂 seluruh playlist"
        self._queue_items.append({
            "url": url, "fmt": fmt, "scope": scope,
            "acodec": acodec, "aquality": aquality, "label": label,
            "audio_extra": audio_extra,
        })
        self.url_entry.delete(0, "end")
        self.refresh_queue_list()
        self.log(f"➕ Masuk queue ({len(self._queue_items)} item): {url}")

    def on_remove_from_queue(self, url: str) -> None:
        self._queue_items = [it for it in self._queue_items if it["url"] != url]
        self.refresh_queue_list()

    def on_clear_queue(self) -> None:
        if not self._queue_items:
            messagebox.showinfo("Kosongkan Queue", "Queue sudah kosong.")
            return
        note = (
            "\n\nCatatan: item yang sedang diproses tetap dijalankan sampai selesai."
            if self.busy else ""
        )
        if not messagebox.askyesno(
            "Kosongkan Queue",
            f"Hapus {len(self._queue_items)} URL dari queue?{note}",
        ):
            return
        self._queue_items.clear()
        self.refresh_queue_list()
        self.log("🗑 Queue dikosongkan.")

    def on_run_queue(self) -> None:
        if not self._queue_items:
            messagebox.showinfo(
                "Jalankan Queue",
                "Queue masih kosong.\n"
                "Tambahkan URL dulu lewat tombol '➕ Tambah ke Queue'.",
            )
            return
        if not core.ytdlp_installed():
            if messagebox.askyesno(
                "Prasyarat belum ada",
                "yt-dlp belum terinstall di komputer ini.\nInstall sekarang?",
            ):
                self._start_worker("Menginstall prasyarat...", self._worker_setup)
            return
        if not (core.ffmpeg_path() and core.ffprobe_path()):
            self.q.put((
                "log",
                "⚠️ ffmpeg/ffprobe tidak terdeteksi lengkap — item queue kemungkinan "
                "MEMBUTUHKAN ffmpeg (merge video+audio / ekstrak MP3). "
                "Gunakan tombol 'Install Prasyarat' bila unduhan gagal.",
            ))
        base_delay = float(self.queue_delay_menu.get())
        cookies = self._picked_cookies()
        self._start_worker("Menjalankan queue...",
                           lambda: self._worker_queue(base_delay, cookies))

    def refresh_queue_list(self) -> None:
        for w in self.queue_scroll.winfo_children():
            w.destroy()
        if not self._queue_items:
            ctk.CTkLabel(
                self.queue_scroll,
                text="📋 Queue kosong.\n\n"
                     "Tempel URL lalu klik '➕ Tambah ke Queue' — ulangi untuk URL lain "
                     "(format/resolusi boleh berbeda per item),\n"
                     "lalu klik '▶ Jalankan Queue' untuk mengunduh semuanya sekaligus.",
                justify="center", text_color=("#6b7280", "#9ca3af"),
            ).pack(pady=24)
        for n, item in enumerate(self._queue_items, start=1):
            row = ctk.CTkFrame(self.queue_scroll, corner_radius=10)
            row.pack(fill="x", padx=4, pady=4)
            ctk.CTkLabel(
                row, text=f"{n}.", font=("Segoe UI", 12, "bold")
            ).pack(side="left", padx=(10, 2))
            texts = ctk.CTkFrame(row, fg_color="transparent")
            texts.pack(side="left", fill="x", expand=True, pady=8)
            ctk.CTkLabel(
                texts, text=item["url"], font=("Segoe UI", 12, "bold"), anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                texts, text=item["label"], font=("Segoe UI", 11), anchor="w",
                text_color=("#6b7280", "#9ca3af"),
            ).pack(anchor="w")
            ctk.CTkButton(
                row, text="✖", width=36, height=30,
                fg_color=("#9ca3af", "#4b5563"), hover_color=("#6b7280", "#6b7280"),
                command=lambda u=item["url"]: self.on_remove_from_queue(u),
            ).pack(side="right", padx=10)
        self._update_queue_buttons_state()

    def _update_queue_buttons_state(self) -> None:
        if self.busy:
            return
        has = bool(self._queue_items)
        self.btn_queue_run.configure(
            text=f"▶ Jalankan Queue ({len(self._queue_items)})",
            state="normal" if has else "disabled",
        )
        self.btn_queue_clear.configure(state="normal" if has else "disabled")

    def _anti_bot_wait(self, base_delay: float) -> bool:
        """Jeda acak antar video queue: 1-2x nilai dasar, minimal QUEUE_DELAY_MIN_S.

        Tidur dipecah per 0.25 dtk supaya tombol Batalkan tetap responsif.
        False = user membatalkan saat jeda.
        """
        delay = max(random.uniform(base_delay, base_delay * 2), QUEUE_DELAY_MIN_S)
        end = time.time() + delay
        while True:
            self._wait_if_paused()  # jeda anti-bot ikut bisa dijeda
            if self.cancel_event.is_set():
                return False
            remain = end - time.time()
            if remain <= 0:
                return True
            self.q.put(("status", f"⏸ Jeda anti-bot: menunggu {remain:.0f} dtk..."))
            time.sleep(min(0.25, remain))

    def _worker_queue(self, base_delay: float,
                      cookies: str | None = None) -> None:
        # Snapshot; URL yang ditambahkan saat queue berjalan masuk run berikutnya.
        items = list(self._queue_items)
        total = len(items)
        self.q.put(("status", f"⏳ Menjalankan queue ({total} item)..."))
        start = time.time()
        ok_items = fail_items = 0   # per item queue
        vid_ok = vid_fail = 0       # per video (entri playlist ikut terhitung)
        download_no = 0             # jeda anti-bot: video PERTAMA langsung jalan
        failed_store = core.load_failed()
        history = core.load_history()

        try:
            for n, item in enumerate(items, start=1):
                self._wait_if_paused()
                if self.cancel_event.is_set():
                    break
                url, fmt, scope = item["url"], item["fmt"], item["scope"]
                acodec = item.get("acodec") or "mp3"
                aquality = item.get("aquality") or "192"
                audio_extra = item.get("audio_extra")
                self.q.put(("item_start", n, total, url))
                self.q.put(("file_reset",))

                if scope == "playlist":
                    try:
                        playlist_title, entries = core.fetch_playlist_info(url)
                    except Exception as exc:  # noqa: BLE001
                        self.q.put(("log", f"✖ [Queue {n}/{total}] Gagal mengambil playlist: {exc}"))
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | GAGAL | (playlist) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.q.put(("queue_advance", url))
                        continue
                    if not entries:
                        # Playlist kosong/tak terbaca = kegagalan item, bukan sukses.
                        self.q.put(("log",
                                    f"✖ [Queue {n}/{total}] Playlist kosong/tidak bisa dibaca: {url}"))
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | GAGAL | (playlist kosong) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.q.put(("queue_advance", url))
                        continue
                    out_dir = core.DOWNLOADS_DIR / core.safe_name(playlist_title)
                    out_dir.mkdir(parents=True, exist_ok=True)
                    self.q.put(("info_playlist", playlist_title, len(entries)))
                    item_ok = True
                    for i, entry in enumerate(entries, start=1):
                        self._wait_if_paused()
                        if self.cancel_event.is_set():
                            break
                        video_id = entry.get("id")
                        if not video_id:
                            item_ok = False
                            vid_fail += 1
                            core.log_line(
                                f"QUEUE | {playlist_title} | {i}/{len(entries)} | "
                                f"GAGAL | (no id) | {url}")
                            continue
                        title = entry.get("title") or f"video-{video_id}"
                        self.q.put(("status",
                                    f"⏳ [Queue {n}/{total}] ({i}/{len(entries)}) {title}"))
                        video_url = f"https://www.youtube.com/watch?v={video_id}"
                        download_no += 1
                        if download_no > 1 and not self._anti_bot_wait(base_delay):
                            break
                        result: dict = {}
                        ok = core.download_video(
                            video_url, out_dir, i, fmt,
                            self._progress_cb(
                                fmt,
                                batch_fn=lambda p, n=n, i=i: (
                                    n - 1 + (i - 1 + p) / max(len(entries), 1)
                                ) / total),
                            audio_codec=acodec, audio_quality=aquality,
                            cookies_from_browser=cookies, result=result,
                            **(audio_extra or {}))
                        self.q.put((
                            "log",
                            f"{'✅' if ok else '❌'} [Queue {n}/{total}] "
                            f"({i}/{len(entries)}) {title}",
                        ))
                        if ok:
                            vid_ok += 1
                            core.remove_failed_entry(failed_store, video_url)
                            core.add_history_entry(
                                history, title, video_url,
                                result.get("path") or str(out_dir),
                                kind="playlist", fmt=fmt,
                                **({"acodec": acodec, "aquality": aquality}
                                   if fmt == core.AUDIO_FMT else {}))
                        else:
                            item_ok = False
                            vid_fail += 1
                            if self.cancel_event.is_set():
                                break
                            core.add_failed_entry(
                                failed_store, playlist_title, i, title, video_url, fmt,
                                **({"acodec": acodec, "aquality": aquality}
                                   if fmt == core.AUDIO_FMT else {}))
                        core.log_line(
                            f"QUEUE | {playlist_title} | {i}/{len(entries)} | "
                            f"{'OK' if ok else 'GAGAL'} | {title} | {video_url}"
                        )
                        self.q.put(("overall", (n - 1 + i / max(len(entries), 1)) / total))
                else:
                    info = None
                    if (self._info_cache and self._info_cache.get("url") == url
                            and self._info_cache.get("kind") == "video"):
                        info = self._info_cache.get("info")
                    if info is None:
                        try:
                            info = core.fetch_video_info(url)
                        except Exception as exc:  # noqa: BLE001
                            self.q.put(("log", f"✖ [Queue {n}/{total}] Gagal membaca info video: {exc}"))
                    if info is None:
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | SINGLE | GAGAL | (info gagal) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.q.put(("queue_advance", url))
                        continue
                    title = info.get("title") or url
                    video_url = (
                        f"https://www.youtube.com/watch?v={info['id']}" if info.get("id") else url
                    )
                    label = f"audio {acodec}" if fmt == core.AUDIO_FMT else "video"
                    self.q.put(("status", f"⏳ [Queue {n}/{total}] Mengunduh {label}: {title}"))
                    core.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
                    download_no += 1
                    result2: dict = {}
                    if download_no > 1 and not self._anti_bot_wait(base_delay):
                        ok = False
                    else:
                        ok = core.download_video(
                            video_url, core.DOWNLOADS_DIR, None, fmt,
                            self._progress_cb(
                                fmt, batch_fn=lambda p, n=n: (n - 1 + p) / total),
                            audio_codec=acodec, audio_quality=aquality,
                            cookies_from_browser=cookies, result=result2,
                            **(audio_extra or {}))
                    core.log_line(f"QUEUE | SINGLE | {'OK' if ok else 'GAGAL'} | {title} | {url}")
                    if ok:
                        vid_ok += 1
                        core.remove_failed_entry(failed_store, url)
                        core.remove_failed_entry(failed_store, video_url)
                        core.add_history_entry(
                            history, title, url,
                            result2.get("path") or str(core.DOWNLOADS_DIR),
                            kind="single", fmt=fmt,
                            **({"acodec": acodec, "aquality": aquality}
                               if fmt == core.AUDIO_FMT else {}))
                    else:
                        vid_fail += 1
                        if not self.cancel_event.is_set():
                            core.add_failed_entry(
                                failed_store, "", 0, title, url, fmt, kind="single",
                                **({"acodec": acodec, "aquality": aquality}
                                   if fmt == core.AUDIO_FMT else {}))
                    item_ok = ok

                # Item yang dihentikan user (cancel saat item berjalan) BUKAN
                # kegagalan — samakan dgn semantik worker playlist & single.
                if item_ok:
                    ok_items += 1
                elif self.cancel_event.is_set():
                    self.q.put(("queue_advance", url))
                    break
                else:
                    fail_items += 1
                self.q.put(("overall", n / total))
                self.q.put(("queue_advance", url))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            core.save_failed(failed_store)
            core.save_history(history)
        self.q.put(("history_refresh",))
        skipped = total - (ok_items + fail_items)
        if self.cancel_event.is_set():
            text = (f"🚫 Queue dibatalkan. {ok_items} item selesai "
                    f"({vid_ok} video berhasil).")
            if skipped:
                text += f" {skipped} item belum diproses."
        else:
            text = (f"✅ Queue selesai: {ok_items} item berhasil · {fail_items} gagal · "
                    f"{vid_ok} video terunduh · {core.format_duration(time.time() - start)}")
        self.q.put(("summary", text, fail_items > 0))
        self.q.put(("failed_refresh",))


def main() -> None:
    # WAJIB sebelum window dibuat: lepas dari grup taskbar pythonw.exe
    # (icon taskbar salah grup = tampil icon Python) — lihat set_app_user_model_id.
    set_app_user_model_id()
    # Default aman sebelum settings dibaca: paksa IPv4 agar request jaringan
    # pertama (mis. WARP Traffic & DNS/HTTPS) tidak kena bot-check YouTube.
    # _load_settings() akan menyesuaikan bila user memilih mode otomatis.
    core.enable_force_ipv4()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Dibatalkan user. Sampai jumpa! 👋")
