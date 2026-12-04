#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Smoke test backend GUI HTML (yt_gui.py) — headless, tanpa window GUI.

Menjalankan dengan: python tests/test_backend_smoke.py  (dari root repo)
Membutuhkan pywebview terinstall (diinstall oleh YT-DOWNLOAD-GUI.bat).
Exit code: 0 = semua lulus, 1 = ada yang gagal.

COVERAGE PENUH (tanpa terkecuali): semua method api_* / refresh_*, semua
worker (_worker_*), QueueWriter, poller buffer, window closing, clipboard,
life-cycle busy worker, anti-bot, dan helper mapping. Fungsi jaringan &
file runtime di-patch ke stub/temp — TIDAK menyentuh history/settings/
downloads asli & TIDAK ada akses network.

Perilaku asli yang tetap diuji nyata: event bus, callback progres +
UserCancel, modal bridge antar-thread, pause kooperatif, anti-bot (jeda
nyata + cabang cancel), life-cycle busy.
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

import yt_gui  # noqa: E402
import yt_download as core  # noqa: E402

PASS = 0
FAILS = []
ORIG = {}


def patch(mod, name, fn):
    if name not in ORIG:
        ORIG[name] = (mod, name, getattr(mod, name))
    setattr(mod, name, fn)


def restore():
    for mod, name, val in ORIG.values():
        setattr(mod, name, val)
    ORIG.clear()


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
        self.destroyed = False

    def evaluate_js(self, script):
        payload = script[len("window.__pushEvents("):-1]
        self.sent.append(json.loads(payload))
        return None

    def set_title(self, t):
        self.titles.append(t)

    def destroy(self):
        self.destroyed = True


def drain(app):
    evs = []
    while True:
        try:
            evs.append(app.q.get_nowait())
        except queue.Empty:
            return evs


def run_api(app, fn, timeout=8.0):
    """Jalankan fn di thread terpisah (seperti thread API pywebview).

    Menunggu worker mulai (busy True) lalu selesai (busy False) bila fn
    memicu worker; event lalu di-drain sekali.
    """
    threading.Thread(target=fn, daemon=True).start()
    t0 = time.time()
    while not app.busy and time.time() - t0 < 0.8:
        time.sleep(0.01)  # tunggu worker MULAI (kalau ada)
    while app.busy and time.time() - t0 < timeout:
        time.sleep(0.02)  # tunggu worker SELESAI
    time.sleep(0.08)      # beri waktu event terakhir masuk queue
    return drain(app)


def wait_worker(app, timeout=8.0, expect_worker=True):
    """Setelah menjawab modal: tunggu worker mulai->selesai lalu drain.

    expect_worker=False utk jawaban 'tidak/batal' (worker tidak spawn) —
    cukup jeda singkat lalu drain.
    """
    t0 = time.time()
    if expect_worker:
        while not app.busy and time.time() - t0 < timeout:
            time.sleep(0.02)
    while app.busy and time.time() - t0 < timeout:
        time.sleep(0.02)
    time.sleep(0.08)
    return drain(app)


