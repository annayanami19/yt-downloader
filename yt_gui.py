#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YT DOWNLOAD — GUI HTML (antarmuka grafis pywebview untuk yt_download.py)

Tampilan modern berbasis HTML/CSS/JS (folder ui/) yang ditampilkan dalam
window native Windows via pywebview (WebView2 — runtime bawaan Windows,
TANPA browser bundel & TANPA dependency frontend). Fallback tampilan lama
tersedia lewat legacy/YT-DOWNLOAD-GUI-LEGACY.bat (legacy/yt_gui_legacy.py).

Fitur (paritas penuh dgn GUI legacy):
  - Tempel URL video/playlist -> Cek Info -> MP4 + resolusi, atau audio:
    codec (MP3/M4A/Opus/Vorbis/FLAC/ALAC/WAV) + bitrate kbps / VBR q0-q9
  - Progres realtime: bar total (playlist), bar per-file, kecepatan & ETA
  - URL watch+list: pilih cakupan "Video ini saja" / "Seluruh playlist"
  - Batalkan unduhan di tengah jalan (tidak dicatat sebagai gagal)
  - Halaman Riwayat Gagal: pilih video -> unduh ulang (maks MAX_RETRIES/video)
  - Queue unduhan manual: banyak URL dalam SATU klik, serial + jeda anti-bot
  - Riwayat Unduhan: buka file/folder, salin link, unduh ulang dgn format
    BEDA (dialog pilih format), masukkan kembali ke Queue
  - Install prasyarat, Update yt-dlp, Buka folder, Uninstall — tanpa konsol
  - Semua log aktivitas tampil di halaman Log (log harian tetap ditulis core)

Perilaku progres (WAJIB — sama dengan GUI legacy):
  - Baris "Total" bergerak mengikuti video yang SEDANG berjalan (bukan hanya
    saat video selesai) — fraksi batch dibawa tiap event progres.
  - Baris "File": progres DASH (video+audio terpisah) digabung oleh
    core.ProgressAggregator — bar tidak menyentuh 100% lalu turun lagi.
  - Fase ffmpeg (merge/ekstrak) tanpa persen: baris File berputar
    (indeterminate), baris Total tetap deterministik.
  - Setelah selesai bar berhenti di 100% dan baru direset saat unduhan
    berikutnya dimulai.

Arsitektur:
  - Logika unduh/prasyarat 100% dari yt_download.py (dipakai ulang, tanpa duplikasi)
  - Pekerjaan berat jalan di threading.Thread daemon (pola sama dgn legacy);
    UI tidak pernah disentuh langsung dari worker — semua lewat queue event
  - Poller thread mengambil event dari queue dan MEM-BATCH-nya menjadi SATU
    panggilan evaluate_js('window.__pushEvents([...])') per ~80 ms — hemat
    (bukan 1 call per event, bukan HTTP polling)
  - JS -> Python lewat pywebview bridge (pywebview.api.method = promise);
    method API berjalan di thread terpisah dan HANYAH menerima state form
    sebagai parameter eksplisit — tidak membaca widget apa pun (pelajaran
    bug v2.4 "main thread is not in main loop")
  - Dialog yang butuh jawaban (rentang playlist, konfirmasi, pilih format)
    = push event ke JS -> JS menampilkan modal -> jawab lewat
    api.answer_modal() yang diantarkan kembali ke worker via queue sementara
    (timeout 300 dtk — persis semantik legacy)

Launcher Windows: klik ganda YT-DOWNLOAD-GUI.bat (auto-install pywebview).
"""

from __future__ import annotations

import contextlib
import ctypes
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


def _ensure_pywebview() -> bool:
    """Pastikan pywebview tersedia; install sendiri bila belum ada."""
    try:
        import webview  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-U", "pywebview"],
            check=False,
        )
        import webview  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


if not _ensure_pywebview():
    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            "Gagal menyiapkan tampilan GUI (pywebview).\n"
            "Jalankan manual di CMD:\n\n    pip install -U pywebview\n\n"
            "lalu buka lagi YT-DOWNLOAD-GUI.bat",
            "YT DOWNLOAD — GUI",
            0x10,
        )
    except Exception:  # noqa: BLE001
        pass
    sys.exit(1)

import webview  # noqa: E402

import yt_download as core  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
ASSETS_DIR = BASE_DIR / "assets"
SETTINGS_FILE = BASE_DIR / "settings.json"
REFRESH_S = 0.08          # interval poller event -> UI (dulu REFRESH_MS=80)
ASK_TIMEOUT_S = 300       # user punya 5 menit menjawab modal (persis legacy)

# AppUserModelID — identitas aplikasi utk taskbar Windows. WAJIB di-set
# SEBELUM window dibuat agar window TIDAK digabung ke grup pythonw.exe.
APP_USER_MODEL_ID = "AnnaYanami.YTDownload.3"

WINDOW_TITLE = "YT DOWNLOAD — Unduh Video & Playlist YouTube"


def set_app_user_model_id() -> bool:
    """Set AppUserModelID proses (ctypes, tanpa dependency baru)."""
    try:
        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        hr = shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        return hr == 0  # S_OK
    except Exception:  # noqa: BLE001 - non-Windows / API tak ada: abaikan
        return False


def flash_taskbar() -> bool:
    """Flash icon taskbar (FlashWindowEx) — penanda hasil selesai saat window
    tidak fokus. Tanpa dependency baru; non-Windows diam saja."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_uint),
                ("hwnd", ctypes.c_void_p),
                ("dwFlags", ctypes.c_uint),
                ("uCount", ctypes.c_uint),
                ("dwTimeout", ctypes.c_uint),
            ]

        # Cari window utama proses ini (pywebview WinForms/WebView2)
        hwnd_main = None

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum(h, _l):
            nonlocal hwnd_main
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value == os.getpid() and user32.IsWindowVisible(h):
                hwnd_main = h
                return False
            return True

        user32.EnumWindows(_enum, None)
        if not hwnd_main:
            return False
        info = FLASHWINFO(
            ctypes.sizeof(FLASHWINFO), hwnd_main,
            0x0000000C,  # FLASHW_ALL (ICON + CAPTION)
            3, 0,
        )
        return bool(user32.FlashWindowEx(ctypes.byref(info)))
    except Exception:  # noqa: BLE001
        return False


def beep() -> None:
    """Bell ringan (winsound bawaan Windows); non-Windows diam saja."""
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK)
    except Exception:  # noqa: BLE001
        pass


# ----------------------------------------------------------------------
# Konstanta pilihan (dipush ke JS lewat get_bootstrap)
# ----------------------------------------------------------------------

# Pilihan cookies — v3.1: cookies MANUAL dari Pengaturan (divalidasi dulu),
# menggantikan dropdown nama-browser. COOKIES_MAP dipertahankan hanya untuk
# kompatibilitas settings.json lama (nilai browser -> fallback "Tidak ada").
COOKIES_OPTIONS = ["Tidak ada", "Cookies tersimpan"]
COOKIES_MAP = {
    "Chrome": "chrome", "Edge": "edge", "Firefox": "firefox",
    "Brave": "brave", "Opera": "opera", "Vivaldi": "vivaldi",
}
COOKIES_FILE = BASE_DIR / "cookies.txt"  # kredensial — di-gitignore

# Cookie login YouTube khas — minimal SALAH SATU harus ada agar cookies
# dianggap valid (riset WebSearch 2025: __Secure-1PSID/__Secure-3PSID +
# PSIDTS; SID & LOGIN_INFO auth utama). Tanpa ini = cookies tamu/bukan YT.
YT_AUTH_COOKIES = ("SID", "__Secure-1PSID", "__Secure-3PSID", "LOGIN_INFO")

# Jaringan: WARP Traffic & DNS (HTTPS) membalas IPv6 duluan -> YouTube minta
# sign-in. Paksa IPv4 membuat aplikasi tetap jalan tanpa mematikan WARP.
IPV4_CHOICES = ["Paksa IPv4 (untuk WARP)", "Otomatis (IPv4/IPv6)"]

# Jeda anti-bot khusus queue — rekomendasi wiki yt-dlp utk sesi tamu:
# 5-10 dtk antar video; di bawah itu rawan soft-block/CAPTCHA. Batas minimal
# TIDAK bisa diubah dari UI (dijaga di backend).
QUEUE_DELAY_MIN_S = 5.0
QUEUE_DELAY_CHOICES = ["5", "8", "10", "15", "20", "30", "60"]  # nilai dasar (dtk)

# Opsi audio — codec sesuai tabel ACODECS FFmpegExtractAudio yt-dlp;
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

# Resolusi video — dari core, dilengkapi label utk JS.
RESOLUTION_OPTIONS = [
    {"label": core.VIDEO_RESOLUTIONS[k][0] if k != "5" else "Best (tertinggi)",
     "fmt": core.VIDEO_RESOLUTIONS[k][1]}
    for k in ("1", "2", "3", "4", "5")
]
RES_FMT_BY_LABEL = {r["label"]: r["fmt"] for r in RESOLUTION_OPTIONS}
DEFAULT_RES_LABEL = "720p"


def _netscape_line(name: str, value: str, domain: str = ".youtube.com",
                   secure: bool = True, expiry: int = 0) -> str:
    """Satu baris cookie format Netscape (7 kolom tab-separated)."""
    flag = "TRUE" if domain.startswith(".") else "FALSE"
    return "\t".join([
        domain, flag, "/", "TRUE" if secure else "FALSE", str(expiry), name, value,
    ])


