/* ============================================================
   YT DOWNLOAD — app.js (vanilla, tanpa framework/CDN)
   Kontrak event 1:1 dengan backend yt_gui.py (pewaris GUI legacy).
   Prinsip ringan: update DOM per-elemen (textContent/width), list
   dirender ulang sekaligus per event refresh, log di-trim 500 baris.
   ============================================================ */
"use strict";

/* ---------- util ---------- */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

function fmtDuration(seconds) {
  // Sama dengan core.format_duration: m:ss / h:mm:ss
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  const two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(ss)}` : `${two(m)}:${two(ss)}`;
}

function isYoutubeUrl(text) {
  // Heuristik ringan utk auto-paste — validasi ketat tetap di backend.
  return /youtube\.com|youtu\.be/i.test(text || "");
}

/* ---------- state ---------- */
const S = {
  boot: null,
  busy: false,
  lastSummary: null,
  seq: { index: 0, total: 0, prefix: "Video" },
  totalFrac: 0.0,
  fileIndeterminate: false,
  audioTrackLabels: [],
  failedEntries: [],
  historyEntries: [],
  queueItems: [],
  selFailed: new Set(),
  selHistory: new Set(),
  lastClipboard: "",
  saveTimer: null,
  autoPaste: true,       // Pengaturan: isi URL otomatis saat fokus (default ON)
  cookiesValid: false,   // Pengaturan: cookies manual lolos validasi
  cookiesCount: 0,
};

const IPV4_FORCE = "Paksa IPv4 (untuk WARP)";
const IPV4_AUTO = "Otomatis (IPv4/IPv6)";
const AUDIO_LANG_AUTO = "Asli (auto)";
const LOSSLESS_HINT = "lossless";

/* ---------- API guard (pywebview belum siap saat onload) ---------- */
function api() {
  return (window.pywebview && window.pywebview.api) || null;
}

function callApi(method, ...args) {
  const a = api();
  if (!a) {
    console.warn("pywebview.api belum siap:", method);
    return;
  }
  Promise.resolve(a[method](...args)).catch((err) => {
    console.error("API error:", method, err);
    showToast("Error: " + (err && err.message ? err.message : err), "err");
  });
}

/* ============================================================
   Penerima event dari backend: window.__pushEvents([...])
   ============================================================ */
window.__pushEvents = function (events) {
  for (const ev of events) {
    try {
      dispatch(ev[0], ev.slice(1));
    } catch (err) {
      // Satu event gagal tak boleh mematikan UI
      console.error("Handler error:", ev[0], err);
    }
  }
};

function dispatch(kind, a) {
  switch (kind) {
    case "boot":            return onBoot(a[0]);
    case "log":             return appendLog(a[0]);
    case "status":          return setStatus(a[0]);
    case "info_video":      return onInfoVideo(a[0], a[1], a[2], a[3]);
    case "info_playlist":   return onInfoPlaylist(a[0], a[1]);
    case "show_scope":      return onShowScope(a[0]);
    case "video_start":     return onSeqStart(a[0], a[1], a[2], "Video");
    case "item_start":      return onSeqStart(a[0], a[1], a[2], "Item");
    case "video_done":      return appendLog(`${a[3] ? "✅" : "❌"} [${a[0]}/${a[1]}] ${a[2]}`);
    case "overall":         return setTotalFrac(a[0]);
    case "file_progress":   return onFileProgress(a[0], a[1], a[2], a[3], a[4], a[5]);
    case "file_done":       return onFileDone(a[0]);
    case "postprocess":     return onPostprocess(a[0], a[1]);
    case "file_reset":      return resetFileBar();
    case "progress_reset":  return resetAllProgress();
    case "summary":         return onSummary(a[0], a[1]);
    case "failed_refresh":  return renderFailed(a[0]);
    case "history_refresh": return renderHistory(a[0]);
    case "queue_refresh":   return renderQueue(a[0]);
    case "queue_advance":   return; // snapshot terbaru selalu ikut via queue_refresh
    case "queue_added":     return clearUrlInput();
    case "status_refresh":  return updateChips(a[0]);
    case "busy":            return setBusy(a[0], a[1]);
    case "pause_state":     return setPauseState(a[0]);
    case "worker_done":     return onWorkerDone();
    case "modal":           return openModal(a[0]);
    case "modal_info":      return showModalInfo(a[0], a[1], false);
    case "modal_warn":      return showModalInfo(a[0], a[1], true);
    case "window_focus":    return onWindowFocus(a[0]);
    case "exit_confirm":    return showExitConfirm();
    default:
      console.warn("Event tidak dikenal:", kind);
  }
}

/* ============================================================
   Bootstrap
   ============================================================ */
function fillSelect(sel, values, defVal) {
  sel.innerHTML = (values || [])
    .map((v) => `<option value="${esc(v)}">${esc(v)}</option>`)
    .join("");
  if (defVal && values && values.includes(defVal)) sel.value = defVal;
}

function onBoot(data) {
  S.boot = data;
  const st = data.settings || {};

  fillSelect($("resSelect"), data.resolutions.map((r) => r.label),
             st.resolution || data.defaultResolution);
  fillSelect($("codecSelect"), data.audioCodecs, st.audio_codec || "MP3");
  fillSelect($("aqualitySelect"), data.audioQualities, st.audio_quality || "192 kbps (bawaan)");
  fillSelect($("volSelect"), data.volume, st.volume || "Mati (asli)");
  fillSelect($("chanSelect"), data.channels, st.channels || "Stereo (asli)");
  fillSelect($("alangSelect"), [AUDIO_LANG_AUTO], AUDIO_LANG_AUTO);
  fillSelect($("cookiesSelect"), data.cookies,
             (st.cookies && data.cookies.includes(st.cookies)) ? st.cookies : "Tidak ada");
  fillSelect($("ipv4Select"), data.ipv4,
             (st.force_ipv4 === false) ? IPV4_AUTO : IPV4_FORCE);
  fillSelect($("delaySelect"), data.queueDelays, st.queue_delay || "5");

  // Pengaturan: auto-paste & cookies manual (v3.1)
  S.autoPaste = data.autoPaste !== false;
  $("autoPasteCheck").checked = S.autoPaste;
  updateCookiesUI(!!data.cookiesValid, data.cookiesCount || 0);

  if (st.fmt === "audio") setFormat("audio");
  syncAudioOpts();

  updateChips(data.status);

  // Terapkan mode IPv4 tersimpan ke core (backend default: paksa IPv4)
  callApi("apply_ipv4_mode", $("ipv4Select").value === IPV4_FORCE);
}

function updateChips(st) {
  if (!st) return;
  const chipY = $("chipYtdlp"), chipF = $("chipFfmpeg");
  chipY.className = "chip " + (st.ytdlpVersion ? "ok" : "bad");
  chipY.textContent = st.ytdlpVersion ? `yt-dlp ${st.ytdlpVersion} ✔` : "yt-dlp: belum ada ✖";
  chipF.className = "chip " + (st.ffmpegOk ? "ok" : "warn");
  chipF.textContent = st.ffmpegOk ? "ffmpeg ✔" : "ffmpeg ✖";
}

/* ============================================================
   Navigasi halaman
   ============================================================ */
function showPage(name) {
  for (const p of document.querySelectorAll(".page")) {
    p.hidden = (p.id !== "page-" + name);
  }
  for (const n of document.querySelectorAll(".nav-item")) {
    n.classList.toggle("active", n.dataset.page === name);
  }
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => showPage(btn.dataset.page));
});

/* Segment Format & Cakupan — klik pindah pilihan aktif
   (WAJIB: tanpa listener ini segmen tak berfungsi — bug "tab MP4
   tidak bisa diklik") */
for (const b of document.querySelectorAll("#fmtSeg .segment-btn")) {
  b.addEventListener("click", () => {
    setFormat(b.dataset.fmt);
    saveSettingsSoon();
  });
}
for (const b of document.querySelectorAll("#scopeSeg .segment-btn")) {
  b.addEventListener("click", () => setScope(b.dataset.scope));
}

/* ============================================================
   Log (trim 500 baris — hemat DOM di sesi panjang)
   ============================================================ */
const MAX_LOG_LINES = 500;

function appendLog(message) {
  const box = $("logBox");
  const line = document.createElement("p");
  line.className = "log-line";
  const t = document.createElement("span");
  t.className = "log-time";
  t.textContent = `[${new Date().toLocaleTimeString("id-ID", { hour12: false })}] `;
  line.appendChild(t);
  line.appendChild(document.createTextNode(message));
  box.appendChild(line);
  while (box.childElementCount > MAX_LOG_LINES) box.removeChild(box.firstChild);
  box.scrollTop = box.scrollHeight;
}

/* ============================================================
   Progres — semantik persis legacy
   ============================================================ */
function setTotalFrac(frac) {
  S.totalFrac = Math.min(Math.max(frac, 0), 1);
  refreshTotalBar();
}

function refreshTotalBar() {
  const frac = S.totalFrac;
  $("barTotalFill").style.width = (frac * 100).toFixed(2) + "%";
  const pct = (frac * 100).toFixed(1) + "%";
  if (S.seq.total > 0 && S.seq.index > 0) {
    $("lblTotal").textContent =
      `${S.seq.prefix} ${S.seq.index}/${S.seq.total} · ${pct}`;
  } else {
    $("lblTotal").textContent = pct;
  }
}

function ensureDeterminate() {
  // Bar indeterminate MENGABAIKAN width — hapus sebelum set persen.
  $("barTotalFill").classList.remove("indeterminate");
  $("barFileFill").classList.remove("indeterminate");
  S.fileIndeterminate = false;
}

function setFileIndeterminate(on) {
  S.fileIndeterminate = on;
  $("barFileFill").classList.toggle("indeterminate", on);
}

function onFileProgress(pct, done, total, speed, eta, batch) {
  ensureDeterminate();
  $("barFileFill").style.width = (pct * 100).toFixed(2) + "%";
  const bits = [(pct * 100).toFixed(1) + "%"];
  if (done && total) bits.push(`${done}/${total}`);
  if (speed) bits.push(speed);
  if (eta !== null && eta !== undefined) bits.push(`ETA ${fmtDuration(eta)}`);
  $("lblFile").textContent = bits.join(" · ");
  if (batch !== null && batch !== undefined) setTotalFrac(batch);
}

function onFileDone(batch) {
  ensureDeterminate();
  $("barFileFill").style.width = "100%";
  $("lblFile").textContent = "100.0% · selesai";
  if (batch !== null && batch !== undefined) setTotalFrac(batch);
}

function onPostprocess(status, label) {
  if (status === "started") {
    // ffmpeg tanpa persen: putar HANYA baris File, Total tetap deterministik
    setStatus(`⚙ ${label}...`);
    $("lblFile").textContent = `⚙ ${label}...`;
    setFileIndeterminate(true);
  } else {
    setFileIndeterminate(false);
    setStatus("⏳ Menyelesaikan...");
  }
}

function resetFileBar() {
  setFileIndeterminate(false);
  $("barFileFill").style.width = "0%";
  $("lblFile").textContent = "—";
}

function resetAllProgress() {
  // Unduhan baru dimulai — bar sebelumnya (yang mungkin mentok 100%) direset
  S.seq = { index: 0, total: 0, prefix: "Video" };
  S.totalFrac = 0.0;
  refreshTotalBar();
  resetFileBar();
  $("barTotalFill").classList.add("indeterminate");
  $("barFileFill").classList.add("indeterminate");
  S.fileIndeterminate = true;
}

function onSeqStart(i, total, title, prefix) {
  S.seq = { index: i, total, prefix };
  refreshTotalBar();
  setStatus(`⏳ [${i}/${total}] ${title}`);
}

/* ============================================================
   Status, info, notifikasi
   ============================================================ */
function setStatus(text) {
  $("statusText").textContent = text;
}

function onInfoVideo(up, dur, title, tracks) {
  const bits = [up, dur ? fmtDuration(dur) : ""].filter(Boolean);
  const meta = bits.length ? ` (${bits.join(" · ")})` : "";
  $("infoBox").textContent = `🎬 Video ditemukan: “${title}”${meta}`;
  S.audioTrackLabels = (tracks || []).map((t) => t.label);
  const sel = $("alangSelect");
  const cur = sel.value;
  fillSelect(sel, [AUDIO_LANG_AUTO, ...S.audioTrackLabels],
             S.audioTrackLabels.includes(cur) ? cur : AUDIO_LANG_AUTO);
  showToast(`🎬 ${title}`, "ok");
}

function onInfoPlaylist(title, count) {
  $("infoBox").textContent = `📂 Playlist “${title}” — berisi ${count} video.`;
  showToast(`📂 ${title} (${count} video)`, "ok");
}

function onShowScope(isWatchWithList) {
  const row = $("scopeRow");
  if (isWatchWithList) {
    row.hidden = false;
    setScope("video"); // reset — pilihan lama tidak boleh bocor ke URL berikutnya
  } else {
    row.hidden = true;
    setScope("video");
  }
}

function onSummary(text, isError) {
  S.lastSummary = text;
  setStatus(text);
  appendLog(text);
  showToast(text, isError ? "err" : "ok");
}

function onWorkerDone() {
  setBusy(false, "");
  setStatus(S.lastSummary || "Siap.");
}

/* ============================================================
   Busy state & tombol
   ============================================================ */
function setBusy(on, task) {
  S.busy = on;
  for (const b of document.querySelectorAll("[data-busy-disable]")) {
    b.disabled = on;
  }
  $("btnCancel").disabled = !on;
  const pauseBtn = $("btnPause");
  pauseBtn.disabled = !on;
  if (on) {
    setPauseState(false); // tugas baru mulai tidak dijeda
    setStatus(`⏳ ${task}`);
    resetAllProgress();
  } else {
    // Bar TIDAK direset di sini: bar yang sudah penuh tetap terlihat penuh.
    $("barTotalFill").classList.remove("indeterminate");
    $("barFileFill").classList.remove("indeterminate");
    S.fileIndeterminate = false;
    refreshTotalBar();
    updateQueueButtons();
    updateFailedButtons();
    updateHistoryButtons();
    updateCookiesUI(S.cookiesValid, S.cookiesCount); // restore cookies disabled state
  }
}

function setPauseState(paused) {
  $("btnPause").textContent = paused ? "▶ Lanjut" : "⏸ Jeda";
}

function clearUrlInput() {
  $("urlInput").value = "";
}

/* ============================================================
   Form: format, scope, opsi
   ============================================================ */
function currentFormat() {
  return document.querySelector("#fmtSeg .segment-btn.active").dataset.fmt;
}

function setFormat(fmt) {
  for (const b of document.querySelectorAll("#fmtSeg .segment-btn")) {
    b.classList.toggle("active", b.dataset.fmt === fmt);
  }
  syncAudioOpts();
}

function syncAudioOpts() {
  const isAudio = currentFormat() === "audio";
  $("audioOpts").hidden = !isAudio;
  $("resWrap").style.opacity = isAudio ? ".45" : "1";
  $("resSelect").disabled = isAudio || S.busy;
  const codec = $("codecSelect").value;
  const lossless = (codec || "").includes(LOSSLESS_HINT);
  $("aqualitySelect").disabled = lossless || S.busy;
}

function setScope(scope) {
  for (const b of document.querySelectorAll("#scopeSeg .segment-btn")) {
    b.classList.toggle("active", b.dataset.scope === scope);
  }
}

function currentScope() {
  return document.querySelector("#scopeSeg .segment-btn.active").dataset.scope;
}

/* ============================================================
   Settings — simpan tiap perubahan (debounce 300 ms, hemat I/O)
   ============================================================ */
function collectSettings() {
  return {
    resolution: $("resSelect").value,
    fmt: currentFormat(),
    audio_codec: $("codecSelect").value,
    audio_quality: $("aqualitySelect").value,
    volume: $("volSelect").value,
    channels: $("chanSelect").value,
    audio_tags: $("tagsCheck").checked,
    queue_delay: $("delaySelect").value,
    cookies: $("cookiesSelect").value,
    force_ipv4: $("ipv4Select").value === IPV4_FORCE,
    auto_paste: S.autoPaste,
  };
}

function saveSettingsSoon() {
  if (!S.boot) return;
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(() => callApi("save_settings", collectSettings()), 300);
}

for (const id of ["resSelect", "codecSelect", "aqualitySelect", "volSelect",
                  "chanSelect", "alangSelect", "cookiesSelect", "delaySelect"]) {
  $(id).addEventListener("change", saveSettingsSoon);
}
$("codecSelect").addEventListener("change", syncAudioOpts);
$("tagsCheck").addEventListener("change", saveSettingsSoon);

$("ipv4Select").addEventListener("change", () => {
  callApi("apply_ipv4_mode", $("ipv4Select").value === IPV4_FORCE);
  saveSettingsSoon();
});

/* ============================================================
   Aksi user -> backend
   ============================================================ */
$("urlInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") callApi("check_info", $("urlInput").value);
});

$("btnInfo").addEventListener("click", () => callApi("check_info", $("urlInput").value));

$("btnPaste").addEventListener("click", async () => {
  const text = await pasteFromClipboard();
  if (text) setStatus("📋 URL ditempel dari clipboard.");
  else setStatus("📋 Clipboard kosong / bukan teks.");
});

function fillUrl(text) {
  $("urlInput").value = (text || "").trim();
}

async function pasteFromClipboard() {
  try {
    const text = await Promise.resolve(api() && api().get_clipboard());
    fillUrl(text);
    return (text || "").trim();
  } catch (err) {
    console.error(err);
    return "";
  }
}

// Auto-paste: URL YouTube di clipboard saat window kembali fokus & kolom kosong
// (pengganti <FocusIn> Tkinter). Event `focus` di WebView2 TIDAK konsisten
// utk perpindahan fokus OS, jadi pemicu utamanya event native
// ("window_focus" dari backend) + polling hasFocus sebagai fallback.
// Bisa dimatikan lewat halaman Pengaturan (S.autoPaste).
async function onWindowFocus(focused) {
  if (!focused || !S.autoPaste || S.busy || $("urlInput").value.trim()) return;
  try {
    const text = await Promise.resolve(api() && api().get_clipboard());
    const t = (text || "").trim();
    if (!t || t === S.lastClipboard) return;
    if (!isYoutubeUrl(t)) {
      // Feedback diagnosa: fitur hidup, isi clipboard bukan URL YouTube
      S.lastClipboard = t;
      setStatus("📋 Clipboard berisi teks (bukan URL YouTube) — auto-paste hanya untuk URL YouTube.");
      return;
    }
    S.lastClipboard = t;
    fillUrl(t);
    setStatus("📋 URL YouTube terdeteksi di clipboard — langsung diisi.");
    appendLog("📋 URL YouTube dari clipboard diisi otomatis ke kolom URL.");
  } catch (err) { /* clipboard kosong/bukan teks */ }
}

window.addEventListener("focus", () => onWindowFocus(true));

// Fallback polling — sangat ringan (baca document.hasFocus() 1×/dtk),
// hanya bereaksi pada TRANSISI fokus masuk.
let _hadFocus = document.hasFocus();
setInterval(() => {
  const now = document.hasFocus();
  if (now && !_hadFocus) onWindowFocus(true);
  _hadFocus = now;
}, 1000);

$("btnDownload").addEventListener("click", () => {
  callApi("start_download", buildPayload());
});

function buildPayload() {
  return {
    url: $("urlInput").value,
    fmtKind: currentFormat(),
    resolution: $("resSelect").value,
    acodec: $("codecSelect").value,
    aquality: $("aqualitySelect").value,
    volume: $("volSelect").value,
    channel: $("chanSelect").value,
    tags: $("tagsCheck").checked,
    alang: $("alangSelect").value,
    cookies: $("cookiesSelect").value,
    scope: currentScope(),
  };
}

$("btnQueueAdd").addEventListener("click", () => callApi("add_to_queue", buildPayload()));
$("btnCancel").addEventListener("click", () => callApi("cancel"));
$("btnPause").addEventListener("click", () => callApi("pause_toggle"));

/* ----- tombol alat (sidebar) ----- */
$("btnSetup").addEventListener("click", () => callApi("setup"));
$("btnUpdate").addEventListener("click", () => callApi("update_ytdlp"));
$("btnOpenFolder").addEventListener("click", () => callApi("open_downloads"));
$("btnUninstall").addEventListener("click", () => callApi("uninstall"));

$("btnClearScreen").addEventListener("click", () => {
  clearUrlInput();
  $("infoBox").textContent = "📎 Info akan tampil di sini setelah URL dicek (opsional sebelum unduh).";
  onShowScope(false);
  $("logBox").innerHTML = "";
  setStatus("Siap.");
  resetAllProgress();
  appendLog("🧹 Tampilan dibersihkan — file log/riwayat/unduhan di disk tidak disentuh.");
});

/* ============================================================
   Queue
   ============================================================ */
function renderQueue(items) {
  S.queueItems = items || [];
  const list = $("queueList");
  $("badgeQueue").hidden = S.queueItems.length === 0;
  $("badgeQueue").textContent = S.queueItems.length;
  if (!S.queueItems.length) {
    list.innerHTML = `<p class="list-empty">📋 Queue kosong.\n\nTempel URL di halaman Unduh lalu klik '➕ Tambah ke Queue' — ulangi untuk URL lain (format/resolusi boleh berbeda per item).\nLalu klik '▶ Jalankan Queue' untuk mengunduh semuanya sekaligus.</p>`;
    updateQueueButtons();
    return;
  }
  list.innerHTML = S.queueItems.map((it, i) => `
    <div class="item-row">
      <span class="item-meta">${i + 1}.</span>
      <div class="item-texts">
        <span class="item-title">${esc(it.url)}</span>
        <span class="item-meta">${esc(it.label)}</span>
      </div>
      <button class="item-btn remove" data-url="${esc(it.url)}">✖</button>
    </div>`).join("");
  for (const b of list.querySelectorAll(".item-btn.remove")) {
    b.addEventListener("click", () => callApi("remove_from_queue", b.dataset.url));
  }
  updateQueueButtons();
}

function updateQueueButtons() {
  const has = S.queueItems.length > 0;
  $("btnQueueRun").disabled = S.busy || !has;
  $("btnQueueRun").textContent = `▶ Jalankan Queue (${S.queueItems.length})`;
  $("btnQueueClear").disabled = S.busy || !has;
}

$("btnQueueRun").addEventListener("click", () => callApi("run_queue", $("delaySelect").value));
$("btnQueueClear").addEventListener("click", () => callApi("clear_queue"));

/* ============================================================
   Riwayat Gagal
   ============================================================ */
function renderFailed(entries) {
  S.failedEntries = entries || [];
  S.selFailed = new Set([...S.selFailed].filter(
    (u) => S.failedEntries.some((e) => e.url === u)));
  const list = $("failedList");
  $("badgeFailed").hidden = S.failedEntries.length === 0;
  $("badgeFailed").textContent = S.failedEntries.length;
  if (!S.failedEntries.length) {
    list.innerHTML = `<p class="list-empty">✨ Tidak ada video gagal.\nVideo yang gagal diunduh akan tercatat di sini dan bisa diunduh ulang.</p>`;
    updateFailedButtons();
    return;
  }
  list.innerHTML = S.failedEntries.map((e, i) => {
    const kind = e.kind || "playlist";
    const source = (kind === "single" || !e.playlist) ? "(single)" : (e.playlist || "");
    return `
    <div class="item-row">
      <input type="checkbox" class="item-check" data-url="${esc(e.url || "")}">
      <div class="item-texts">
        <span class="item-title">${i + 1}. ${esc(e.title || "?")}</span>
        <span class="item-meta">${esc(source)} · ${esc(e.url || "?")}</span>
      </div>
    </div>`;
  }).join("");
  for (const cb of list.querySelectorAll(".item-check")) {
    cb.checked = S.selFailed.has(cb.dataset.url);
    cb.addEventListener("change", () => {
      if (cb.checked) S.selFailed.add(cb.dataset.url);
      else S.selFailed.delete(cb.dataset.url);
      updateFailedButtons();
    });
  }
  updateFailedButtons();
}

function updateFailedButtons() {
  const has = S.failedEntries.length > 0;
  const anyChecked = S.selFailed.size > 0;
  $("btnFailRetryAll").disabled = S.busy || !has;
  $("btnFailClear").disabled = S.busy || !has;
  $("btnFailRetrySel").disabled = S.busy || !anyChecked;
}

$("btnFailReload").addEventListener("click", () => callApi("refresh_failed"));
$("btnFailRetrySel").addEventListener("click", () => callApi("retry_failed", [...S.selFailed]));
$("btnFailRetryAll").addEventListener("click", () => {
  S.selFailed = new Set(S.failedEntries.map((e) => e.url));
  renderFailed(S.failedEntries);
  callApi("retry_failed", [...S.selFailed]);
});
$("btnFailClear").addEventListener("click", () => callApi("clear_failed_history"));

/* ============================================================
   Riwayat Unduhan
   ============================================================ */
function fmtToLabel(fmt) {
  const r = (S.boot && S.boot.resolutions.find((x) => x.fmt === fmt)) || null;
  return r ? `🎬 Video (${r.label})` : (fmt ? `🎬 Video (${fmt})` : "");
}

function histFmtLabel(e) {
  if (e.acodec) return `🎵 Audio (${String(e.acodec).toUpperCase()} ${e.aquality || "192"})`;
  return fmtToLabel(e.fmt || "");
}

function renderHistory(entries) {
  S.historyEntries = entries || [];
  S.selHistory = new Set([...S.selHistory].filter(
    (u) => S.historyEntries.some((e) => e.url === u)));
  const list = $("historyList");
  $("badgeHistory").hidden = S.historyEntries.length === 0;
  $("badgeHistory").textContent = S.historyEntries.length;
  if (!S.historyEntries.length) {
    list.innerHTML = `<p class="list-empty">📭 Belum ada riwayat unduhan.\nVideo/audio yang berhasil diunduh akan tercatat di sini beserta tanggal & lokasi filenya.</p>`;
    updateHistoryButtons();
    return;
  }
  list.innerHTML = S.historyEntries.map((e, i) => {
    const kind = e.kind === "single" ? "single" : "playlist";
    const fmtNote = e.acodec ? ` · audio ${e.acodec}` : "";
    const meta = `${e.time || "?"} · (${kind}${fmtNote}) · ${e.path || "?"}`;
    return `
    <div class="item-row">
      <input type="checkbox" class="item-check" data-url="${esc(e.url || "")}">
      <div class="item-texts">
        <span class="item-title">${i + 1}. ${esc(e.title || "?")}</span>
        <span class="item-meta">${esc(meta)}</span>
      </div>
    </div>`;
  }).join("");
  for (const cb of list.querySelectorAll(".item-check")) {
    cb.checked = S.selHistory.has(cb.dataset.url);
    cb.addEventListener("change", () => {
      if (cb.checked) S.selHistory.add(cb.dataset.url);
      else S.selHistory.delete(cb.dataset.url);
      updateHistoryButtons();
    });
  }
  updateHistoryButtons();
}

function updateHistoryButtons() {
  const has = S.historyEntries.length > 0;
  const n = S.selHistory.size;
  $("btnHistClear").disabled = S.busy || !has;
  $("btnHistOpenFile").disabled = S.busy || n !== 1;
  $("btnHistOpenFolder").disabled = S.busy || n !== 1;
  $("btnHistCopyLink").disabled = S.busy || n === 0;
  $("btnHistRedownload").disabled = S.busy || n === 0;
  $("btnHistToQueue").disabled = S.busy || n === 0;
}

const onePickedHistory = () => {
  if (S.selHistory.size === 1) return [...S.selHistory][0];
  showModalInfo("Riwayat Unduhan",
    S.selHistory.size > 1
      ? "Aksi ini untuk SATU entri.\nPilih tepat satu entri (hilangkan centang yang lain)."
      : "Pilih dulu satu entri riwayat.");
  return null;
};

$("btnHistReload").addEventListener("click", () => callApi("refresh_history"));
$("btnHistOpenFile").addEventListener("click", () => {
  const u = onePickedHistory();
  if (u) callApi("open_history_file", u);
});
$("btnHistOpenFolder").addEventListener("click", () => {
  const u = onePickedHistory();
  if (u) callApi("open_history_folder", u);
});
$("btnHistCopyLink").addEventListener("click", () => {
  if (!S.selHistory.size) {
    showModalInfo("Salin Link", "Centang dulu entri riwayat.");
    return;
  }
  callApi("copy_to_clipboard", [...S.selHistory]);
});
$("btnHistRedownload").addEventListener("click", () => {
  if (!S.selHistory.size) {
    showModalInfo("Unduh ulang", "Centang dulu entri riwayat yang mau diunduh ulang.");
    return;
  }
  const urls = [...S.selHistory];
  const first = S.historyEntries.find((e) => e.url === urls[0]) || {};
  const title = urls.length === 1
    ? `“${first.title || "?"}”`
    : `${urls.length} entri terpilih (berlaku untuk semua)`;
  showFormatChoiceModal(title, histFmtLabel(first), (choice) => {
    if (choice) callApi("redownload", urls, choice);
  });
});
$("btnHistToQueue").addEventListener("click", () => {
  if (!S.selHistory.size) {
    showModalInfo("Tambah ke Queue", "Centang dulu entri riwayat.");
    return;
  }
  callApi("history_to_queue", [...S.selHistory]);
  showPage("queue"); // paritas legacy: langsung buka tab Queue (yt_gui_legacy:1706)
});
$("btnHistClear").addEventListener("click", () => callApi("clear_history_success"));

/* ============================================================
   Modal
   ============================================================ */
const overlay = $("modalOverlay");
const modalBox = $("modalBox");

function showModalInner(html) {
  modalBox.innerHTML = html;
  overlay.hidden = false;
}

function closeModal() {
  overlay.hidden = true;
  modalBox.innerHTML = "";
}

function modalActionsHtml(cancelLabel, okLabel, okClass) {
  return `
    <div class="modal-actions">
      <button class="btn ghost" data-act="cancel">${esc(cancelLabel)}</button>
      <button class="btn ${okClass || "primary"}" data-act="ok">${esc(okLabel)}</button>
    </div>`;
}

function bindModalActions(onOk, onCancel) {
  for (const b of modalBox.querySelectorAll("[data-act]")) {
    b.addEventListener("click", () => {
      if (b.dataset.act === "ok") onOk && onOk();
      else onCancel && onCancel();
    });
  }
}

// Modal non-blocking info/warning (pengganti messagebox legacy)
function showModalInfo(title, message, isWarn) {
  showModalInner(`
    <h3 class="modal-title">${isWarn ? "⚠ " : ""}${esc(title)}</h3>
    <p class="modal-msg">${esc(message)}</p>
    ${modalActionsHtml("Tutup", "OK")}
  `);
  bindModalActions(closeModal, closeModal);
}

// Konfirmasi ya/tidak
function showConfirmModal(title, message, onAnswer) {
  showModalInner(`
    <h3 class="modal-title">${esc(title)}</h3>
    <p class="modal-msg">${esc(message)}</p>
    ${modalActionsHtml("Batal", "Ya")}
  `);
  bindModalActions(() => { closeModal(); onAnswer(true); },
                   () => { closeModal(); onAnswer(false); });
}

// Keluar saat busy (window close ditahan backend sampai jawaban ini)
function showExitConfirm() {
  showModalInner(`
    <h3 class="modal-title">Masih ada proses</h3>
    <p class="modal-msg">Ada unduhan/proses yang sedang berjalan.\nYakin mau keluar sekarang? Proses akan dibatalkan.</p>
    ${modalActionsHtml("Batal", "Keluar")}
  `);
  bindModalActions(() => { closeModal(); callApi("confirm_exit", true); },
                   () => { closeModal(); callApi("confirm_exit", false); });
}

// Modal pilih format utk unduh ulang riwayat (pengganti FormatChoiceDialog)
function showFormatChoiceModal(title, currentLabel, onAnswer) {
  const resOpts = (S.boot ? S.boot.resolutions : []).map(
    (r) => `<option value="${esc(r.label)}">${esc(r.label)}</option>`).join("");
  const codecOpts = ["MP3", "M4A (AAC)", "Opus", "FLAC"].map(
    (c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
  const qualOpts = (S.boot ? S.boot.audioQualities : []).map(
    (q) => `<option value="${esc(q)}">${esc(q)}</option>`).join("");
  showModalInner(`
    <h3 class="modal-title">Unduh ulang — pilih format</h3>
    ${title ? `<p class="modal-msg">${esc(title)}${currentLabel ? `\nFormat asli: ${currentLabel}` : ""}</p>` : ""}
    <div class="format-row">
      <div class="segment" id="fcSeg">
        <button class="segment-btn active" data-fmt="video">🎬 Video</button>
        <button class="segment-btn" data-fmt="audio">🎵 Audio</button>
      </div>
    </div>
    <div class="opt-grid" id="fcVideo">
      <span class="field-label">Resolusi:</span>
      <select class="select" id="fcRes">${resOpts}</select>
    </div>
    <div class="opt-grid" id="fcAudio" hidden>
      <span class="field-label">Format:</span>
      <select class="select" id="fcCodec">${codecOpts}</select>
      <span class="field-label">Kualitas:</span>
      <select class="select" id="fcQual">${qualOpts}</select>
    </div>
    ${modalActionsHtml("Batalkan", "⬇ Unduh ulang")}
  `);
  // Default sama dgn legacy: video 720p; audio MP3 192 (pilih saat audio)
  $("fcRes").value = "720p";
  $("fcCodec").value = "MP3";
  $("fcQual").value = "192 kbps (bawaan)";
  const seg = $("fcSeg");
  const sync = () => {
    const audio = seg.querySelector(".active").dataset.fmt === "audio";
    $("fcVideo").hidden = audio;
    $("fcAudio").hidden = !audio;
    $("fcQual").disabled = $("fcCodec").value === "FLAC";
  };
  for (const b of seg.querySelectorAll(".segment-btn")) {
    b.addEventListener("click", () => {
      for (const x of seg.querySelectorAll(".segment-btn")) x.classList.remove("active");
      b.classList.add("active");
      sync();
    });
  }
  $("fcCodec").addEventListener("change", sync);
  sync();
  bindModalActions(() => {
    const audio = seg.querySelector(".active").dataset.fmt === "audio";
    const choice = audio
      ? { fmtKind: "audio", codec: $("fcCodec").value, quality: $("fcQual").value }
      : { fmtKind: "video", resolution: $("fcRes").value };
    closeModal();
    onAnswer(choice);
  }, () => { closeModal(); onAnswer(null); });
}

/* Modal yang menunggu jawaban worker (konfirmasi / rentang playlist) */
function openModal(m) {
  switch (m.kind) {
    case "confirm":
      showConfirmModal(m.title, m.message, (yes) => callApi("answer_modal", m.id, yes));
      break;
    case "playlist_range":
      showModalInner(`
        <h3 class="modal-title">Pilih video playlist</h3>
        <p class="modal-msg">${esc(m.message)}</p>
        <input type="text" class="modal-input" id="rangeInput" placeholder="contoh: 5-10 atau 1,3,7 — kosongkan untuk semua" autofocus>
        ${modalActionsHtml("Batal", "OK")}
      `);
      const inp = $("rangeInput");
      inp.focus();
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          callApi("answer_modal", m.id, inp.value);
          closeModal();
        }
      });
      bindModalActions(() => {
        callApi("answer_modal", m.id, inp.value);
        closeModal();
      }, () => {
        callApi("answer_modal", m.id, null);
        closeModal();
      });
      break;
    default:
      console.warn("Modal tidak dikenal:", m.kind);
  }
}

/* ============================================================
   Pengaturan: auto-paste toggle & cookies manual (v3.1)
   ============================================================ */
$("autoPasteCheck").addEventListener("change", () => {
  S.autoPaste = $("autoPasteCheck").checked;
  saveSettingsSoon();
  appendLog(S.autoPaste ? "📋 Auto-paste clipboard diaktifkan."
                        : "📋 Auto-paste clipboard dimatikan.");
});

$("btnCookiesCheck").addEventListener("click", async () => {
  const text = $("cookiesText").value;
  if (!text.trim()) {
    renderCookiesStatus({ valid: false, count: 0,
      message: "Kolom cookies masih kosong — tempel dulu cookies dari browser." });
    return;
  }
  setStatus("⏳ Memeriksa cookies...");
  try {
    const res = await Promise.resolve(api() && api().check_cookies(text));
    if (res) {
      renderCookiesStatus(res);
      setStatus(res.valid ? `✔ Cookies valid (${res.count} cookie).`
                          : "✖ Cookies tidak valid — lihat Pengaturan.");
      appendLog(res.valid ? `🍪 Cookies tersimpan (${res.count} cookie).`
                          : `✖ Cookies ditolak: ${res.message}`);
    }
  } catch (err) {
    console.error(err);
    setStatus("✖ Gagal memeriksa cookies.");
  }
});

$("btnCookiesClear").addEventListener("click", () => {
  // Selalu tampil (v3.1): menghapus file cookies.txt + status + isi textarea.
  // Idempotent di backend — aman diklik walau belum ada cookies.
  showConfirmModal("Hapus Cookies",
    "Hapus cookies tersimpan (cookies.txt dihapus dari disk)?\n\n"
    + "Isi kolom di halaman ini juga dikosongkan. Untuk pakai lagi, ekspor "
    + "dan cek cookies ulang.",
    (yes) => {
      if (!yes) return;
      callApi("clear_cookies");
      $("cookiesText").value = "";
      updateCookiesUI(false, 0);
      setStatus("🗑 Cookies tersimpan dihapus.");
      appendLog("🗑 Cookies tersimpan dihapus (cookies.txt).");
    });
});

function renderCookiesStatus(res) {
  updateCookiesUI(res.valid, res.count || 0);
  const el = $("cookiesStatus");
  el.textContent = res.message;
  el.className = "cookies-status " + (res.valid ? "ok" : "bad");
}

function updateCookiesUI(valid, count) {
  S.cookiesValid = !!valid;
  S.cookiesCount = count || 0;
  const sel = $("cookiesSelect");
  sel.disabled = S.busy || !S.cookiesValid;
  if (!S.cookiesValid && sel.value !== "Tidak ada") sel.value = "Tidak ada";
  $("cookiesHint").textContent = S.cookiesValid
    ? "Cookies tersimpan (Pengaturan) dapat dipilih untuk video login/age-restricted"
    : "isi & cek cookies di halaman Pengaturan agar bisa dipilih";
  const statusEl = $("cookiesStatus");
  if (S.cookiesValid) {
    statusEl.textContent = `✔ Cookies valid (${S.cookiesCount} cookie) — tersimpan lokal, siap dipilih.`;
    statusEl.className = "cookies-status ok";
  } else {
    statusEl.textContent = "Belum ada cookies — fitur login YouTube nonaktif.";
    statusEl.className = "cookies-status";
  }
}

/* ============================================================
   Toast (notifikasi ringan di pojok)
   ============================================================ */
function showToast(text, kind) {
  const wrap = $("toastWrap");
  // Maksimal 4 toast — yang lama dibuang (hemat DOM)
  while (wrap.childElementCount >= 4) wrap.removeChild(wrap.firstChild);
  const el = document.createElement("div");
  el.className = "toast " + (kind || "");
  el.textContent = text.length > 220 ? text.slice(0, 217) + "…" : text;
  wrap.appendChild(el);
  setTimeout(() => {
    el.classList.add("hide");
    setTimeout(() => el.remove(), 280);
  }, 5000);
}

/* ============================================================
   Init — tunggu pywebview ready lalu sapa backend
   ============================================================ */
function initWhenReady() {
  if (window.pywebview && window.pywebview.api) {
    callApi("on_ready");
    return;
  }
  window.addEventListener("pywebviewready", () => callApi("on_ready"), { once: true });
  // Fallback kalau event terlewat (race saat script dimuat lambat)
  setTimeout(() => {
    if (window.pywebview && window.pywebview.api) callApi("on_ready");
  }, 1500);
}

initWhenReady();