def wait_modal_open(app, timeout=3.0):
    """Tunggu tiket modal terdaftar; return id-nya (atau None)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if app._pending_modal:
            return next(iter(app._pending_modal))
        time.sleep(0.05)
    return None


def wait_not_busy(app, timeout=8.0):
    t0 = time.time()
    while app.busy and time.time() - t0 < timeout:
        time.sleep(0.02)


# ----------------------------------------------------------------------
# Setup: app + file runtime SEMUA di temp (tidak menyentuh data asli)
# ----------------------------------------------------------------------
TMP = pathlib.Path(os.environ["TEMP"]) / "ytgui_backend_test"
TMP.mkdir(exist_ok=True)
# Bersihkan sisa run sebelumnya — file runtime fresh per run
for f in ("history.json", "failed-videos.json", "prereq-state.json",
          "download.log"):
    (TMP / f).unlink(missing_ok=True)
patch(core, "HISTORY_FILE", TMP / "history.json")
patch(core, "FAILED_FILE", TMP / "failed-videos.json")
patch(core, "MANIFEST_FILE", TMP / "prereq-state.json")
patch(core, "LOG_FILE", TMP / "download.log")
patch(core, "DOWNLOADS_DIR", TMP / "downloads")

app = yt_gui.App()
win = MockWindow()
app.window = win
app._js_ready = True

# Stub jaringan/external sekali untuk semua section
patch(core, "ytdlp_installed", lambda: True)
patch(core, "ytdlp_version", lambda: "2026.11.10")
patch(core, "ffmpeg_path", lambda: TMP / "ffmpeg.exe")
patch(core, "ffprobe_path", lambda: TMP / "ffprobe.exe")
patch(core, "fetch_video_info", lambda url: {
    "id": "vidX", "title": "Video Uji", "duration": 90, "uploader": "Ch"})
patch(core, "fetch_playlist_info", lambda url: ("Playlist Uji", [
    {"id": "v1", "title": "T1"},
    {"id": "v2", "title": "T2"},
    {"id": "v3", "title": "T3"},
]))


def dl_ok(*a, **k):
    r = k.get("result")
    if isinstance(r, dict):
        r["path"] = str(TMP / "downloads" / "x.mp4")
    return True


def dl_fail(*a, **k):
    return False


def dl_cancel(*a, **k):
    try:
        raise core.UserCancel()
    except core.UserCancel:
        return False  # download_video asli menelan UserCancel -> False


patch(core, "download_video", dl_ok)
patch(os, "startfile", lambda p: (_ for _ in ()).throw(
    OSError("startfile dinonaktifkan di test")))
patch(yt_gui, "_clipboard_set", lambda text: True)
patch(yt_gui, "_clipboard_get", lambda: "https://youtu.be/stub")

# ----------------------------------------------------------------------
# 1-12: kontrak dasar (event bus, progres, cancel, native, settings,
#       queue, modal bridge, bootstrap, pause, busy lifecycle)
# ----------------------------------------------------------------------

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
app._start_worker("Tugas kedua", lambda: None)
time.sleep(0.5)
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

# ----------------------------------------------------------------------
# 13-41: SEMUA API & worker — coverage penuh
# ----------------------------------------------------------------------

# --- 13. QueueWriter: print() worker -> event log/status ---
qw = yt_gui.QueueWriter(app)
qw.write("Baris biasa\n")
qw.write("50%\n")
qw.write("   spasi & kosong   \n\n")
evs = drain(app)
kinds = [e[0] for e in evs]
check("13 QueueWriter teks -> log, persen -> status ffmpeg",
      kinds == ["log", "status", "log"] and
      evs[1][1].startswith("⏳ Mengunduh ffmpeg portable..."), evs)

# --- 14. Poller buffer: event sebelum JS siap diflush saat on_ready ---
app._js_ready = False
app.emit(("log", " buffered"))
evs = drain(app)
app._flush_to_js(evs)  # belum ready -> masuk buffer
with app._buffer_lock:
    nbuf = len(app._buffer)
app.on_ready()  # flush buffer + emit boot
evs = drain(app)
kinds = [e[0] for e in evs]
check("14 event dibuffer saat JS belum siap", nbuf == 1, nbuf)
check("14 on_ready flush buffer + boot",
      "boot" in kinds and
      any("buffered" in str(e[1]) for e in win.sent[-1]), kinds)

# --- 15. _validate_url valid (tanpa modal) ---
url = app._validate_url("https://youtu.be/ok123")
check("15 URL valid diterima tanpa modal", url == "https://youtu.be/ok123" and
      not [e for e in drain(app) if e[0] == "modal_warn"])

# --- 16. _resolve_scope semua cabang ---
check("16 watch+list + pilih playlist",
      app._resolve_scope("https://www.youtube.com/watch?v=x&list=PL", "playlist") == "playlist")
check("16 watch+list tanpa pilih (default video)",
      app._resolve_scope("https://www.youtube.com/watch?v=x&list=PL", None) == "video")
check("16 playlist URL -> playlist",
      app._resolve_scope("https://www.youtube.com/playlist?list=PL", None) == "playlist")
check("16 video URL -> video",
      app._resolve_scope("https://youtu.be/x", None) == "video")

# --- 17. _picked_format audio/video ---
check("17 fmt audio -> AUDIO_FMT",
      app._picked_format("audio", "720p") == core.AUDIO_FMT)
fmt_v = app._picked_format("video", "720p")
check("17 fmt video 720p -> selector DASH 720",
      fmt_v == "bestvideo[height<=720]+bestaudio/best[height<=720]/best", fmt_v)

# --- 18. _picked_audio_extra: track audio presisi per format_id ---
app._audio_tracks = {"en — Original": ["fmtA", "fmtB"]}
extra = app._picked_audio_extra("Mati (asli)", "Stereo (asli)", True, "en — Original")
check("18 track dikenali -> audio_track_ids format_id persis",
      extra["audio_track_ids"] == ["fmtA", "fmtB"] and extra["audio_lang"] is None,
      extra)
extra = app._picked_audio_extra("Normalisasi (Loudnorm)", "Mono", False, "asli")
check("18 alang non-track -> audio_lang kode + loudnorm/mono",
      extra["audio_lang"] == "asli" and extra["audio_normalize"] is True and
      extra["audio_channels"] == "mono" and extra["audio_track_ids"] is None, extra)

# --- 19. Label format ---
check("19 _fmt_label audio/playlist/video",
      app._fmt_label(core.AUDIO_FMT) == "🎵 Audio (MP3)" and
      app._fmt_label(fmt_v).startswith("🎬 Video (720p"))
check("19 _hist_fmt_label audio vs video",
      app._hist_fmt_label({"acodec": "mp3", "aquality": "192"}) ==
      "🎵 Audio (MP3 192)" and
      app._hist_fmt_label({"fmt": fmt_v}).startswith("🎬 Video (720p"))

# --- 20. api_pause_toggle semua cabang ---
app.busy = False
check("20 pause saat tidak busy -> False", app.api_pause_toggle() is False)
app.busy = True
drain(app)
check("20 pause saat busy -> True (dijeda)", app.api_pause_toggle() is True)
check("20 pause_state event True", any(e[0] == "pause_state" and e[1] is True
                                        for e in drain(app)))
check("20 toggle lagi -> lanjut (False)", app.api_pause_toggle() is False)
drain(app)
app.busy = False

# --- 21. api_cancel semua cabang ---
app.cancel_event.clear()
app.busy = False
drain(app)
app.api_cancel()
check("21 cancel saat tidak busy -> diabaikan", app.cancel_event.is_set() is False)
app.busy = True
app.api_cancel()
check("21 cancel saat busy -> cancel_event set + status",
      app.cancel_event.is_set() and
      any(e[0] == "status" for e in drain(app)))
app.busy = False
app.cancel_event.clear()

# --- 22. api_check_info: video & playlist ---
evs = run_api(app, lambda: app.api_check_info("https://youtu.be/vidX"))
kinds = [e[0] for e in evs]
check("22 cek info video -> info_video + cache",
      "info_video" in kinds and
      app._info_cache and app._info_cache["kind"] == "video", kinds)
evs = run_api(app, lambda: app.api_check_info(
    "https://www.youtube.com/playlist?list=PLx"))
check("22 cek info playlist -> info_playlist",
      any(e[0] == "info_playlist" for e in evs), [e[0] for e in evs])
app.api_check_info("bukan-url")
check("22 cek info URL invalid -> modal_warn",
      any(e[0] == "modal_warn" for e in drain(app)))

# --- 23. api_start_download single: sukses / gagal / cancel ---
app._info_cache = None
evs = run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p",
    "cookies": "Chrome", "scope": "video"}))
hist = core.load_history()
check("23 unduh single sukses -> history + summary ✅",
      len(hist) == 1 and hist[0]["title"] == "Video Uji" and
      any(e[0] == "summary" and "✅" in e[1] for e in evs),
      [e[0] for e in evs])
app._info_cache = None
patch(core, "download_video", dl_fail)
evs = run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p"}))
failed = core.load_failed()
check("23 unduh gagal -> entri Riwayat Gagal + summary ❌",
      len(failed) == 1 and failed[0]["title"] == "Video Uji" and
      any(e[0] == "summary" and "❌" in e[1] for e in evs),
      [e[0] for e in evs])
app._info_cache = None
# Simulasi user klik Batalkan SAAT download berjalan: stub meng-set
# cancel_event di tengah jalan (cancel_event.clear() oleh _start_worker
# saat mulai — set sebelum start tidak berarti).
def dl_cancel_mid(*a, **k):
    app.cancel_event.set()
    return False


patch(core, "download_video", dl_cancel_mid)
evs = run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p"}))
check("23 unduh cancel -> summary dibatalkan, TIDAK masuk gagal",
      any(e[0] == "summary" and "dibatalkan" in e[1] for e in evs) and
      len(core.load_failed()) == 1,  # gagal sebelumnya, tidak bertambah
      [e[0] for e in evs])
app.cancel_event.clear()
patch(core, "download_video", dl_ok)

# --- 24. api_start_download playlist: rentang modal + sukses / kosong ---
app._info_cache = None
threading.Thread(target=lambda: app.api_start_download({
    "url": "https://www.youtube.com/playlist?list=PLx", "fmtKind": "video",
    "resolution": "720p"}), daemon=True).start()
mid = wait_modal_open(app)
check("24 playlist -> modal rentang muncul", mid is not None)
app.api_answer_modal(mid, "1-2")
evs = wait_worker(app)
summary = [e for e in evs if e[0] == "summary"]
check("24 rentang 1-2 -> 2 video sukses + summary ✅",
      summary and "✅" in summary[0][1] and "2 berhasil" in summary[0][1],
      summary and summary[0][1])
threading.Thread(target=lambda: app.api_start_download({
    "url": "https://www.youtube.com/playlist?list=PLx", "fmtKind": "video",
    "resolution": "720p"}), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, None)  # cancel rentang
evs = wait_worker(app, expect_worker=False)
check("24 rentang dibatalkan -> summary dibatalkan",
      any(e[0] == "summary" and "dibatalkan" in e[1] for e in evs),
      [e[0] for e in evs])

# --- 25. ytdlp belum terinstall -> konfirmasi install ---
patch(core, "ytdlp_installed", lambda: False)
called_setup = {"n": 0}
patch(core, "setup_prereqs", lambda: called_setup.__setitem__("n", 1))
threading.Thread(target=lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p"}),
    daemon=True).start()
mid = wait_modal_open(app)
check("25 modal konfirmasi install muncul", mid is not None)
app.api_answer_modal(mid, True)
evs = wait_worker(app)
check("25 jawab ya -> worker setup jalan (setup_prereqs dipanggil)",
      called_setup["n"] == 1 and
      any(e[0] == "status_refresh" for e in evs), called_setup["n"])
patch(core, "ytdlp_installed", lambda: True)

# --- 26. api_setup ---
evs = run_api(app, lambda: app.api_setup())
check("26 setup -> status_refresh", any(e[0] == "status_refresh" for e in evs))

# --- 27. api_update_ytdlp dua cabang ---
patch(core, "ytdlp_version", lambda: None)
evs = run_api(app, lambda: app.api_update_ytdlp())
check("27 yt-dlp belum ada -> summary peringatan",
      any(e[0] == "summary" and "belum terinstall" in e[1] for e in evs))
patch(core, "ytdlp_version", lambda: "2026.11.10")
upd = {"called": False}
patch(core, "update_ytdlp", lambda: upd.__setitem__("called", True))
evs = run_api(app, lambda: app.api_update_ytdlp())
check("27 update jalan -> status_refresh", upd["called"] and
      any(e[0] == "status_refresh" for e in evs))

# --- 28. api_uninstall tiga cabang ---
patch(core, "load_manifest", lambda: {"installed": {}})
app.api_uninstall()
check("28 manifest kosong -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
patch(core, "load_manifest",
      lambda: {"installed": {"yt-dlp": "pip", "ffmpeg": "portable"}})
patch(core, "run_pip", lambda args: None)
patch(core, "FFMPEG_DIR", TMP / "ffmpeg-dir")
patch(core, "TOOLS_DIR", TMP / "tools")
threading.Thread(target=lambda: app.api_uninstall(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, True)
evs = wait_worker(app)
check("28 uninstall ya -> worker jalan + summary ✅",
      any(e[0] == "summary" and "✅" in e[1] for e in evs), [e[0] for e in evs])
threading.Thread(target=lambda: app.api_uninstall(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, False)
evs = wait_worker(app, expect_worker=False)
check("28 uninstall tidak -> tidak ada worker (busy False)", app.busy is False)

# --- 29. api_retry_failed: kosong / sukses / gagal ---
app.api_retry_failed([])
check("29 retry tanpa pilih -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
core.save_failed([
    {"title": "G1", "url": "https://youtu.be/g1", "fmt": fmt_v, "kind": "single"},
    {"title": "G2", "url": "https://youtu.be/g2", "fmt": fmt_v, "kind": "single"},
])
evs = run_api(app, lambda: app.api_retry_failed(
    ["https://youtu.be/g1", "https://youtu.be/g2"]))
hist = core.load_history()
check("29 retry sukses -> 2 history, daftar gagal bersih",
      len([h for h in hist if h["title"].startswith("G")]) == 2 and
      len(core.load_failed()) == 0, [e[0] for e in evs])
patch(core, "download_video", dl_fail)
core.save_failed([  # isi ulang — retry sukses pertama mengosongkan daftar
    {"title": "G1", "url": "https://youtu.be/g1", "fmt": fmt_v, "kind": "single"},
    {"title": "G2", "url": "https://youtu.be/g2", "fmt": fmt_v, "kind": "single"},
])
evs = run_api(app, lambda: app.api_retry_failed(
    ["https://youtu.be/g1", "https://youtu.be/g2"]))
check("29 retry gagal semua -> summary '2 tetap gagal' (paritas legacy: "
      "retry gagal tidak menambah entri duplikat)",
      any(e[0] == "summary" and "2 tetap gagal" in e[1] for e in evs) and
      len(core.load_failed()) == 2,
      [e[0] for e in evs])
patch(core, "download_video", dl_ok)

# --- 30. api_clear_failed_history tiga cabang ---
core.save_failed([{"title": "G1", "url": "https://youtu.be/g1",
                   "fmt": fmt_v, "kind": "single"}])
threading.Thread(target=lambda: app.api_clear_failed_history(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, False)
time.sleep(0.4)
drain(app)
check("30 jawab tidak -> file gagal TETAP", len(core.load_failed()) >= 1)
threading.Thread(target=lambda: app.api_clear_failed_history(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, True)
evs = wait_worker(app)
check("30 jawab ya -> file gagal dihapus + summary ✅",
      core.FAILED_FILE.exists() is False and
      any(e[0] == "summary" and "✅" in e[1] for e in evs), [e[0] for e in evs])

# --- 31. api_clear_history_success tiga cabang ---
core.clear_history()
app.api_clear_history_success()
check("31 riwayat sukses kosong -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
core.save_history([{"title": "H", "url": "u", "path": "p", "kind": "single",
                    "fmt": fmt_v, "time": "t"}])
threading.Thread(target=lambda: app.api_clear_history_success(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, False)
time.sleep(0.4)
drain(app)
check("31 jawab tidak -> history tetap", len(core.load_history()) == 1)
threading.Thread(target=lambda: app.api_clear_history_success(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, True)
evs = wait_worker(app)
check("31 jawab ya -> history dihapus + summary",
      len(core.load_history()) == 0 and
      any(e[0] == "summary" for e in evs))

# --- 32. api_redownload: semua cabang + parsing path playlist ---
app.api_redownload([], {"fmtKind": "audio", "codec": "MP3"})
check("32 tanpa entri -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
core.save_history([{"title": "H1", "url": "https://youtu.be/h1",
                    "path": str(TMP / "downloads" / "PLx" / "01_T1.mp4"),
                    "kind": "playlist", "fmt": fmt_v, "time": "t"}])
with app._queue_lock:
    app._queue_items.clear()  # bersihkan sisa item test sebelumnya
drain(app)
threading.Thread(target=lambda: app.api_redownload(
    ["https://youtu.be/h1"],
    {"fmtKind": "audio", "codec": "MP3", "quality": "192 kbps (bawaan)"}),
    daemon=True).start()
evs = wait_worker(app)
check("32 redownload audio playlist -> folder asli + history baru",
      any(e[0] == "video_start" for e in evs) and
      (TMP / "downloads" / "PLx").exists(), [e[0] for e in evs])
evs = run_api(app, lambda: app.api_redownload(["https://youtu.be/h1"], None))
check("32 choice None (modal dibatalkan) -> tidak jalan", app.busy is False)

# --- 33. api_history_to_queue: duplikat dilewati ---
core.save_history([{"title": "H1", "url": "https://youtu.be/q1",
                    "path": "p", "kind": "single", "fmt": fmt_v, "time": "t"}])
with app._queue_lock:
    app._queue_items.append({"url": "https://youtu.be/q1", "fmt": "x",
                             "scope": "video", "label": "L"})
app.api_history_to_queue(["https://youtu.be/q1"])
with app._queue_lock:
    n = len(app._queue_items)
check("33 duplikat queue -> tidak ditambah lagi", n == 1, n)
with app._queue_lock:
    app._queue_items.clear()
drain(app)

# --- 34. api_copy_to_clipboard & get_clipboard semua cabang ---
app.api_copy_to_clipboard([])
check("34 salin tanpa entri -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
app.api_copy_to_clipboard(["https://youtu.be/c1", "https://youtu.be/c2"])
check("34 salin -> status event (clipboard stub True)",
      any(e[0] == "status" and "clipboard" in e[1] for e in drain(app)))
patch(yt_gui, "_clipboard_set", lambda t: False)
app.api_copy_to_clipboard(["https://youtu.be/c1"])
check("34 clipboard gagal -> modal_warn",
      any(e[0] == "modal_warn" for e in drain(app)))
patch(yt_gui, "_clipboard_set", lambda t: True)
check("34 get_clipboard stub", app.api_get_clipboard() == "https://youtu.be/stub")

# --- 35. open_downloads & open_history_file/folder semua cabang ---
starts = {"n": 0}
patch(os, "startfile", lambda p: starts.__setitem__("n", starts["n"] + 1))
app.api_open_downloads()
check("35 buka folder unduhan -> os.startfile", starts["n"] == 1, starts["n"])
hist_path = TMP / "file_uji.txt"
hist_path.write_text("x", encoding="utf-8")
core.save_history([{"title": "HF", "url": "https://youtu.be/hf",
                    "path": str(hist_path), "kind": "single",
                    "fmt": fmt_v, "time": "t"}])
app.api_open_history_file("https://youtu.be/hf")
check("35 buka file riwayat -> os.startfile", starts["n"] == 2)
app.api_open_history_folder("https://youtu.be/hf")
check("35 buka folder riwayat -> os.startfile", starts["n"] == 3)
app.api_open_history_file("https://youtu.be/hilang")
check("35 entri riwayat tidak ditemukan -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
patch(os, "startfile", lambda p: (_ for _ in ()).throw(OSError("dinonaktifkan")))
app.api_open_downloads()
check("35 startfile gagal -> modal_warn",
      any(e[0] == "modal_warn" for e in drain(app)))
patch(os, "startfile", lambda p: starts.__setitem__("n", starts["n"] + 1))

# --- 36. api_add_to_queue duplikat / remove / clear_queue tiga cabang ---
app.api_add_to_queue({"url": "https://youtu.be/dup", "fmtKind": "video",
                      "resolution": "720p"})
app.api_add_to_queue({"url": "https://youtu.be/dup", "fmtKind": "video",
                      "resolution": "720p"})
check("36 duplikat -> modal_warn, tetap 1 item",
      any(e[0] == "modal_warn" for e in drain(app)))
with app._queue_lock:
    n = len(app._queue_items)
check("36 queue tetap 1", n == 1, n)
app.api_remove_from_queue("https://youtu.be/dup")
with app._queue_lock:
    n = len(app._queue_items)
check("36 hapus item -> queue kosong", n == 0)
drain(app)
app.api_clear_queue()
check("36 kosongkan saat kosong -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
app.api_add_to_queue({"url": "https://youtu.be/dup", "fmtKind": "video",
                      "resolution": "720p"})
drain(app)
threading.Thread(target=lambda: app.api_clear_queue(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, False)
evs = wait_worker(app, expect_worker=False)
with app._queue_lock:
    n = len(app._queue_items)
check("36 kosongkan jawab tidak -> tetap ada", n == 1)
threading.Thread(target=lambda: app.api_clear_queue(), daemon=True).start()
mid = wait_modal_open(app)
app.api_answer_modal(mid, True)
evs = wait_worker(app, expect_worker=False)
with app._queue_lock:
    n = len(app._queue_items)
check("36 kosongkan jawab ya -> kosong", n == 0)
drain(app)

# --- 37. api_run_queue: kosong / worker single+playlist ---
app.api_run_queue("5")
check("37 queue kosong -> modal_info",
      any(e[0] == "modal_info" for e in drain(app)))
app._anti_bot_wait = lambda base: True  # percepat (instance stub)
app.api_add_to_queue({"url": "https://youtu.be/vidX", "fmtKind": "video",
                      "resolution": "720p", "scope": "video"})
app.api_add_to_queue({"url": "https://www.youtube.com/playlist?list=PLx",
                      "fmtKind": "video", "resolution": "720p",
                      "scope": "playlist"})
drain(app)
evs = run_api(app, lambda: app.api_run_queue("5"), timeout=10)
summary = [e for e in evs if e[0] == "summary"]
check("37 queue 1 video + 1 playlist (3 video) -> summary selesai",
      summary and "✅" in summary[0][1] and "4 video terunduh" in summary[0][1],
      summary and summary[0][1])
hist = core.load_history()
check("37 queue -> history single + playlist tercatat",
      len([h for h in hist if h["kind"] == "single"]) >= 1 and
      len([h for h in hist if h["kind"] == "playlist"]) >= 3, len(hist))

# --- 38. api_confirm_exit & on_window_closing semua cabang ---
app.busy = True
app.cancel_event.clear()
app._closing_confirmed = False
app.api_confirm_exit(True)
check("38 keluar saat busy -> cancel + destroy",
      app.cancel_event.is_set() and win.destroyed is True)
app._closing_confirmed = False  # api_confirm_exit men-set flag — reset utk cabang berikutnya
check("38 closing saat busy (belum konfirmasi) -> dibatalkan + modal",
      app.on_window_closing() is False and
      any(e[0] == "exit_confirm" for e in drain(app)))
app._closing_confirmed = True
check("38 closing setelah konfirmasi -> boleh tutup",
      app.on_window_closing() is True)
app.busy = False
app._closing_confirmed = False
check("38 closing saat tidak busy -> boleh tutup",
      app.on_window_closing() is True)

# --- 39. Anti-bot: cabang cancel & jeda nyata + bisa dijeda ---
app.__dict__.pop("_anti_bot_wait", None)  # buang stub instance dari section 37
app.busy = True
app.cancel_event.set()
check("39 anti-bot saat cancel -> False", app._anti_bot_wait(5) is False)
app.cancel_event.clear()
done = {}


def antibot():
    done["r"] = app._anti_bot_wait(5)


tt = threading.Thread(target=antibot, daemon=True)
tt.start()
app.pause_event.set()          # jeda anti-bot ikut bisa dijeda
time.sleep(0.5)
check("39 anti-bot menunggu >0.5s (min 5 dtk) & bisa dijeda",
      not done.get("r") and tt.is_alive())
app.pause_event.clear()
tt.join(timeout=12)
check("39 anti-bot selesai True setelah >=5 dtk", done.get("r") is True)
app.busy = False

# --- 40. api_on_ready: refresh semua data awal ---
app.api_on_ready()
evs = drain(app)
kinds = [e[0] for e in evs]
check("40 on_ready -> boot + refresh semua + log sapaan",
      all(k in kinds for k in ("boot", "status_refresh", "failed_refresh",
                               "history_refresh", "queue_refresh", "log")),
      kinds)

# --- 41. Event fokus window -> pemicu auto-paste JS (fix fitur paste) ---
drain(app)
app.on_window_focused(True)
check("41 window fokus -> event window_focus True",
      any(e[0] == "window_focus" and e[1] is True for e in drain(app)))
app.on_window_focused(False)
check("41 window blur -> tanpa event",
      not [e for e in drain(app)])

# --- 43. Parser cookies manual: auto-detect Netscape/header (v3.1) ---
NS_AUTH = ("# Netscape HTTP Cookie File\n"
           ".youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-1PSID\tgAb\n"
           ".youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-3PSID\tgBc\n")
n, auth, fmt = yt_gui.parse_cookies_text(NS_AUTH)
check("43 Netscape ber-auth -> valid (2 cookie)",
      n == 2 and auth and fmt == "netscape", (n, auth, fmt))
n, auth, fmt = yt_gui.parse_cookies_text(
    ".youtube.com\tTRUE\t/\tTRUE\t0\tVISITOR_INFO1_LIVE\txyz\n")
check("43 Netscape tanpa cookie login -> has_auth False",
      n == 1 and not auth)
n, auth, fmt = yt_gui.parse_cookies_text(
    "__Secure-1PSID=gAb; __Secure-3PSID=gBc; LOGIN_INFO=AFmmF2s")
check("43 header format auto-detect -> valid",
      n == 3 and auth and fmt == "header", (n, auth, fmt))
n, auth, fmt = yt_gui.parse_cookies_text("teks acak tanpa pasangan =")
check("43 sampah -> invalid", n == 0 and not auth)
n, auth, fmt = yt_gui.parse_cookies_text("   ")
check("43 kosong -> invalid", n == 0 and not auth)

# --- 44. api_check_cookies / clear_cookies ---
patch(yt_gui, "COOKIES_FILE", TMP / "cookies.txt")
res = app.api_check_cookies(NS_AUTH)
check("44 cek valid -> valid + count", res["valid"] and res["count"] == 2, res)
cf = yt_gui.COOKIES_FILE.read_text(encoding="utf-8")
check("44 cookies.txt ditulis dgn header Netscape wajib",
      cf.startswith("# Netscape HTTP Cookie File") and "__Secure-1PSID" in cf)
st = app._read_settings()
check("44 settings cookies_valid true + count",
      st.get("cookies_valid") is True and st.get("cookies_count") == 2, st)
res = app.api_check_cookies(".youtube.com\tTRUE\t/\tTRUE\t0\tOTHER\tv")
check("44 tanpa cookie login YouTube -> invalid + pesan alasan",
      not res["valid"] and "LOGIN_INFO" in res["message"], res)
check("44 state dikembalikan false",
      app._read_settings().get("cookies_valid") is False)
res = app.api_check_cookies("__Secure-1PSID=gAb; LOGIN_INFO=x")
check("44 header dinormalisasi ke Netscape youtube",
      res["valid"] and ".youtube.com" in yt_gui.COOKIES_FILE.read_text(encoding="utf-8"),
      res)
app.api_clear_cookies()
check("44 clear_cookies -> file hilang + state false",
      not yt_gui.COOKIES_FILE.exists() and
      app._read_settings().get("cookies_valid") is False)
res = app.api_check_cookies("")
check("44 kosong -> invalid dgn pesan panduan", not res["valid"] and res["count"] == 0)

# --- 45. Jalur unduh: pilihan cookies -> cookiefile diteruskan core ---
app.api_save_settings({"cookies": "Cookies tersimpan", "cookies_valid": True,
                       "cookies_count": 2})
yt_gui.COOKIES_FILE.write_text(NS_AUTH, encoding="utf-8")
captured = {}


def dl_capture(*a, **k):
    captured["cookiefile"] = k.get("cookiefile")
    r = k.get("result")
    if isinstance(r, dict):
        r["path"] = "x.mp4"
    return True


patch(core, "download_video", dl_capture)
app._info_cache = None
run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p",
    "cookies": "Cookies tersimpan"}))
check("45 'Cookies tersimpan' -> cookiefile diteruskan core",
      captured.get("cookiefile") == str(TMP / "cookies.txt"), captured)
app._info_cache = None
run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p",
    "cookies": "Tidak ada"}))
check("45 'Tidak ada' -> tanpa cookiefile (tamu)", captured.get("cookiefile") is None)
yt_gui.COOKIES_FILE.unlink()
app._info_cache = None
evs = run_api(app, lambda: app.api_start_download({
    "url": "https://youtu.be/vidX", "fmtKind": "video", "resolution": "720p",
    "cookies": "Cookies tersimpan"}))
check("45 file cookies hilang -> fallback tamu + log peringatan",
      captured.get("cookiefile") is None and
      any(e[0] == "log" and "cookies" in e[1].lower() for e in evs),
      [e[0] for e in evs])
patch(core, "download_video", dl_ok)
app.api_save_settings({"cookies": "Tidak ada", "cookies_valid": False,
                       "cookies_count": 0})
drain(app)

# --- 46. Core: param cookiefile diteruskan ke opts YoutubeDL ---
restore()  # kembalikan SEMUA stub — bagian ini menguji kode core NYATA
captured_opts = {}


class FakeYDL:
    def __init__(self, opts):
        captured_opts.update(opts)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return {"id": "vidX", "title": "Video Uji"}


patch(sys.modules.setdefault("yt_dlp", __import__("yt_dlp")),
      "YoutubeDL", FakeYDL)  # core import yt_dlp per-fungsi (lazy)
ok = core.download_video("https://youtu.be/vidX", core.DOWNLOADS_DIR, None,
                         "bestvideo+bestaudio/best", None,
                         cookiefile=str(TMP / "cookies.txt"))
check("46 core.download_video -> opts['cookiefile'] diteruskan yt-dlp",
      ok and captured_opts.get("cookiefile") == str(TMP / "cookies.txt"),
      captured_opts.get("cookiefile"))
captured_opts.clear()  # reset — dict kumulatif dari panggilan pertama
ok = core.download_video("https://youtu.be/vidX", core.DOWNLOADS_DIR, None,
                         "bestvideo+bestaudio/best", None)
check("46 tanpa cookiefile -> opts tanpa cookiefile (tamu)",
      ok and "cookiefile" not in captured_opts)

# Kembalikan SEMUA stub — sisa test memakai kode NYATA
restore()

# --- 42. Clipboard win32 NYATA: round-trip teks dummy (isi asli user
#        dibaca dulu lalu dikembalikan persis — tidak mengubah clipboard) ---
orig_clip = yt_gui._clipboard_get()
if orig_clip is not None:
    ok_set = yt_gui._clipboard_set("YTGUI-TEST-FAKE-123")
    got = yt_gui._clipboard_get()
    check("42 clipboard nyata set->get round-trip (tombol Paste akan bekerja)",
          ok_set and got == "YTGUI-TEST-FAKE-123", got)
    yt_gui._clipboard_set(orig_clip)  # kembalikan isi asli user
    check("42 isi clipboard asli dikembalikan",
          yt_gui._clipboard_get() == orig_clip)
else:
    print("SKIP  42 clipboard nyata (clipboard kosong — dilewati agar isi "
          "clipboard user tidak berubah)")

print(f"\n== {PASS} pass, {len(FAILS)} fail ==")
sys.exit(1 if FAILS else 0)