NETSCAPE_HEADER = (
    "# Netscape HTTP Cookie File\n"
    "# http://curl.haxx.se/rfc/cookie_spec.html\n"
    "# Dibuat lokal oleh YT DOWNLOAD — jangan dibagikan (berisi sesi login)\n"
)


def parse_cookies_text(text: str) -> tuple[int, bool, str]:
    """Parse cookies manual (auto-detect) -> (jumlah, ada_auth_youtube, format).

    Format diterima (keputusan user: keduanya, auto-detect):
      1. Netscape cookies.txt — baris 7 kolom tab-separated; header opsional
         (ditambah otomatis saat menulis bila tidak ada).
      2. Header "name=value; name2=value2" (dicopy dari DevTools) —
         dikonversi ke Netscape dgn domain .youtube.com, path /, secure.
    has_auth: minimal SATU cookie login YouTube khas (YT_AUTH_COOKIES) —
    tanpa itu dianggap bukan sesi login YouTube (invalid). Parse lokal —
    tanpa network (keputusan user).
    """
    if not text or not text.strip():
        return 0, False, "kosong"
    pairs: list[tuple[str, str]] = []
    fmt = "header"
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:  # baris Netscape: domain<TAB>flag<TAB>path<TAB>secure<TAB>expiry<TAB>name<TAB>value
            fmt = "netscape"
            pairs.append((parts[5].strip(), parts[6].strip()))
    if fmt != "netscape":
        for part in text.replace("\n", "; ").split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            name, _, value = part.partition("=")
            name, value = name.strip(), value.strip()
            if name and value:
                pairs.append((name, value))
    if not pairs:
        return 0, False, fmt
    has_auth = any(name in YT_AUTH_COOKIES for name, _v in pairs)
    return len(pairs), has_auth, fmt


def build_netscape_file(text: str) -> str:
    """Konversi input cookies (Netscape/header) -> isi file cookies.txt
    Netscape lengkap dengan header wajib yt-dlp."""
    lines = [NETSCAPE_HEADER.rstrip("\n")]
    count = 0
    seen_lines: set[str] = set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:  # Netscape: pertahankan apa adanya
            out = "\t".join(parts[:7])
            if out not in seen_lines:
                seen_lines.add(out)
                lines.append(out)
                count += 1
    if count == 0:  # header format -> konversi
        for part in (text or "").replace("\n", "; ").split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            name, _, value = part.partition("=")
            name, value = name.strip(), value.strip()
            if name and value:
                lines.append(_netscape_line(name, value))
                count += 1
    return "\n".join(lines) + ("\n" if count else "")


def parse_quality_value(label: str) -> str:
    """Label kualitas audio GUI -> nilai `preferredquality` yt-dlp.

    Angka >=10 = bitrate kbps (CBR); 0-9 = VBR -q:a (0 terbaik).
    """
    m = re.search(r"VBR q(\d+)", label)
    if m:
        return m.group(1)
    m = re.search(r"(\d+)\s*kbps", label)
    return m.group(1) if m else "192"


# UserCancel tinggal di core supaya download_video bisa membedakan cancel
# dari error tak terduga — GUI hanya melemparnya dari callback.
UserCancel = core.UserCancel


class QueueWriter:
    """Stream penulisan -> queue event "log"/"status".

    Dipakai utk redirect_stdout() saat memanggil fungsi CLI (setup/update)
    di worker thread, supaya print()-nya tampil di halaman Log GUI.
    """

    def __init__(self, app: "App"):
        self.app = app

    def write(self, s: str) -> None:
        for part in re.split(r"[\r\n]", s):
            text = part.strip()
            if not text:
                continue
            if re.match(r"^\d+\s*%", text):  # progres unduhan ffmpeg (murni %)
                self.app.emit(("status", f"⏳ Mengunduh ffmpeg portable... {text}"))
            else:
                self.app.emit(("log", text))

    def flush(self) -> None:
        pass


