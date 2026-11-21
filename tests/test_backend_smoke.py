#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke test backend GUI HTML (yt_gui.py) — headless, tanpa window GUI.

Menjalankan dengan: python tests/test_backend_smoke.py  (dari root repo)
Membutuhkan pywebview terinstall (diinstall oleh YT-DOWNLOAD-GUI.bat).
Exit code: 0 = semua lulus, 1 = ada yang gagal.

Fokus: kontrak event bus -> JS (batch JSON), callback progres + cancel,
notifikasi native, settings, queue, modal bridge, pause kooperatif, dan
LIFE-CYCLE BUSY WORKER (bug v3.0: self.busy Python tidak pernah lepas).
"""
import json
import os
import pathlib
import queue
import sys
import threading
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import yt_gui  # noqa: E402  (import modul saja — main() tidak dijalankan)

PASS = 0
FAILS = []


def check(name, cond, extra=""):
    global PASS
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAILS.append(name)
        print(f"FAIL  {name}  | {extra}")


class MockWindow:
    """Mock pywebview window — tangkap payload evaluate_js & set_title."""

    def __init__(self):
        self.sent = []    # list batch (list of event)
        self.titles = []

    def evaluate_js(self, script):
        payload = script[len("window.__pushEvents("):-1]
        self.sent.append(json.loads(payload))
        return None

    def set_title(self, t):
        self.titles.append(t)


def drain(app):
    evs = []
    while True:
        try:
            evs.append(app.q.get_nowait())
        except queue.Empty:
            return evs


app = yt_gui.App()
win = MockWindow()
app.window = win
app._js_ready = True

# --- 1. Event flow: emit -> queue -> _flush_to_js (batch JSON) ---
app.emit(("log", "hello"))
app.emit(("status", "Siap."))
app._flush_to_js(drain(app))
check("1 evaluate_js terpanggil 1x (batch)", len(win.sent) == 1)
check("1 event log+status terkirim utuh",
      win.sent[0] == [["log", "hello"], ["status", "Siap."]], win.sent)

# --- 2. queue_advance memicu snapshot queue_refresh (batch berikutnya) ---
app._queue_items.append({"url": "u0", "fmt": "x", "scope": "video", "label": "L0"})
app.emit(("queue_advance", "u0"))
app._flush_to_js(drain(app))
app._flush_to_js(drain(app))
kinds = [e[0] for batch in win.sent for e in batch]
check("2 queue_advance -> queue_refresh snapshot", "queue_refresh" in kinds, kinds)

# --- 3. _progress_cb: postprocess / done / cancel(UserCancel) ---
cb = app._progress_cb("bestvideo+bestaudio", batch_fn=lambda p: p * 0.5)
cb({"kind": "postprocess", "status": "started", "label": "Merging"})
cb({"kind": "done"})
kinds = [e[0] for e in drain(app)]
check("3 postprocess + file_done event",
      "postprocess" in kinds and "file_done" in kinds, kinds)

app.cancel_event.set()
cancelled = False
try:
    cb({"kind": "download", "status": "downloading", "downloaded_bytes": 1,
        "total_bytes": 2, "speed": 10, "eta": 5})
except yt_gui.UserCancel:
    cancelled = True
app.cancel_event.clear()
check("3 cancel lempar UserCancel dari callback", cancelled)

# --- 4. summary -> notifikasi native (judul ✅) ---
app.emit(("summary", "selesai", False))
app._flush_to_js(drain(app))
time.sleep(0.1)
check("4 summary menandai judul ✅", any("✅" in t for t in win.titles), win.titles)

# --- 5. settings: simpan ke fixture temp & filter kunci ---
tmpdir = os.path.join(os.environ["TEMP"], "ytgui_smoke")
os.makedirs(tmpdir, exist_ok=True)
yt_gui.SETTINGS_FILE = pathlib.Path(tmpdir) / "settings.json"
app.api_save_settings({"resolution": "720p", "fmt": "audio",
                       "cookies": "Chrome", "bogus": "x"})
data = json.loads(yt_gui.SETTINGS_FILE.read_text(encoding="utf-8"))
check("5 settings tersimpan & kunci asing difilter",
      data == {"resolution": "720p", "fmt": "audio", "cookies": "Chrome"}, data)
check("5 _read_settings terbaca balik", app._read_settings().get("fmt") == "audio")

# --- 6. queue: add via API (validasi URL + mapping audio) ---
app.api_add_to_queue({
    "url": "https://youtu.be/abc", "fmtKind": "audio", "acodec": "MP3",
    "aquality": "192 kbps (bawaan)", "volume": "Normalisasi (Loudnorm)",
    "channel": "Mono", "tags": True, "alang": "", "cookies": "Chrome",
    "scope": "video"})
with app._queue_lock:
    item = app._queue_items[-1]
check("6 queue audio: fmt/codec/extra",
      item["fmt"] == yt_gui.core.AUDIO_FMT and item["acodec"] == "mp3"
      and item["aquality"] == "192"
      and item["audio_extra"]["audio_normalize"] is True
      and item["audio_extra"]["audio_channels"] == "mono", item)
drain(app)

app.api_add_to_queue({"url": "bukan-url"})
kinds = [e[0] for e in drain(app)]
check("6 URL invalid -> modal_warn", "modal_warn" in kinds, kinds)

# --- 7. Modal worker <-> JS bridge (ask/answer antar-thread) ---
answers = []


def asker():
    answers.append(app._wait_modal("confirm", {"title": "t", "message": "m"}))


t = threading.Thread(target=asker, daemon=True)
t.start()
time.sleep(0.3)
mid = next(iter(app._pending_modal), None)
check("7 tiket modal terdaftar", mid is not None)
app.api_answer_modal(mid, True)
t.join(timeout=2)
check("7 jawaban modal sampai ke worker", answers == [True], answers)

# --- 8. Bootstrap data ---
b = app.get_bootstrap()
check("8 bootstrap resolutions 5 opsi", len(b["resolutions"]) == 5)
check("8 bootstrap memuat settings & status",
      "settings" in b and "ytdlpVersion" in b["status"])

# --- 9. Pause kooperatif ---
app.busy = True
app.pause_event.set()


def pause_watcher():
    app._wait_if_paused()


tp = threading.Thread(target=pause_watcher, daemon=True)
tp.start()
time.sleep(0.5)
still_waiting = tp.is_alive()
app.pause_event.clear()
tp.join(timeout=2)
check("9 _wait_if_paused menahan & lepas saat clear",
      still_waiting and not tp.is_alive())

# --- 10. LIFE-CYCLE BUSY (bug v3.0) — worker selesai harus melepas busy ---
drain(app)
app.busy = False
started = app._start_worker("Tugas uji", lambda: time.sleep(0.2))
check("10 _start_worker mulai (busy True)", started and app.busy is True)
# Aksi kedua saat busy harus ditolak dgn modal_info (bukan worker kedua)
app._start_worker("Tugas kedua", lambda: None)
time.sleep(0.5)  # tunggu worker pertama selesai
evs = drain(app)
kinds = [e[0] for e in evs]
check("10 aksi saat busy -> modal_info, tanpa worker kedua",
      "modal_info" in kinds and kinds.count("progress_reset") == 1, kinds)
check("10 worker selesai -> busy Python KEMBALI False", app.busy is False)
check("10 event busy False terkirim ke JS",
      any(e[0] == "busy" and e[1] is False for e in evs),
      [(e[0], e[1]) for e in evs if e[0] == "busy"])

# --- 11. Worker crash tetap melepas busy & melaporkan error ---
def crash():
    raise RuntimeError("meledak uji")


app._start_worker("Tugas crash", crash)
time.sleep(0.4)
kinds = [e[0] for e in drain(app)]
check("11 crash -> summary error terkirim", "summary" in kinds, kinds)
check("11 crash -> busy Python kembali False", app.busy is False)

# --- 12. progress_reset saat busy on ---
app.emit(("progress_reset",))
reset_evs = drain(app)
check("12 progress_reset ada di event",
      reset_evs and reset_evs[0][0] == "progress_reset")

print(f"\n== {PASS} pass, {len(FAILS)} fail ==")
sys.exit(1 if FAILS else 0)