class App:
    """Backend GUI: state + worker + event bus + bridge ke JS.

    Semua event UI dikirim sebagai tuple lewat emit() -> queue -> poller
    thread -> evaluate_js batch. Worker TIDAK PERNAH menyentuh JS langsung.
    """

    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()   # pause kooperatif (Fitur Jeda)
        self._info_cache: dict | None = None   # hasil Cek Info utk URL sama
        self._queue_items: list[dict] = []     # antrean URL tambahan manual
        self._queue_lock = threading.Lock()    # _queue_items disentuh API & worker
        # Peta label track audio -> format_id-nya (dari hasil Cek Info)
        self._audio_tracks: dict[str, list[str]] = {}
        self._settings_lock = threading.Lock()

        # Pelacak progres (dipakai worker thread lewat _progress_cb)
        self._stream_done_bytes = 0  # byte stream yt-dlp yang sudah selesai
        # Pelacak progres (dipakai saat menangani event queue)
        self._total_frac = 0.0      # progres batch keseluruhan (0-1)
        self._seq_index = 0         # nomor video ke- dalam batch (0 = tunggal)
        self._seq_total = 0         # jumlah video dalam batch (0 = tunggal)
        self._seq_prefix = "Video"  # label baris Total: "Video" / "Item"
        self._last_summary: str | None = None  # worker_done tak boleh menimpanya

        # Modal menunggu jawaban: ask_id -> queue jawaban
        self._pending_modal: dict[int, queue.Queue] = {}
        self._modal_id = 0
        self._modal_lock = threading.Lock()

        self.window: webview.Window | None = None
        self._js_ready = False
        self._buffer: list = []          # event sebelum JS siap
        self._buffer_lock = threading.Lock()
        self._closing_confirmed = False  # guard utk on_confirm_exit

    # ------------------------------------------------------------------
    # Event bus: emit -> queue -> poller -> evaluate_js (batch)
    # ------------------------------------------------------------------

    def emit(self, ev: tuple) -> None:
        """Worker & API memanggil ini — event antri untuk dikirim ke JS."""
        self.q.put(ev)

    def _flush_to_js(self, events: list) -> None:
        """Kirim batch event ke JS via SATU panggilan evaluate_js (hemat).

        Sekalian hook notifikasi native (summary) & snapshot queue
        (queue_advance). Event saat JS belum siap (halaman belum loaded)
        dibuffer di sini — guard di SATU tempat, walau event datang dari
        jalur mana pun (poller maupun langsung).
        """
        if self.window is None or not events:
            return
        with self._buffer_lock:
            if not self._js_ready:
                self._buffer.extend(events)
                return
        for ev in events:
            kind = ev[0] if ev else ""
            if kind == "summary":
                self._notify_native(
                    bool(ev[2]) if len(ev) > 2 else False)
            elif kind == "queue_advance":
                # Kirim snapshot queue terbaru (batch berikutnya)
                self.refresh_queue_list()
        try:
            payload = json.dumps(events, ensure_ascii=False)
            self.window.evaluate_js(f"window.__pushEvents({payload})")
        except Exception as exc:  # noqa: BLE001 - window sudah ditutup dll
            try:
                self.q.put(("log", f"✖ Kirim event ke UI gagal: {exc}"))
            except Exception:  # noqa: BLE001
                pass

    def _notify_native(self, is_error: bool) -> None:
        """Bell + flash taskbar + prefix ✅/❌ di judul window (6 dtk).

        Replikasi notify() legacy — hasil unduhan tak terlewat walau user
        sedang tidak melihat window.
        """
        try:
            beep()
            flash_taskbar()
        except Exception:  # noqa: BLE001
            pass
        if self.window is not None:
            try:
                mark = "❌" if is_error else "✅"
                self.window.set_title(f"{mark} {WINDOW_TITLE}")
                timer = threading.Timer(6.0, self._restore_title)
                timer.daemon = True
                timer.start()
            except Exception:  # noqa: BLE001
                pass

    def _restore_title(self) -> None:
        try:
            if self.window is not None:
                self.window.set_title(WINDOW_TITLE)
        except Exception:  # noqa: BLE001
            pass

    def poller(self) -> None:
        """Ambil event dari queue & batch ke JS tiap REFRESH_S.

        Buffering saat JS belum siap ditangani _flush_to_js (guard tunggal).
        """
        while True:
            time.sleep(REFRESH_S)
            events: list = []
            try:
                while True:
                    events.append(self.q.get_nowait())
            except queue.Empty:
                pass
            if events:
                self._flush_to_js(events)

    def on_ready(self) -> None:
        """Dipanggil dari JS setelah pywebviewready: flush buffer + bootstrap."""
        with self._buffer_lock:
            self._js_ready = True
            buffered, self._buffer = self._buffer, []
        if buffered:
            self._flush_to_js(buffered)
        self.emit(("boot", self.get_bootstrap()))

    # ------------------------------------------------------------------
    # Bootstrap & settings
    # ------------------------------------------------------------------

    def get_bootstrap(self) -> dict:
        """Satu call dari JS: konstanta pilihan + settings + status chip."""
        st = self._read_settings()
        return {
            "resolutions": RESOLUTION_OPTIONS,
            "defaultResolution": DEFAULT_RES_LABEL,
            "audioCodecs": AUDIO_CODEC_LABELS,
            "audioQualities": AUDIO_QUALITY_LABELS,
            "volume": VOLUME_LABELS,
            "channels": CHANNEL_LABELS,
            "audioLangAuto": AUDIO_LANG_AUTO,
            "cookies": COOKIES_OPTIONS,
            "cookiesValid": bool(st.get("cookies_valid")),
            "cookiesCount": int(st.get("cookies_count") or 0),
            "autoPaste": st.get("auto_paste", True),
            "ipv4": IPV4_CHOICES,
            "queueDelays": QUEUE_DELAY_CHOICES,
            "settings": st,
            "status": self._status_snapshot(),
            "title": WINDOW_TITLE,
        }

    def _status_snapshot(self) -> dict:
        version = core.ytdlp_version()
        return {
            "ytdlpVersion": version,           # None = belum terinstall
            "ffmpegOk": bool(core.ffmpeg_path() and core.ffprobe_path()),
        }

    def _read_settings(self) -> dict:
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def api_save_settings(self, data: dict) -> None:
        """Simpan preferensi (dari JS) ke settings.json — best-effort."""
        allowed = {
            "resolution", "fmt", "audio_codec", "audio_quality", "volume",
            "channels", "audio_tags", "queue_delay", "cookies", "force_ipv4",
            "auto_paste", "cookies_valid", "cookies_count",
        }
        clean = {k: v for k, v in (data or {}).items() if k in allowed}
        try:
            with self._settings_lock:
                SETTINGS_FILE.write_text(
                    json.dumps(clean, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
        except (OSError, TypeError):
            pass  # settings hilang bukan error fatal

    def api_apply_ipv4_mode(self, force_ipv4: bool) -> None:
        """Terapkan pilihan mode IPv4 ke modul inti (core)."""
        if force_ipv4:
            core.enable_force_ipv4()
        else:
            core.disable_force_ipv4()

    # ------------------------------------------------------------------
    # Modal yang menunggu jawaban (dari worker thread)
    # ------------------------------------------------------------------

    def _ask_modal(self, kind: str, data: dict | None = None) -> tuple[int, queue.Queue]:
        """Buat tiket modal + antri untuk ditampilkan di JS."""
        with self._modal_lock:
            self._modal_id += 1
            ask_id = self._modal_id
            resp: queue.Queue = queue.Queue(maxsize=1)
            self._pending_modal[ask_id] = resp
        self.emit(("modal", {"id": ask_id, "kind": kind, **(data or {})}))
        return ask_id, resp

    def api_answer_modal(self, ask_id: int, value) -> None:
        """Jawaban modal dari JS -> antri ke worker yang menunggu."""
        with self._modal_lock:
            resp = self._pending_modal.pop(ask_id, None)
        if resp is None:
            return  # sudah timeout / tidak dikenal — abaikan
        try:
            resp.put_nowait(value)
        except queue.Full:
            pass

    def _wait_answer(self, resp: queue.Queue):
        """Tunggu jawaban modal (worker thread) — timeout 300 dtk."""
        try:
            return resp.get(timeout=ASK_TIMEOUT_S)
        except queue.Empty:
            return None

    def _wait_modal(self, kind: str, data: dict | None = None):
        """Gabungan _ask_modal + _wait_answer: buka modal, tunggu jawaban."""
        _id, resp = self._ask_modal(kind, data)
        return self._wait_answer(resp)

    # ------------------------------------------------------------------
    # Worker helpers (threading) — pola persis legacy
    # ------------------------------------------------------------------

    def _start_worker(self, task: str, target) -> bool:
        if self.busy:
            self.emit(("modal_info", "Sedang sibuk",
                       "Ada proses yang sedang berjalan.\n"
                       "Tunggu sampai selesai atau klik Batalkan."))
            return False
        self.cancel_event.clear()
        self._set_busy(True, task)

        def wrap():
            try:
                target()
            except Exception as exc:  # noqa: BLE001 - laporkan apa pun ke GUI
                self.emit(("log", "✖ Error tak terduga:\n" + traceback.format_exc()))
                self.emit(("summary", f"Terjadi error: {exc}", True))
            finally:
                # WAJIB: state busy di PYTHON juga dilepas di sini — legacy
                # melepasnya via handler worker_done di main thread Tkinter;
                # di backend HTML handler-nya di JS, jadi Python sendiri yang
                # harus me-set self.busy=False (tanpa ini semua aksi berikut
                # ditolak "Sedang sibuk" selamanya).
                self._set_busy(False)
                self.emit(("worker_done",))

        threading.Thread(target=wrap, daemon=True).start()
        return True

    def _set_busy(self, on: bool, task: str = "") -> None:
        self.busy = on
        # Tugas baru mulai dalam keadaan tidak dijeda.
        self.pause_event.clear()
        if on:
            self.emit(("busy", True, task))
            self.emit(("progress_reset",))
        else:
            self.emit(("busy", False, task))

    def _progress_cb(self, fmt: str = "", batch_fn=None):
        """Callback progres yt-dlp utk GUI + titik pembatalan.

        fmt: selector format yt-dlp — dipakai menebak awal jumlah stream
        (selector gabungan "+" = video+audio terpisah).
        batch_fn: fungsi (pct_video 0-1) -> fraksi batch 0-1, dipakai
        menerjemahkan progres video ini ke posisinya dalam keseluruhan
        batch/queue. None = baris Total tidak diikutkan dari sini.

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
                self.emit(("postprocess", d.get("status"), d.get("label")))
                return
            if kind == "done":
                self.emit(("file_done", batch_fn(1.0) if batch_fn else None))
                return

            status = d.get("status")
            if status not in ("downloading", "finished"):
                return
            # Agregator memetakan stream (video+audio) ke satu persen supaya
            # bar tidak menyentuh 100% lalu jatuh saat stream kedua mulai.
            pct, done, tot = agg.update(d)
            self.emit((
                "file_progress", pct,
                core.format_size(done) if done else "",
                core.format_size(tot) if tot else "",
                core.format_speed(d.get("speed")), d.get("eta"),
                batch_fn(pct) if batch_fn else None,
            ))

        return cb

    def _wait_if_paused(self) -> None:
        """Titik tunggu pause kooperatif — HANYA dipanggil dari worker thread."""
        while self.pause_event.is_set() and not self.cancel_event.is_set():
            time.sleep(0.2)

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
            self.emit(("status", f"⏸ Jeda anti-bot: menunggu {remain:.0f} dtk..."))
            time.sleep(min(0.25, remain))

    # ------------------------------------------------------------------
    # Validasi input (dipanggil di API thread — tidak membaca widget)
    # ------------------------------------------------------------------

    def _validate_url(self, url: str) -> str | None:
        url = (url or "").strip()
        if not url:
            self.emit(("modal_warn", "URL kosong",
                       "Tempel dulu URL video/playlist YouTube ke kolom URL."))
            return None
        if not core.is_youtube_url(url):
            self.emit(("modal_warn", "URL tidak dikenali",
                       "URL tidak terlihat seperti video/playlist YouTube.\n\n"
                       "Contoh video   : https://www.youtube.com/watch?v=dQw4w9WgXcQ\n"
                       "                  https://youtu.be/dQw4w9WgXcQ\n"
                       "Contoh playlist: https://www.youtube.com/playlist?list=PL..."))
            return None
        return url

    def _check_prereq_info(self) -> bool:
        if not core.ytdlp_installed():
            self.emit(("modal_warn", "Prasyarat belum ada",
                       "yt-dlp belum terinstall di komputer ini.\n"
                       "Klik 'Install Prasyarat' dulu, lalu coba lagi."))
            return False
        return True

    def _resolve_scope(self, url: str, scope: str | None) -> str:
        """'video' | 'playlist' — dari pilihan cakupan JS / jenis URL."""
        if core.is_watch_with_playlist(url):
            return "playlist" if scope == "playlist" else "video"
        return core.detect_url_kind(url)

    def _picked_format(self, fmt_kind: str, resolution: str) -> str:
        if fmt_kind == "audio":
            return core.AUDIO_FMT
        return RES_FMT_BY_LABEL.get(resolution, core.VIDEO_RESOLUTIONS["3"][1])

    def _picked_audio_extra(self, volume: str, channel: str, tags: bool,
                            alang: str) -> dict:
        """Opsi audio tambahan utk core.download_video.

        audio_normalize: loudnorm; audio_channels: 'normal'|'mono';
        audio_tags: metadata + cover art. Track spesifik (label hasil Cek
        Info) = format_id persis — lebih presisi dari kode bahasa.
        """
        track_ids = (
            self._audio_tracks.get(alang) if alang and alang != AUDIO_LANG_AUTO
            else None
        )
        return {
            "audio_normalize": "Loudnorm" in (volume or ""),
            "audio_channels": "mono" if channel == "Mono" else "normal",
            "audio_tags": bool(tags),
            "audio_lang": (
                alang if (alang and alang != AUDIO_LANG_AUTO and not track_ids)
                else None
            ),
            "audio_track_ids": track_ids,
        }

    def _warn_ffmpeg_missing(self) -> None:
        if not (core.ffmpeg_path() and core.ffprobe_path()):
            self.emit((
                "log",
                "⚠️ ffmpeg/ffprobe tidak terdeteksi lengkap — mode ini kemungkinan "
                "MEMBUTUHKAN ffmpeg (merge video+audio / ekstrak MP3). "
                "Gunakan tombol 'Install Prasyarat' bila unduhan gagal.",
            ))

    def _fmt_label(self, fmt: str) -> str:
        """Label ringkas utk item queue dari kode format yt-dlp."""
        if fmt == core.AUDIO_FMT:
            return "🎵 Audio (MP3)"
        for label, f in RES_FMT_BY_LABEL.items():
            if f == fmt:
                return f"🎬 Video ({label})"
        return f"🎬 Video ({fmt})"

    def _hist_fmt_label(self, entry: dict) -> str:
        """Label ringkas format entri riwayat (utk ditampilkan di dialog)."""
        if entry.get("acodec"):
            q = entry.get("aquality") or "192"
            return f"🎵 Audio ({entry['acodec'].upper()} {q})"
        fmt = entry.get("fmt") or ""
        for label, f in RES_FMT_BY_LABEL.items():
            if f == fmt:
                return f"🎬 Video ({label})"
        return f"🎬 Video ({fmt})" if fmt else ""

    # ------------------------------------------------------------------
    # Refresh data tampilan — data ter-embed di event (JS tidak perlu call)
    # ------------------------------------------------------------------

    def refresh_status(self) -> None:
        self.emit(("status_refresh", self._status_snapshot()))

    def refresh_failed_list(self) -> None:
        self.emit(("failed_refresh", core.load_failed()))

    def refresh_history_list(self) -> None:
        self.emit(("history_refresh", core.load_history()))

    def refresh_queue_list(self) -> None:
        with self._queue_lock:
            items = [
                {"url": it["url"], "label": it["label"]}
                for it in self._queue_items
            ]
        self.emit(("queue_refresh", items))

    # ------------------------------------------------------------------
    # API dipanggil JS (window.pywebview.api.*) — thread terpisah
    # ------------------------------------------------------------------

    def api_on_ready(self) -> None:
        """JS siap: flush buffer event, refresh semua data awal."""
        self.on_ready()
        self.refresh_status()
        self.refresh_failed_list()
        self.refresh_history_list()
        self.refresh_queue_list()
        self.emit(("log", "Selamat datang! Tempel URL lalu klik Mulai Unduh — atau "
                         "Tambah ke Queue untuk mengunduh banyak URL sekaligus."))

    def api_check_info(self, url: str) -> None:
        url = self._validate_url(url)
        if url is None or not self._check_prereq_info():
            return
        self.emit(("show_scope", core.is_watch_with_playlist(url)))
        self._start_worker("Mengambil info...", lambda: self._worker_info(url))

    def api_start_download(self, payload: dict) -> None:
        url = self._validate_url(payload.get("url"))
        if url is None:
            return
        if not core.ytdlp_installed():
            answer = self._wait_modal("confirm", {
                "title": "Prasyarat belum ada",
                "message": "yt-dlp belum terinstall di komputer ini.\nInstall sekarang?",
            })
            if answer:
                self._start_worker("Menginstall prasyarat...", self._worker_setup)
            return

        scope = self._resolve_scope(url, payload.get("scope"))
        self.emit(("show_scope", core.is_watch_with_playlist(url)))
        fmt_kind = "audio" if payload.get("fmtKind") == "audio" else "video"
        fmt = self._picked_format(fmt_kind, payload.get("resolution") or "")
        if fmt == core.AUDIO_FMT:
            acodec = AUDIO_CODEC_MAP.get(payload.get("acodec") or "MP3", "mp3")
            aquality = parse_quality_value(payload.get("aquality") or "192 kbps (bawaan)")
            audio_extra = self._picked_audio_extra(
                payload.get("volume") or "", payload.get("channel") or "",
                bool(payload.get("tags")), payload.get("alang") or "",
            )
        else:
            acodec = aquality = None
            audio_extra = None
        cookie_args = self._cookie_args_from_choice(payload.get("cookies"))
        self._warn_ffmpeg_missing()

        if scope == "playlist":
            self._start_worker(
                "Mengambil daftar playlist...",
                lambda: self._worker_playlist(url, fmt, acodec, aquality, cookie_args, audio_extra))
        else:
            self._start_worker(
                "Menyiapkan unduhan...",
                lambda: self._worker_single(url, fmt, acodec, aquality, cookie_args, audio_extra))

    def api_cancel(self) -> None:
        if not self.busy:
            return
        self.cancel_event.set()
        self.emit(("status", "⏳ Membatalkan setelah potongan file selesai..."))

    def api_pause_toggle(self) -> bool:
        """Jeda/lanjut (kooperatif): worker berhenti di antara potongan file.

        yt-dlp tidak mendukung pause di tengah potongan unduhan — jeda efektif
        di antara potongan/chunk, antar video playlist, dan antar item queue.
        Return: True = sekarang DIJEDA.
        """
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.emit(("pause_state", False))
            self.emit(("status", "▶ Melanjutkan unduhan..."))
            return False
        if not self.busy:
            return False
        self.pause_event.set()
        self.emit(("pause_state", True))
        self.emit(("status", "⏸ Dijeda — berhenti setelah potongan berjalan selesai..."))
        return True

    def api_setup(self) -> None:
        self._start_worker("Menginstall prasyarat...", self._worker_setup)

    def api_update_ytdlp(self) -> None:
        self._start_worker("Memperbarui yt-dlp...", self._worker_update)

    def api_open_downloads(self) -> None:
        core.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        self._open_path(str(core.DOWNLOADS_DIR))

    def _open_path(self, path: str) -> None:
        try:
            os.startfile(path)  # noqa: S606 - Windows Explorer
        except OSError as exc:
            self.emit(("modal_warn", "Buka path", f"Gagal membuka:\n\n{path}\n\n{exc}"))

    def api_uninstall(self) -> None:
        installed = core.load_manifest().get("installed", {})
        if not installed:
            self.emit(("modal_info", "Uninstall",
                       "Tidak ada prasyarat yang diinstall oleh aplikasi ini.\n"
                       "Tidak ada yang perlu di-uninstall."))
            return
        listing = "\n".join(f"• {name} ({kind})" for name, kind in installed.items())
        answer = self._wait_modal("confirm", {
            "title": "Uninstall prasyarat",
            "message": "Hapus komponen berikut?\n\n" + listing +
                       "\n\nCatatan: folder downloads/ & log/ TIDAK disentuh.",
        })
        if answer:
            self._start_worker("Meng-uninstall prasyarat...", self._worker_uninstall)

    def api_retry_failed(self, urls: list) -> None:
        """Unduh ulang video gagal — urls = daftar URL dari checkbox JS."""
        failed = core.load_failed()
        by_url = {e.get("url"): e for e in failed}
        picked = [by_url[u] for u in (urls or []) if u in by_url]
        if not picked:
            self.emit(("modal_info", "Unduh ulang",
                       "Centang dulu video yang mau diunduh ulang."))
            return
        cookie_args = self._current_cookie_args()
        self._start_worker(
            f"Unduh ulang {len(picked)} video...",
            lambda: self._worker_retry(picked, cookie_args),
        )

    def _cookie_args_from_choice(self, choice: str | None) -> dict:
        """Argumen cookies utk core.download_video sesuai pilihan (v3.1).

        'Cookies tersimpan' + valid + cookies.txt ada -> {'cookiefile': path}.
        Pilihan tersimpan tapi invalid/file hilang -> {} + log peringatan
        (unduhan lanjut sebagai tamu). 'Tidak ada'/None -> {} (tamu).
        """
        if choice == "Cookies tersimpan":
            st = self._read_settings()
            if st.get("cookies_valid") and COOKIES_FILE.exists():
                return {"cookiefile": str(COOKIES_FILE)}
            self.emit(("log", "⚠️ Cookies tersimpan tidak valid/berkas hilang — "
                              "unduhan lanjut tanpa cookies (cek Pengaturan)."))
        return {}

    def _current_cookie_args(self) -> dict:
        """Cookie args dari pilihan tersimpan di settings.json."""
        return self._cookie_args_from_choice(self._read_settings().get("cookies"))

    def _set_cookies_state(self, valid: bool, count: int = 0) -> None:
        """Setel status validasi cookies di settings.json (bukan isi cookies)."""
        data = self._read_settings()
        data["cookies_valid"] = bool(valid)
        data["cookies_count"] = int(count) if valid else 0
        # Pilihan yang menunjuk cookies hilang/invalid dikembalikan ke default
        if not valid and data.get("cookies") == "Cookies tersimpan":
            data["cookies"] = "Tidak ada"
        self.api_save_settings(data)

    def api_check_cookies(self, text: str) -> dict:
        """Validasi cookies manual (parse LOKAL, tanpa network — keputusan user)
        + simpan ke cookies.txt bila valid.

        Isi cookies TIDAK pernah di-log — hanya jumlah & status valid.
        Return: {"valid", "count", "message"} utk ditampilkan di Pengaturan.
        """
        count, has_auth, fmt = parse_cookies_text(text or "")
        if count <= 0:
            self._set_cookies_state(False)
            return {"valid": False, "count": 0, "message":
                    "Tidak ada cookie yang bisa dibaca. Tempel isi cookies.txt "
                    "(Netscape, dari ekstensi 'Get cookies.txt LOCALLY') atau "
                    "format header 'name=value; ...' (dari DevTools)."}
        if not has_auth:
            self._set_cookies_state(False)
            return {"valid": False, "count": count, "message":
                    f"{count} cookie terbaca tapi TIDAK terlihat cookie login "
                    "YouTube (butuh minimal salah satu: SID / __Secure-1PSID / "
                    "__Secure-3PSID / LOGIN_INFO). Ekspor cookies saat SUDAH "
                    "LOGIN di youtube.com."}
        content = build_netscape_file(text or "")
        try:
            # Newline konsisten LF — FAQ yt-dlp: mixed CRLF/LF = HTTP 400.
            # open() eksplisit (bukan Path.write_text): argumen newline= pada
            # write_text baru ada di Python 3.10+ — aplikasi mendukung 3.9.
            with open(COOKIES_FILE, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        except OSError as exc:
            return {"valid": False, "count": count, "message":
                    f"Gagal menyimpan cookies.txt: {exc}"}
        self._set_cookies_state(True, count)
        return {"valid": True, "count": count, "message":
                f"✔ Cookies valid ({count} cookie, format {fmt}) — tersimpan "
                "lokal, siap dipilih di halaman Unduh."}

    def api_clear_cookies(self) -> None:
        """Hapus cookies tersimpan (file + status) — isi tidak pernah di-log."""
        try:
            COOKIES_FILE.unlink(missing_ok=True)
        except OSError as exc:
            self.emit(("log", f"✖ Gagal menghapus cookies.txt: {exc}"))
            return
        self._set_cookies_state(False)
        self.emit(("log", "🗑 Cookies tersimpan dihapus."))

    def api_clear_failed_history(self) -> None:
        failed = core.load_failed()
        if not failed:
            self.emit(("modal_info", "Bersihkan riwayat", "Riwayat gagal sudah kosong."))
            return
        answer = self._wait_modal("confirm", {
            "title": "Bersihkan riwayat",
            "message": f"Hapus {len(failed)} riwayat video gagal?\n\n"
                       "Hasil unduhan di downloads/ TIDAK disentuh.",
        })
        if answer:
            self._start_worker("Membersihkan riwayat...", self._worker_clear_history)

    def api_redownload(self, urls: list, choice: dict | None) -> None:
        """Unduh ulang entri riwayat — choice dari modal pilih format JS.

        choice: {"fmtKind": "video"/"audio", "resolution": label, "codec": label,
        "quality": label} — format boleh BEDA dari unduhan aslinya.
        """
        history = core.load_history()
        by_url = {e.get("url"): e for e in history}
        checked = [by_url[u] for u in (urls or []) if u in by_url]
        if not checked:
            self.emit(("modal_info", "Unduh ulang",
                       "Centang dulu entri riwayat yang mau diunduh ulang."))
            return
        if choice is None:  # modal ditutup — tidak jadi
            return
        fmt_kind = "audio" if choice.get("fmtKind") == "audio" else "video"
        if fmt_kind == "audio":
            codec = AUDIO_CODEC_MAP.get(choice.get("codec") or "MP3", "mp3")
            fmt = core.AUDIO_FMT
            label = f"🎵 Audio ({choice.get('codec') or 'MP3'})"
        else:
            codec = None
            fmt = RES_FMT_BY_LABEL.get(choice.get("resolution") or "",
                                       core.VIDEO_RESOLUTIONS["3"][1])
            label = f"🎬 Video ({choice.get('resolution')})"
        quality = parse_quality_value(choice.get("quality") or "192 kbps (bawaan)")
        payload_choice = {"fmt": fmt, "codec": codec, "quality": quality, "label": label}
        cookie_args = self._current_cookie_args()
        self._start_worker(
            f"Unduh ulang {len(checked)} entri...",
            lambda: self._worker_redownload(checked, payload_choice, cookie_args),
        )

    def api_history_to_queue(self, urls: list) -> None:
        """Masukkan entri riwayat kembali ke Queue — tanpa paste ulang URL.

        Format item queue memakai format TERAKHIR yang tercatat di riwayat.
        """
        history = core.load_history()
        by_url = {e.get("url"): e for e in history}
        checked = [by_url[u] for u in (urls or []) if u in by_url]
        if not checked:
            self.emit(("modal_info", "Tambah ke Queue", "Centang dulu entri riwayat."))
            return
        added, skipped = 0, 0
        with self._queue_lock:
            for entry in checked:
                url = entry.get("url") or ""
                if not url or any(it["url"] == url for it in self._queue_items):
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
            self.emit(("log", f"➕ {added} entri riwayat masuk queue (dari halaman Riwayat)."))
        if skipped:
            self.emit(("log", f"ℹ️ {skipped} entri dilewati (URL kosong / sudah ada di queue)."))

    def api_copy_to_clipboard(self, urls: list) -> None:
        """Salin URL entri terpilih ke clipboard (satu per baris).

        Backend pakai win32 clipboard langsung (ctypes) — cepat & tanpa
        dialog permission browser.
        """
        urls = [u for u in (urls or []) if u]
        if not urls:
            self.emit(("modal_info", "Salin Link", "Entri terpilih tidak punya URL."))
            return
        text = "\n".join(urls)
        if _clipboard_set(text):
            if len(urls) == 1:
                self.emit(("log", f"📋 Link disalin: {urls[0]}"))
                self.emit(("status", "📋 Link disalin ke clipboard."))
            else:
                self.emit(("log", f"📋 {len(urls)} link disalin ke clipboard (satu per baris)."))
                self.emit(("status", f"📋 {len(urls)} link disalin ke clipboard."))
        else:
            self.emit(("modal_warn", "Salin Link", "Gagal menyalin ke clipboard."))

    def api_get_clipboard(self) -> str | None:
        """Isi clipboard (teks) atau None — utk tombol Paste & auto-paste."""
        return _clipboard_get()

    def api_clear_history_success(self) -> None:
        entries = core.load_history()
        if not entries:
            self.emit(("modal_info", "Bersihkan riwayat", "Riwayat unduhan sudah kosong."))
            return
        answer = self._wait_modal("confirm", {
            "title": "Bersihkan riwayat unduhan",
            "message": f"Hapus {len(entries)} riwayat unduhan?\n\n"
                       "File hasil unduhan di downloads/ TIDAK disentuh — hanya daftarnya "
                       "yang dibersihkan.",
        })
        if answer:
            self._start_worker(
                "Membersihkan riwayat unduhan...", self._worker_clear_history_success)

    def api_open_history_file(self, url: str) -> None:
        entry = self._history_entry(url)
        if entry is None:
            return
        path = core.BASE_DIR / entry.get("path", "")
        if path.is_file() or path.is_dir():
            self._open_path(str(path))
        else:
            self.emit(("modal_warn", "Buka File",
                       "File tidak ditemukan (mungkin sudah dipindah/dihapus):\n\n"
                       f"{path}"))

    def api_open_history_folder(self, url: str) -> None:
        entry = self._history_entry(url)
        if entry is None:
            return
        path = core.BASE_DIR / entry.get("path", "")
        folder = path if path.is_dir() else path.parent
        if folder.exists():
            self._open_path(str(folder))
        else:
            self.emit(("modal_warn", "Buka Folder", f"Folder tidak ditemukan:\n\n{folder}"))

    def _history_entry(self, url: str) -> dict | None:
        if not url:
            self.emit(("modal_info", "Riwayat Unduhan", "Pilih dulu satu entri riwayat."))
            return None
        for entry in core.load_history():
            if entry.get("url") == url:
                return entry
        self.emit(("modal_info", "Riwayat Unduhan", "Entri riwayat tidak ditemukan."))
        return None

    # ----- Queue -----

    def api_add_to_queue(self, payload: dict) -> None:
        """Tambahkan URL + format terpilih ke queue (tanpa akses network)."""
        url = self._validate_url(payload.get("url"))
        if url is None:
            return
        with self._queue_lock:
            if any(it["url"] == url for it in self._queue_items):
                dup = True
            else:
                dup = False
                scope = self._resolve_scope(url, payload.get("scope"))
                fmt_kind = "audio" if payload.get("fmtKind") == "audio" else "video"
                fmt = self._picked_format(fmt_kind, payload.get("resolution") or "")
                if fmt == core.AUDIO_FMT:
                    acodec_label = payload.get("acodec") or "MP3"
                    acodec = AUDIO_CODEC_MAP.get(acodec_label, "mp3")
                    aquality_label = payload.get("aquality") or "192 kbps (bawaan)"
                    aquality = parse_quality_value(aquality_label)
                    qtxt = "" if "lossless" in acodec_label else f" · {aquality_label}"
                    label = f"🎵 Audio ({acodec_label}{qtxt})"
                    audio_extra = self._picked_audio_extra(
                        payload.get("volume") or "", payload.get("channel") or "",
                        bool(payload.get("tags")), payload.get("alang") or "",
                    )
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
        if dup:
            self.emit(("modal_warn", "Tambah ke Queue",
                       "URL ini sudah ada di queue.\n"
                       "Hapus dulu entri lamanya bila mau mengganti format."))
            return
        self.refresh_queue_list()
        with self._queue_lock:
            n = len(self._queue_items)
        self.emit(("queue_added", url))
        self.emit(("log", f"➕ Masuk queue ({n} item): {url}"))

    def api_remove_from_queue(self, url: str) -> None:
        with self._queue_lock:
            self._queue_items = [it for it in self._queue_items if it["url"] != url]
        self.refresh_queue_list()

    def api_clear_queue(self) -> None:
        with self._queue_lock:
            count = len(self._queue_items)
        if not count:
            self.emit(("modal_info", "Kosongkan Queue", "Queue sudah kosong."))
            return
        note = (
            "\n\nCatatan: item yang sedang diproses tetap dijalankan sampai selesai."
            if self.busy else ""
        )
        answer = self._wait_modal("confirm", {
            "title": "Kosongkan Queue",
            "message": f"Hapus {count} URL dari queue?{note}",
        })
        if answer:
            with self._queue_lock:
                self._queue_items.clear()
            self.refresh_queue_list()
            self.emit(("log", "🗑 Queue dikosongkan."))

    def api_run_queue(self, delay_label: str) -> None:
        with self._queue_lock:
            has = bool(self._queue_items)
        if not has:
            self.emit(("modal_info", "Jalankan Queue",
                       "Queue masih kosong.\n"
                       "Tambahkan URL dulu lewat tombol 'Tambah ke Queue'."))
            return
        if not core.ytdlp_installed():
            answer = self._wait_modal("confirm", {
                "title": "Prasyarat belum ada",
                "message": "yt-dlp belum terinstall di komputer ini.\nInstall sekarang?",
            })
            if answer:
                self._start_worker("Menginstall prasyarat...", self._worker_setup)
            return
        # Jeda anti-bot: minimal 5 dtk dijaga di backend (tidak bisa diubah UI).
        try:
            base_delay = float(str(delay_label))
        except (TypeError, ValueError):
            base_delay = 5.0
        base_delay = max(base_delay, QUEUE_DELAY_MIN_S)
        cookie_args = self._current_cookie_args()
        self._start_worker(
            "Menjalankan queue...", lambda: self._worker_queue(base_delay, cookie_args))

    # ----- Keluar aplikasi -----

    def api_confirm_exit(self, yes: bool) -> None:
        """Jawaban modal 'keluar saat busy' dari JS."""
        if not yes:
            return
        self._closing_confirmed = True
        if self.busy:
            # Worker daemon tetap berjalan sampai proses mati — beri sinyal
            # cancel supaya worker berhenti dan menyimpan history/failed.
            self.cancel_event.set()
        if self.window is not None:
            self.window.destroy()

    def on_window_closing(self, *args) -> bool:
        """Handler event closing pywebview — return False membatalkan close.

        Busy -> tampilkan modal konfirmasi di JS (bukan dialog native), lalu
        jalur lanjut lewat api_confirm_exit. Settings disave JS per perubahan.
        Signature fleksibel: pywebview bisa memanggil handler dgn argumen
        window tergantung versi.
        """
        if self.busy and not self._closing_confirmed:
            self.emit(("exit_confirm",))
            return False  # batalkan close — tunggu jawaban user
        return True  # boleh tutup

    def on_window_focused(self, *args) -> None:
        """Window mendapat fokus (event native pywebview 5.4+, bila tersedia).

        Pemicu auto-paste URL clipboard di JS — pengganti <FocusIn> Tkinter
        yang di GUI legacy selalu fire. Event `focus` di WebView2 TIDAK
        konsisten untuk perpindahan fokus OS, jadi fokus native dari Python
        yang diteruskan ke JS; polling document.hasFocus() di JS jadi
        fallback bila versi pywebview tak punya event ini.
        """
        focused = bool(args[0]) if args else True
        if focused:
            self.emit(("window_focus", True))

    # ------------------------------------------------------------------
    # Worker implementations (thread) — port 1:1 dari GUI legacy
    # ------------------------------------------------------------------

    def _worker_info(self, url: str) -> None:
        try:
            if core.detect_url_kind(url) == "playlist" and not core.is_watch_with_playlist(url):
                title, entries = core.fetch_playlist_info(url)
                self._info_cache = {"url": url, "kind": "playlist"}
                self.emit(("info_playlist", title, len(entries)))
            else:
                info = core.fetch_video_info(url)
                self._info_cache = {"url": url, "kind": "video", "info": info}
                tracks = core.audio_track_list(info)
                self._audio_tracks = {t["label"]: t["format_ids"] for t in (tracks or [])}
                self.emit(("info_video", info.get("uploader", ""),
                           info.get("duration") or 0, info["title"], tracks))
        except Exception as exc:  # noqa: BLE001
            self.emit(("log", f"✖ Gagal membaca info: {exc}"))
            self.emit(("summary",
                       "Gagal membaca info dari URL tersebut.\n"
                       "Periksa URL / koneksi internet, lalu coba lagi.", True))

    def _worker_single(self, url: str, fmt: str, acodec: str | None = None,
                       aquality: str | None = None,
                       cookie_args: dict | None = None,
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
                self.emit(("log", f"✖ Gagal membaca info video: {exc}"))
                self.emit(("summary",
                           "Gagal membaca info video.\n"
                           "Periksa URL / koneksi internet, lalu coba lagi.", True))
                return
        title = info["title"]
        tracks = core.audio_track_list(info)
        self._audio_tracks = {t["label"]: t["format_ids"] for t in (tracks or [])}
        self.emit(("info_video", info.get("uploader", ""),
                   info.get("duration") or 0, title, tracks))

        video_url = (
            f"https://www.youtube.com/watch?v={info['id']}" if info.get("id") else url
        )
        label = f"audio {acodec}" if fmt == core.AUDIO_FMT else "video"
        self.emit(("status", f"⏳ Mengunduh {label}: {title}"))
        core.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

        start = time.time()
        result: dict = {}
        ok = core.download_video(
            video_url, core.DOWNLOADS_DIR, None, fmt,
            self._progress_cb(fmt, batch_fn=lambda p: p),
            audio_codec=acodec, audio_quality=aquality,
            cookiefile=(cookie_args or {}).get("cookiefile"), result=result,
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
            history = core.load_history()
            core.add_history_entry(
                history, title, url, result.get("path") or str(core.DOWNLOADS_DIR),
                kind="single", fmt=fmt,
                **({"acodec": acodec, "aquality": aquality}
                   if fmt == core.AUDIO_FMT else {}))
            core.save_history(history)
            self.emit(("history_refresh",))
            self.emit(("summary",
                       f"✅ Selesai dalam {core.format_duration(elapsed)}\n"
                       f"📁 Hasil tersimpan di: {core.DOWNLOADS_DIR}", False))
        elif self.cancel_event.is_set():
            self.emit(("log", "🚫 Unduhan dibatalkan user."))
            self.emit(("summary", "Unduhan dibatalkan.", False))
        else:
            core.add_failed_entry(
                failed_store, "", 0, title, url, fmt, kind="single",
                **({"acodec": acodec, "aquality": aquality}
                   if fmt == core.AUDIO_FMT else {}))
            core.save_failed(failed_store)
            self.emit(("log", "❌ Video gagal diunduh — dicatat ke Riwayat Gagal."))
            self.emit(("summary",
                       "❌ Video gagal diunduh.\n"
                       "Coba lagi lewat halaman 'Riwayat Gagal' → Unduh ulang.", True))
        self.emit(("failed_refresh",))

    def _worker_playlist(self, url: str, fmt: str, acodec: str | None = None,
                         aquality: str | None = None,
                         cookie_args: dict | None = None,
                         audio_extra: dict | None = None) -> None:
        acodec = acodec or "mp3"
        aquality = aquality or "192"
        try:
            playlist_title, entries = core.fetch_playlist_info(url)
        except Exception as exc:  # noqa: BLE001
            self.emit(("log", f"✖ Gagal mengambil daftar playlist: {exc}"))
            self.emit(("summary",
                       "Gagal mengambil daftar playlist.\n"
                       "Periksa URL / koneksi internet, lalu coba lagi.", True))
            return
        if not entries:
            self.emit(("summary", "Playlist kosong atau tidak bisa dibaca.", True))
            return
        self.emit(("info_playlist", playlist_title, len(entries)))

        # Tanya rentang item yang mau diunduh (modal JS — jawab via bridge).
        spec = self._wait_modal("playlist_range", {
            "total": len(entries),
            "message": (f"Playlist berisi {len(entries)} video.\n\n"
                        "Masukkan nomor yang mau diunduh:\n"
                        "  • kosongkan = SEMUA video\n"
                        "  • rentang   = 5-10\n"
                        "  • beberapa  = 1,3,7\n"
                        "  • campuran  = 2-4,9,11-12"),
        })
        picked = core.parse_playlist_range(spec, len(entries)) if spec is not None else None
        while picked is None:
            # Spec invalid atau dialog ditutup — dialog ditutup = cancel.
            if spec is None:
                self.emit(("summary", "Unduhan playlist dibatalkan.", False))
                return
            spec = self._wait_modal("playlist_range", {
                "total": len(entries),
                "message": (f"Nomor harus 1-{len(entries)}.\nContoh: 5-10 atau 1,3,7 "
                            "(kosongkan untuk semua):"),
            })
            picked = core.parse_playlist_range(spec, len(entries)) if spec is not None else None
        entries = [(i, entries[i - 1]) for i in picked]

        out_dir = core.DOWNLOADS_DIR / core.safe_name(playlist_title)
        out_dir.mkdir(parents=True, exist_ok=True)
        total = len(entries)
        self.emit(("status", f"⏳ Mengunduh {total} video secara serial..."))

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
                    self.emit(("overall", seq / total))
                    continue
                title = entry.get("title") or f"video-{video_id}"
                self.emit(("video_start", seq, total, title))
                self.emit(("file_reset",))
                video_url = f"https://www.youtube.com/watch?v={video_id}"
                result: dict = {}
                ok = core.download_video(
                    video_url, out_dir, i, fmt,
                    self._progress_cb(
                        fmt, batch_fn=lambda p, seq=seq: (seq - 1 + p) / total),
                    audio_codec=acodec, audio_quality=aquality,
                    cookiefile=(cookie_args or {}).get("cookiefile"), result=result,
                    **(audio_extra or {}))
                self.emit(("video_done", seq, total, title, ok))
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
                self.emit(("overall", seq / total))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            core.save_failed(failed_store)
            core.save_history(history)
        self.emit(("history_refresh",))

        if self.cancel_event.is_set():
            self.emit((
                "summary",
                f"🚫 Dibatalkan. Sementara itu {ok_count} video sudah terunduh.",
                False,
            ))
        else:
            self.emit((
                "summary",
                f"✅ Selesai: {ok_count} berhasil · {fail_count} gagal · "
                f"total {core.format_duration(time.time() - start)}\n"
                f"📁 Hasil tersimpan di: {out_dir}",
                fail_count > 0,
            ))
        self.emit(("failed_refresh",))

    def _worker_retry(self, entries: list[dict],
                      cookie_args: dict | None = None) -> None:
        self.emit((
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
                self.emit(("video_start", n, len(entries), title))
                self.emit(("file_reset",))

                ok = False
                result: dict = {}
                for attempt in range(1, core.MAX_RETRIES + 1):
                    self._wait_if_paused()
                    if self.cancel_event.is_set():
                        break
                    self.emit(("status",
                               f"⏳ [{n}/{len(entries)}] {title} — percobaan {attempt}/{core.MAX_RETRIES}"))
                    if core.download_video(
                        url, out_dir, dl_index, fmt,
                        self._progress_cb(
                            fmt, batch_fn=lambda p, n=n: (n - 1 + p) / len(entries)),
                        audio_codec=acodec or "mp3", audio_quality=aquality or "192",
                        cookiefile=(cookie_args or {}).get("cookiefile"), result=result):
                        ok = True
                        break
                self.emit(("video_done", n, len(entries), title, ok))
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
                self.emit(("overall", n / len(entries)))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            failed_list[:] = [e for e in failed_list if e.get("url") not in success_urls]
            core.save_failed(failed_list)
            core.save_history(history)
        self.emit(("history_refresh",))

        if self.cancel_event.is_set():
            self.emit(("summary", f"🚫 Dibatalkan. {ok_count} video sudah terunduh ulang.", False))
        else:
            self.emit((
                "summary",
                f"✅ Selesai: {ok_count} berhasil diunduh ulang · {fail_count} tetap gagal · "
                f"{core.format_duration(time.time() - start)}",
                fail_count > 0,
            ))
        self.emit(("failed_refresh",))

    def _worker_clear_history(self) -> None:
        count = len(core.load_failed())
        try:
            core.FAILED_FILE.unlink(missing_ok=True)
        except OSError as exc:
            self.emit(("summary", f"Gagal menghapus riwayat: {exc}", True))
            return
        core.log_line(f"BERSIH-RIWAYAT | {count} entri riwayat gagal dihapus")
        self.emit(("log", f"🗑 {count} riwayat gagal dihapus (downloads/ aman)."))
        self.emit(("summary", f"✅ {count} riwayat gagal sudah dihapus.", False))

    def _worker_clear_history_success(self) -> None:
        """Hapus riwayat unduhan SUKSES (history.json) — file di disk tidak disentuh."""
        count = len(core.load_history())
        core.clear_history()
        core.log_line(f"BERSIH-RIWAYAT-SUKSES | {count} entri riwayat unduhan dihapus")
        self.emit(("log", f"🗑 {count} riwayat unduhan dihapus (file di downloads/ aman)."))
        self.emit(("history_refresh",))
        self.emit(("summary", f"✅ {count} riwayat unduhan sudah dihapus.", False))

    def _worker_redownload(self, entries: list[dict], choice: dict,
                           cookie_args: dict | None = None) -> None:
        """Unduh ulang entri riwayat dengan format pilihan (boleh beda).

        choice: {"fmt", "codec", "quality", "label"} dari modal pilih format.
        Entri dicatat ULANG ke riwayat (entri baru di depan) setelah sukses.
        """
        fmt = choice["fmt"]
        acodec = choice.get("codec") or "mp3"
        aquality = choice.get("quality") or "192"
        total = len(entries)
        self.emit(("status",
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

            self.emit(("video_start", n, total, title))
            self.emit(("file_reset",))
            self.emit(("status",
                       f"⏳ [{n}/{total}] {title} — {choice['label']}"))
            result: dict = {}
            ok = core.download_video(
                url, out_dir, dl_index, fmt,
                self._progress_cb(
                    fmt, batch_fn=lambda p, n=n: (n - 1 + p) / total),
                audio_codec=acodec, audio_quality=aquality,
                cookiefile=(cookie_args or {}).get("cookiefile"), result=result)
            self.emit(("video_done", n, total, title, ok))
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
            self.emit(("overall", n / total))

        core.save_history(history)
        core.save_failed(failed_store)
        self.emit(("history_refresh",))
        self.emit(("failed_refresh",))
        elapsed = core.format_duration(time.time() - start)
        if self.cancel_event.is_set():
            self.emit(("summary",
                       f"🚫 Dibatalkan. {ok_count} entri sudah terunduh ulang.", False))
        else:
            self.emit((
                "summary",
                f"✅ Unduh ulang selesai: {ok_count} berhasil · {fail_count} gagal · "
                f"{elapsed}\n{choice['label']}",
                fail_count > 0,
            ))

    def _worker_setup(self) -> None:
        with contextlib.redirect_stdout(QueueWriter(self)):
            core.setup_prereqs()
        self.refresh_status()

    def _worker_update(self) -> None:
        if core.ytdlp_version() is None:
            self.emit(("summary",
                       "yt-dlp belum terinstall.\nGunakan tombol 'Install Prasyarat' dulu.", True))
            return
        with contextlib.redirect_stdout(QueueWriter(self)):
            core.update_ytdlp()
        self.refresh_status()

    def _worker_uninstall(self) -> None:
        manifest = core.load_manifest()
        installed = manifest.get("installed", {})
        if "yt-dlp" in installed:
            self.emit(("log", "⏳ Menghapus yt-dlp (pip uninstall)..."))
            try:
                core.run_pip(["uninstall", "-y", "yt-dlp"])
            except OSError as exc:
                self.emit(("log", f"✖ Gagal uninstall yt-dlp: {exc}"))
        if "ffmpeg" in installed:
            self.emit(("log", "⏳ Menghapus ffmpeg portable (tools/ffmpeg/)..."))
            shutil.rmtree(core.FFMPEG_DIR, ignore_errors=True)
            if core.TOOLS_DIR.exists() and not any(core.TOOLS_DIR.iterdir()):
                core.TOOLS_DIR.rmdir()
        core.MANIFEST_FILE.unlink(missing_ok=True)
        core.log_line("UNINSTALL | prasyarat diinstall script sudah dihapus")
        self.emit(("summary",
                   "✅ Prasyarat yang diinstall aplikasi sudah dihapus.\n"
                   "Folder downloads/ & log/ TETAP ADA.", False))
        self.refresh_status()

    def _worker_queue(self, base_delay: float,
                      cookie_args: dict | None = None) -> None:
        # Snapshot; URL yang ditambahkan saat queue berjalan masuk run berikutnya.
        with self._queue_lock:
            items = list(self._queue_items)
        total = len(items)
        self.emit(("status", f"⏳ Menjalankan queue ({total} item)..."))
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
                self.emit(("item_start", n, total, url))
                self.emit(("file_reset",))

                if scope == "playlist":
                    try:
                        playlist_title, entries = core.fetch_playlist_info(url)
                    except Exception as exc:  # noqa: BLE001
                        self.emit(("log", f"✖ [Queue {n}/{total}] Gagal mengambil playlist: {exc}"))
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | GAGAL | (playlist) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.emit(("queue_advance", url))
                        continue
                    if not entries:
                        # Playlist kosong/tak terbaca = kegagalan item, bukan sukses.
                        self.emit(("log",
                                   f"✖ [Queue {n}/{total}] Playlist kosong/tidak bisa dibaca: {url}"))
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | GAGAL | (playlist kosong) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.emit(("queue_advance", url))
                        continue
                    out_dir = core.DOWNLOADS_DIR / core.safe_name(playlist_title)
                    out_dir.mkdir(parents=True, exist_ok=True)
                    self.emit(("info_playlist", playlist_title, len(entries)))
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
                        self.emit(("status",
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
                            cookiefile=(cookie_args or {}).get("cookiefile"),
                            result=result,
                            **(audio_extra or {}))
                        self.emit((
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
                        self.emit(("overall", (n - 1 + i / max(len(entries), 1)) / total))
                else:
                    info = None
                    if (self._info_cache and self._info_cache.get("url") == url
                            and self._info_cache.get("kind") == "video"):
                        info = self._info_cache.get("info")
                    if info is None:
                        try:
                            info = core.fetch_video_info(url)
                        except Exception as exc:  # noqa: BLE001
                            self.emit(("log", f"✖ [Queue {n}/{total}] Gagal membaca info video: {exc}"))
                    if info is None:
                        core.add_failed_entry(
                            failed_store, "", 0, url, url, fmt, kind="single",
                            acodec=acodec, aquality=aquality)
                        core.log_line(f"QUEUE | SINGLE | GAGAL | (info gagal) | {url}")
                        vid_fail += 1
                        fail_items += 1
                        self.emit(("queue_advance", url))
                        continue
                    title = info.get("title") or url
                    video_url = (
                        f"https://www.youtube.com/watch?v={info['id']}" if info.get("id") else url
                    )
                    label = f"audio {acodec}" if fmt == core.AUDIO_FMT else "video"
                    self.emit(("status", f"⏳ [Queue {n}/{total}] Mengunduh {label}: {title}"))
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
                            cookiefile=(cookie_args or {}).get("cookiefile"), result=result2,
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
                    self.emit(("queue_advance", url))
                    break
                else:
                    fail_items += 1
                self.emit(("overall", n / total))
                self.emit(("queue_advance", url))
        finally:
            # Flush walau worker crash — riwayat sesi tidak boleh hilang.
            core.save_failed(failed_store)
            core.save_history(history)
        self.emit(("history_refresh",))
        skipped = total - (ok_items + fail_items)
        if self.cancel_event.is_set():
            text = (f"🚫 Queue dibatalkan. {ok_items} item selesai "
                    f"({vid_ok} video berhasil).")
            if skipped:
                text += f" {skipped} item belum diproses."
        else:
            text = (f"✅ Queue selesai: {ok_items} item berhasil · {fail_items} gagal · "
                    f"{vid_ok} video terunduh · {core.format_duration(time.time() - start)}")
        self.emit(("summary", text, fail_items > 0))
        self.emit(("failed_refresh",))


# ----------------------------------------------------------------------
# Clipboard win32 (ctypes — cepat, tanpa dialog permission browser)
# ----------------------------------------------------------------------

def _open_clipboard_retry(attempts: int = 6, delay: float = 0.05) -> bool:
    """OpenClipboard dengan retry — WAJIB: Windows menggagalkan
    OpenClipboard bila aplikasi lain (mis. WebView2/Excel/clipboard manager)
    sedang memegang clipboard; biasanya lepas dalam hitungan milidetik."""
    user32 = ctypes.windll.user32
    _declare_clipboard_signatures()
    for _ in range(attempts):
        if user32.OpenClipboard(0):
            return True
        time.sleep(delay)
    return False


def _declare_clipboard_signatures() -> None:
    """Deklarasi argtypes/restype eksplisit utk fungsi clipboard — WAJIB.

    Tanpa ini ctypes menganggap return sebagai c_int 32-bit: handle
    HGLOBAL/HANDLE 64-bit TERPOTONG di Windows x64 -> GlobalLock gagal ->
    clipboard selalu terbaca None (bug v3.0: Paste & auto-paste mati).
    Idempoten — aman dipanggil berulang.
    """
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]          # HWND
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.CloseClipboard.restype = ctypes.c_bool
    user32.IsClipboardFormatAvailable.argtypes = [ctypes.c_uint]
    user32.IsClipboardFormatAvailable.restype = ctypes.c_bool
    user32.GetClipboardData.argtypes = [ctypes.c_uint]         # HANDLE 64-bit!
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.EmptyClipboard.restype = ctypes.c_bool
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p             # HGLOBAL 64-bit!
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p              # LPVOID 64-bit!
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p


def _clipboard_set(text: str) -> bool:
    """Tulis teks ke clipboard Windows. False bila gagal/non-Windows."""
    try:
        _declare_clipboard_signatures()
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002
        if not _open_clipboard_retry():
            return False
        try:
            user32.EmptyClipboard()
            data = text.encode("utf-16-le") + b"\x00\x00"
            h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return False
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                kernel32.GlobalFree(h)
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(CF_UNICODETEXT, h):
                kernel32.GlobalFree(h)
                return False
            return True
        finally:
            user32.CloseClipboard()
    except Exception:  # noqa: BLE001
        return False


def _clipboard_get() -> str | None:
    """Baca teks dari clipboard Windows; None bila kosong/gagal/non-Windows."""
    try:
        _declare_clipboard_signatures()
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_UNICODETEXT = 13
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        if not _open_clipboard_retry():
            return None
        try:
            h = user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return None
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    except Exception:  # noqa: BLE001
        return None


# ----------------------------------------------------------------------
# JS API wrapper — pywebview memanggil method public tanpa underscore
# ----------------------------------------------------------------------

class Api:
    """Wrapper tipis: expose App ke JS sebagai pywebview.api.<method>.

    Nama di JS: onReady, checkInfo (camelCase dihasilkan pywebview dari
    snake_case? — TIDAK; pywebview mempertahankan nama method apa adanya,
    jadi di JS dipanggil pywebview.api.api_check_info). Supaya rapi, method
    dipetakan eksplisit dgn nama pendek.
    """

    def __init__(self, app: App):
        self._app = app

    # lifecycle & data
    def on_ready(self) -> None:
        self._app.api_on_ready()

    def get_bootstrap(self) -> dict:
        return self._app.get_bootstrap()

    def save_settings(self, data: dict) -> None:
        self._app.api_save_settings(data)

    def apply_ipv4_mode(self, force_ipv4: bool) -> None:
        self._app.api_apply_ipv4_mode(force_ipv4)

    # unduhan
    def check_info(self, url: str) -> None:
        self._app.api_check_info(url)

    def start_download(self, payload: dict) -> None:
        self._app.api_start_download(payload)

    def cancel(self) -> None:
        self._app.api_cancel()

    def pause_toggle(self) -> bool:
        return self._app.api_pause_toggle()

    # queue
    def add_to_queue(self, payload: dict) -> None:
        self._app.api_add_to_queue(payload)

    def remove_from_queue(self, url: str) -> None:
        self._app.api_remove_from_queue(url)

    def clear_queue(self) -> None:
        self._app.api_clear_queue()

    def run_queue(self, delay_label: str) -> None:
        self._app.api_run_queue(delay_label)

    # alat & prasyarat
    def setup(self) -> None:
        self._app.api_setup()

    # cookies manual (Pengaturan)
    def check_cookies(self, text: str) -> dict:
        return self._app.api_check_cookies(text)

    def clear_cookies(self) -> None:
        self._app.api_clear_cookies()

    def update_ytdlp(self) -> None:
        self._app.api_update_ytdlp()

    def open_downloads(self) -> None:
        self._app.api_open_downloads()

    def uninstall(self) -> None:
        self._app.api_uninstall()

    # riwayat gagal
    def retry_failed(self, urls: list) -> None:
        self._app.api_retry_failed(urls)

    def clear_failed_history(self) -> None:
        self._app.api_clear_failed_history()

    # riwayat sukses
    def redownload(self, urls: list, choice: dict | None) -> None:
        self._app.api_redownload(urls, choice)

    def history_to_queue(self, urls: list) -> None:
        self._app.api_history_to_queue(urls)

    def copy_to_clipboard(self, urls: list) -> None:
        self._app.api_copy_to_clipboard(urls)

    def get_clipboard(self) -> str | None:
        return self._app.api_get_clipboard()

    def clear_history_success(self) -> None:
        self._app.api_clear_history_success()

    def open_history_file(self, url: str) -> None:
        self._app.api_open_history_file(url)

    def open_history_folder(self, url: str) -> None:
        self._app.api_open_history_folder(url)

    # modal & keluar
    def answer_modal(self, ask_id: int, value) -> None:
        self._app.api_answer_modal(ask_id, value)

    def confirm_exit(self, yes: bool) -> None:
        self._app.api_confirm_exit(yes)


    # riwayat gagal / sukses — tombol "Muat ulang"
    def refresh_failed(self) -> None:
        self._app.refresh_failed_list()

    def refresh_history(self) -> None:
        self._app.refresh_history_list()


def main() -> None:
    # WAJIB sebelum window dibuat: lepas dari grup taskbar pythonw.exe
    # (icon taskbar salah grup = tampil icon Python).
    set_app_user_model_id()
    # Default aman sebelum settings dibaca: paksa IPv4 agar request jaringan
    # pertama (mis. WARP Traffic & DNS/HTTPS) tidak kena bot-check YouTube.
    # settings tersimpan akan diterapkan JS saat bootstrap (apply_ipv4_mode).
    core.enable_force_ipv4()

    app = App()
    api = Api(app)

    app.window = webview.create_window(
        WINDOW_TITLE, str(UI_DIR / "index.html"),
        js_api=api,
        width=1080, height=720,
        min_size=(900, 620),
        background_color="#0b0f1a",
    )
    app.window.events.closing += app.on_window_closing
    try:
        app.window.events.focused += app.on_window_focused  # pywebview 5.4+
    except AttributeError:
        pass  # versi tanpa event focused — fallback polling di JS

    # Poller event -> JS (thread daemon; mati saat proses mati)
    threading.Thread(target=app.poller, daemon=True).start()

    # Icon taskbar: parameter webview.start (Windows .ico, pywebview 5+)
    ico = str(ASSETS_DIR / "yt-download.ico")
    start_kwargs = {"http_server": True}  # serve folder ui/ via HTTP internal
    if Path(ico).exists():
        start_kwargs["icon"] = ico
    try:
        webview.start(**start_kwargs)
    except TypeError:
        # pywebview lama tanpa parameter icon/http_server di start()
        webview.start()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Dibatalkan user. Sampai jumpa! 👋")
