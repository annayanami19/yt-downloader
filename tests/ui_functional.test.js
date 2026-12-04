/* ============================================================
   YT DOWNLOAD — Test fungsional UI (tanpa screenshot, murni log)

   Menjalankan ui/index.html + ui/app.js dalam DOM headless (jsdom):
   klik tombol/segmen & input diketik via event DOM asli, backend
   pywebview.api di-stub lalu assert dipanggil dengan payload benar.
   Yang diuji = PERILAKU (atribut, disabled, teks, panggilan API) —
   bukan tampilan visual.

   COVERAGE: SEMUA 25 tombol + nav (5 halaman) + 2 segmen + seluruh
   handler event JS (31 kind) + settings/clipboard/toast/modal — tanpa
   terkecuali (lihat tabel di tests/README.md).

   Menjalankan (jsdom terinstall terpisah, di luar repo):
     npm install jsdom            # di folder deps mana pun, sekali saja
     NODE_PATH="<folder-deps>/node_modules" node tests/ui_functional.test.js

   Exit code: 0 = semua lulus, 1 = ada yang gagal.
   ============================================================ */
"use strict";

const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const UI_DIR = path.join(__dirname, "..", "ui");
const html = fs.readFileSync(path.join(UI_DIR, "index.html"), "utf8");
const appJs = fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8");
const css = fs.readFileSync(path.join(UI_DIR, "styles.css"), "utf8");

// --- DOM: inline CSS, TANPA <script src> (app.js dieval manual setelah stub) ---
const dom = new JSDOM(
  html
    .replace('<link rel="stylesheet" href="styles.css">', `<style>${css}</style>`)
    .replace('<script src="app.js"></script>', ""),
  { url: "http://localhost/", runScripts: "outside-only", pretendToBeVisual: true },
);
const { window } = dom;
const { document } = window;

// --- Stub pywebview.api: rekam semua panggilan (method, args...) ---
const calls = [];
let stubClipboard = "";
window.pywebview = {
  api: new Proxy({}, {
    get(_t, prop) {
      return (...args) => {
        calls.push([String(prop), ...args]);
        if (prop === "get_clipboard") return Promise.resolve(stubClipboard);
        if (prop === "pause_toggle") return Promise.resolve(false);
        return Promise.resolve();
      };
    },
  }),
};

window.eval(appJs); // initWhenReady -> on_ready tercatat

// --- Harness ---
let pass = 0;
const fails = [];
function check(name, cond, extra) {
  if (cond) {
    pass++;
    console.log(`PASS  ${name}`);
  } else {
    fails.push(name);
    console.log(`FAIL  ${name}${extra !== undefined ? "  | " + JSON.stringify(extra) : ""}`);
  }
}
const $ = (id) => document.getElementById(id);
const click = (el) => el.click();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const lastCall = (name) => {
  for (let i = calls.length - 1; i >= 0; i--) {
    if (calls[i][0] === name) return calls[i];
  }
  return null;
};
const push = (...evs) => window.__pushEvents(evs);
const change = (el) => el.dispatchEvent(new window.Event("change", { bubbles: true }));
// Probe state internal app.js (S tidak diekspor — baca lewat efek DOM/API);
// busy diprobe dari tombol cancel yang enable saat busy.
const S_BUSY_PROBE = () => $("btnCancel").disabled === false;

const RES = [
  { label: "360p", fmt: "f360" },
  { label: "480p", fmt: "f480" },
  { label: "720p", fmt: "f720" },
  { label: "1080p", fmt: "f1080" },
  { label: "Best (tertinggi)", fmt: "fbest" },
];
const BOOT_BASE = {
  resolutions: RES,
  defaultResolution: "720p",
  audioCodecs: ["MP3", "M4A (AAC)", "Opus", "Vorbis (OGG)", "FLAC (lossless)", "ALAC (lossless)", "WAV (lossless)"],
  audioQualities: ["320 kbps (terbaik)", "256 kbps", "192 kbps (bawaan)", "128 kbps", "96 kbps", "64 kbps (hemat)", "VBR q0 (terbaik)", "VBR q2 (rekomendasi)", "VBR q5 (sedang)"],
  volume: ["Mati (asli)", "Normalisasi (Loudnorm)"],
  channels: ["Stereo (asli)", "Mono"],
  audioLangAuto: "Asli (auto)",
  cookies: ["Tidak ada", "Cookies tersimpan"],
  ipv4: ["Paksa IPv4 (untuk WARP)", "Otomatis (IPv4/IPv6)"],
  queueDelays: ["5", "8", "10", "15", "20", "30", "60"],
  settings: {},
  status: { ytdlpVersion: "2026.11.10", ffmpegOk: true },
  title: "YT DOWNLOAD",
};

(async () => {
  // ---- T0 Bootstrap & dropdown terisi ----
  check("T0 on_ready dipanggil saat init", lastCall("on_ready") !== null);
  push(["boot", BOOT_BASE]);
  check("T0 dropdown resolusi 5 opsi", $("resSelect").options.length === 5);
  check("T0 default resolusi 720p", $("resSelect").value === "720p");
  check("T0 dropdown codec 7 opsi", $("codecSelect").options.length === 7);
  check("T0 dropdown kualitas 9 opsi", $("aqualitySelect").options.length === 9);
  check("T0 dropdown volume 2 opsi", $("volSelect").options.length === 2);
  check("T0 dropdown channel 2 opsi", $("chanSelect").options.length === 2);
  check("T0 dropdown bahasa bawaan Asli (auto)",
        $("alangSelect").value === "Asli (auto)" && $("alangSelect").options.length === 1);
  check("T0 dropdown cookies 2 opsi (Tidak ada / Cookies tersimpan)",
        $("cookiesSelect").options.length === 2);
  check("T0 dropdown jaringan 2 opsi", $("ipv4Select").options.length === 2);
  check("T0 dropdown delay 7 opsi", $("delaySelect").options.length === 7);
  check("T0 chip yt-dlp ok", $("chipYtdlp").className.includes("ok") &&
        $("chipYtdlp").textContent.includes("2026.11.10"));
  check("T0 chip ffmpeg ok", $("chipFfmpeg").className.includes("ok"));
  check("T0 apply_ipv4_mode dipanggil (default paksa IPv4)",
        lastCall("apply_ipv4_mode") && lastCall("apply_ipv4_mode")[1] === true);

  // ---- T1 Navigasi sidebar: SEMUA 5 halaman ----
  for (const page of ["queue", "history", "failed", "log", "download"]) {
    click(document.querySelector(`.nav-item[data-page="${page}"]`));
    check(`T1 nav ${page} tampil & lainnya sembunyi`,
          $("page-" + page).hidden === false &&
          document.querySelectorAll(".page:not([hidden])").length === 1);
  }
  click(document.querySelector('.nav-item[data-page="download"]'));

  // ---- T2 SEGMENT FORMAT (bug yang dilaporkan: tidak bisa diklik) ----
  const btnAudio = document.querySelector('#fmtSeg [data-fmt="audio"]');
  const btnVideo = document.querySelector('#fmtSeg [data-fmt="video"]');
  click(btnAudio);
  check("T2 klik Audio -> segmen aktif pindah",
        btnAudio.classList.contains("active") && !btnVideo.classList.contains("active"));
  check("T2 klik Audio -> opsi audio muncul", $("audioOpts").hidden === false);
  check("T2 klik Audio -> resolusi nonaktif", $("resSelect").disabled === true);
  click(btnVideo);
  check("T2 klik Video kembali -> resolusi aktif",
        $("resSelect").disabled === false && $("audioOpts").hidden === true);

  // ---- T3 Segment cakupan + event show_scope ----
  click(document.querySelector('#scopeSeg [data-scope="playlist"]'));
  check("T3 klik scope playlist aktif",
        document.querySelector('#scopeSeg [data-scope="playlist"]').classList.contains("active"));
  push(["show_scope", true]);
  check("T3 show_scope(true) -> baris tampil & reset ke video",
        $("scopeRow").hidden === false &&
        document.querySelector('#scopeSeg [data-scope="video"]').classList.contains("active"));
  push(["show_scope", false]);
  check("T3 show_scope(false) -> baris sembunyi", $("scopeRow").hidden === true);

  // ---- T4 Cek Info via klik & Enter ----
  $("urlInput").value = "https://youtu.be/abc123";
  click($("btnInfo"));
  check("T4 klik Cek Info -> check_info(url)", lastCall("check_info") &&
        lastCall("check_info")[1] === "https://youtu.be/abc123");
  $("urlInput").value = "https://www.youtube.com/watch?v=xyz";
  $("urlInput").dispatchEvent(new window.KeyboardEvent("keydown",
    { key: "Enter", bubbles: true }));
  check("T4 Enter -> check_info(url)", lastCall("check_info")[1] === "https://www.youtube.com/watch?v=xyz");

  // ---- T5-T6 Payload Mulai Unduh & Tambah ke Queue ----
  click($("btnDownload"));
  let dl = lastCall("start_download");
  check("T5 payload video: fmtKind/resolution/scope",
        dl && dl[1].fmtKind === "video" && dl[1].resolution === "720p" &&
        dl[1].scope === "video", dl && dl[1]);
  click(btnAudio);
  $("codecSelect").value = "Opus";
  change($("codecSelect"));
  click($("btnDownload"));
  dl = lastCall("start_download");
  check("T6 payload audio: fmtKind/acodec",
        dl && dl[1].fmtKind === "audio" && dl[1].acodec === "Opus", dl && dl[1]);
  click(btnVideo);
  click($("btnQueueAdd"));
  check("T6 Tambah ke Queue -> add_to_queue", lastCall("add_to_queue") !== null);

  // ---- T7 Info video (track audio) & info playlist ----
  push(["info_video", "Ch", 90, "Judul Video", [
    { label: "en — Original", format_ids: ["1"] },
    { label: "en — Dubbed", format_ids: ["2"] },
  ]]);
  check("T7 infoBox & dropdown bahasa terisi",
        $("infoBox").textContent.includes("Judul Video") &&
        $("alangSelect").options.length === 3 &&
        $("alangSelect").textContent.includes("en — Dubbed"));
  push(["info_playlist", "Playlist Uji", 12]);
  check("T7 infoBox playlist: judul + jumlah",
        $("infoBox").textContent.includes("Playlist Uji") &&
        $("infoBox").textContent.includes("12"));

  // ---- T8 Progres realtime (width dinormalisasi CSS: pakai parseFloat) ----
  push(["file_progress", 0.5, "10 MiB", "20 MiB", "4.2 MiB/s", 31, 0.5]);
  check("T8 bar File 50%", parseFloat($("barFileFill").style.width) === 50,
        $("barFileFill").style.width);
  check("T8 label File: persen+size+ETA",
        $("lblFile").textContent.includes("50.0%") &&
        $("lblFile").textContent.includes("ETA 00:31"));
  check("T8 bar Total ikut batch 50%",
        parseFloat($("barTotalFill").style.width) === 50);
  push(["overall", 0.75]);
  check("T8 overall 75%", parseFloat($("barTotalFill").style.width) === 75);
  push(["video_start", 3, 10, "vid 3"]);
  check("T8 label Total posisi batch",
        $("lblTotal").textContent.includes("Video 3/10"));
  push(["item_start", 2, 5, "item URL"]);
  check("T8 prefix Item utk queue",
        $("lblTotal").textContent.includes("Item 2/5"));
  push(["video_done", 3, 10, "vid 3", true]);
  check("T8 video_done -> log ✅",
        $("logBox").textContent.includes("✅ [3/10] vid 3"));
  push(["file_done", 1.0]);
  check("T8 file_done -> 100% selesai",
        parseFloat($("barFileFill").style.width) === 100 &&
        $("lblFile").textContent.includes("100.0% · selesai"));

  // ---- T9 Busy state ----
  push(["busy", true, "Mengunduh..."]);
  check("T9 busy -> SEMUA tombol data-busy-disable nonaktif",
        ["btnDownload", "btnInfo", "btnSetup", "btnUpdate", "btnUninstall",
         "btnClearScreen", "btnPaste",
         "btnQueueRun", "btnQueueClear", "btnFailReload", "btnFailRetryAll",
         "btnFailClear", "btnHistReload", "btnHistClear", "delaySelect",
         "cookiesSelect", "resSelect", "codecSelect", "aqualitySelect",
         "volSelect", "chanSelect", "alangSelect", "ipv4Select"]
          .every((id) => $(id).disabled === true));
  check("T9 Buka Folder TETAP aktif saat busy (paritas legacy)",
        $("btnOpenFolder").disabled === false);
  check("T9 Tambah ke Queue TETAP aktif saat busy (paritas legacy)",
        $("btnQueueAdd").disabled === false);
  click($("btnQueueAdd"));
  check("T9 Tambah ke Queue saat busy -> add_to_queue terpanggil",
        lastCall("add_to_queue") !== null);
  check("T9 busy -> Cancel/Jeda aktif", !$("btnCancel").disabled && !$("btnPause").disabled);
  check("T9 status tugas", $("statusText").textContent.includes("Mengunduh..."));
  check("T9 bar indeterminate saat mulai",
        $("barTotalFill").classList.contains("indeterminate") &&
        $("barFileFill").classList.contains("indeterminate"));

  // ---- T10 Tombol Cancel & Pause saat busy ----
  click($("btnCancel"));
  check("T10 klik Batalkan -> cancel()", lastCall("cancel") !== null);
  click($("btnPause"));
  check("T10 klik Jeda -> pause_toggle()", lastCall("pause_toggle") !== null);
  push(["pause_state", true]);
  check("T10 tombol Jeda jadi Lanjut", $("btnPause").textContent.includes("Lanjut"));
  push(["pause_state", false]);
  check("T10 kembali ke Jeda", $("btnPause").textContent.includes("Jeda"));

  // ---- T11 Fase ffmpeg, determinate kembali, summary, worker_done ----
  push(["file_progress", 0.2, "", "", "", null, null]);
  check("T11 progres masuk -> determinate lagi",
        !$("barTotalFill").classList.contains("indeterminate"));
  push(["postprocess", "started", "Menggabungkan"]);
  check("T11 label & bar File berputar, Total tetap deterministik",
        $("lblFile").textContent.includes("Menggabungkan") &&
        $("barFileFill").classList.contains("indeterminate") &&
        !$("barTotalFill").classList.contains("indeterminate"));
  push(["postprocess", "finished"]);
  check("T11 selesai postprocess -> status Menyelesaikan",
        !$("barFileFill").classList.contains("indeterminate"));
  push(["file_reset"]);
  check("T11 file_reset -> bar File kosong",
        parseFloat($("barFileFill").style.width) === 0 &&
        $("lblFile").textContent === "—");
  push(["summary", "✅ Selesai uji", false]);
  check("T11 summary -> status", $("statusText").textContent === "✅ Selesai uji",
        JSON.stringify($("statusText").textContent));
  let lastToast = $("toastWrap").lastElementChild;
  check("T11 summary -> toast terakhir berisi teks",
        lastToast && lastToast.textContent.includes("✅ Selesai uji"),
        lastToast && lastToast.textContent);
  push(["worker_done"]);
  check("T11 worker_done -> busy off & tombol aktif & status summary",
        !$("btnDownload").disabled && $("btnCancel").disabled &&
        $("statusText").textContent === "✅ Selesai uji");

  // ---- T12 Log trim 500 ----
  for (let i = 0; i < 600; i++) push(["log", `baris ${i}`]);
  check("T12 log dibatasi 500 baris", $("logBox").childElementCount === 500);

  // ---- T13 Riwayat gagal: render, retry terpilih & semua & bersihkan ----
  push(["failed_refresh", [
    { title: "Gagal A", url: "https://youtu.be/a1", playlist: "", kind: "single" },
    { title: "Gagal B", url: "https://youtu.be/a2", playlist: "PL", kind: "playlist" },
  ]]);
  check("T13 2 baris gagal + badge",
        $("failedList").querySelectorAll(".item-row").length === 2 &&
        $("badgeFailed").textContent === "2" && !$("badgeFailed").hidden);
  click($("failedList").querySelectorAll(".item-check")[0]);
  click($("btnFailRetrySel"));
  check("T13 retry terpilih -> retry_failed([urlA])",
        lastCall("retry_failed") &&
        JSON.stringify(lastCall("retry_failed")[1]) === '["https://youtu.be/a1"]');
  click($("btnFailRetryAll"));
  check("T13 retry semua -> 2 url", lastCall("retry_failed")[1].length === 2);
  click($("btnFailReload"));
  check("T13 muat ulang -> refresh_failed", lastCall("refresh_failed") !== null);
  click($("btnFailClear"));
  check("T13 bersihkan riwayat gagal -> clear_failed_history",
        lastCall("clear_failed_history") !== null);

  // ---- T14 Riwayat unduhan: SEMUA aksi ----
  push(["history_refresh", [
    { title: "Riwayat 1", url: "https://youtu.be/h1", path: "downloads\\x.mp4",
      kind: "single", fmt: RES[2].fmt, time: "2026-11-22 10:00:00" },
    { title: "Riwayat 2", url: "https://youtu.be/h2", path: "downloads\\y.mp4",
      kind: "single", fmt: RES[2].fmt, time: "2026-11-22 11:00:00" },
  ]]);
  check("T14 2 baris riwayat + badge",
        $("historyList").querySelectorAll(".item-row").length === 2 &&
        $("badgeHistory").textContent === "2");
  const histChecks = $("historyList").querySelectorAll(".item-check");
  click(histChecks[0]);
  check("T14 1 entri -> buka file/folder aktif",
        !$("btnHistOpenFile").disabled && !$("btnHistOpenFolder").disabled);
  click(histChecks[1]);
  check("T14 2 entri -> buka file/folder NONAKTIF (untuk SATU entri)",
        $("btnHistOpenFile").disabled && $("btnHistOpenFolder").disabled);
  click(histChecks[0]); // lepas entri pertama — sisa tepat 1 (h2)
  click($("btnHistCopyLink"));
  check("T14 salin link -> copy_to_clipboard([url])",
        lastCall("copy_to_clipboard") &&
        JSON.stringify(lastCall("copy_to_clipboard")[1]) === '["https://youtu.be/h2"]');
  click($("btnHistOpenFile"));
  check("T14 buka file -> open_history_file(url)",
        lastCall("open_history_file") &&
        lastCall("open_history_file")[1] === "https://youtu.be/h2");
  click($("btnHistOpenFolder"));
  check("T14 buka folder -> open_history_folder(url)",
        lastCall("open_history_folder") &&
        lastCall("open_history_folder")[1] === "https://youtu.be/h2");
  click($("btnHistToQueue"));
  check("T14 riwayat -> queue + otomatis buka halaman Queue (paritas legacy)",
        lastCall("history_to_queue") !== null &&
        $("page-queue").hidden === false);
  click(document.querySelector('.nav-item[data-page="download"]')); // kembali
  click($("btnHistReload"));
  check("T14 muat ulang -> refresh_history", lastCall("refresh_history") !== null);
  click($("btnHistClear"));
  check("T14 bersihkan riwayat sukses -> clear_history_success",
        lastCall("clear_history_success") !== null);

  // ---- T15 Modal pilih format (unduh ulang) — jawab & batal ----
  click($("btnHistRedownload"));
  check("T15 modal format terbuka", $("modalOverlay").hidden === false);
  click(document.querySelector('#fcSeg [data-fmt="audio"]'));
  check("T15 pilih audio -> panel video sembunyi",
        $("fcVideo").hidden === true && $("fcAudio").hidden === false);
  $("fcCodec").value = "FLAC";
  change($("fcCodec"));
  check("T15 FLAC -> kualitas nonaktif", $("fcQual").disabled === true);
  $("fcCodec").value = "MP3";
  change($("fcCodec"));
  click(document.querySelector('#modalBox [data-act="ok"]'));
  let redl = lastCall("redownload");
  check("T15 OK -> redownload(urls, choice audio)",
        redl && redl[1][0] === "https://youtu.be/h2" &&
        redl[2].fmtKind === "audio" && redl[2].codec === "MP3", redl && redl[2]);
  click($("btnHistRedownload"));
  click(document.querySelector('#fcSeg [data-fmt="video"]'));
  $("fcRes").value = "1080p";
  click(document.querySelector('#modalBox [data-act="ok"]'));
  redl = lastCall("redownload");
  check("T15 OK video -> redownload dengan resolusi",
        redl && redl[2].fmtKind === "video" && redl[2].resolution === "1080p");
  click($("btnHistRedownload"));
  click(document.querySelector('#modalBox [data-act="cancel"]'));
  check("T15 batal modal format -> redownload TIDAK dipanggil lagi",
        lastCall("redownload") && lastCall("redownload")[2].resolution === "1080p");

  // ---- T16 Modal worker: konfirmasi & rentang playlist (jawab & batal) ----
  push(["modal", { id: 7, kind: "confirm", title: "Konfirmasi", message: "Lanjut?" }]);
  check("T16 modal confirm tampil", $("modalOverlay").hidden === false);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T16 jawaban ya -> answer_modal(7, true)",
        lastCall("answer_modal") && lastCall("answer_modal")[1] === 7 &&
        lastCall("answer_modal")[2] === true);
  push(["modal", { id: 9, kind: "playlist_range", total: 12, message: "12 video" }]);
  let inp = $("rangeInput");
  check("T16 modal rentang punya input", inp !== null);
  inp.value = "5-10";
  inp.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  check("T16 Enter rentang -> answer_modal(9, '5-10')",
        lastCall("answer_modal") && lastCall("answer_modal")[1] === 9 &&
        lastCall("answer_modal")[2] === "5-10");
  push(["modal", { id: 10, kind: "playlist_range", total: 12, message: "12 video" }]);
  click(document.querySelector('#modalBox [data-act="cancel"]'));
  check("T16 batal rentang -> answer_modal(10, null)",
        lastCall("answer_modal") && lastCall("answer_modal")[1] === 10 &&
        lastCall("answer_modal")[2] === null);

  // ---- T17 Modal info/warn (non-blocking) & keluar saat busy ----
  push(["modal_info", "Info", "Ini info"]);
  check("T17 modal info tampil", $("modalOverlay").hidden === false);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T17 OK info -> modal tertutup", $("modalOverlay").hidden === true);
  push(["modal_warn", "Peringatan", "Ini peringatan"]);
  check("T17 modal warn tampil dgn ikon ⚠",
        $("modalBox").textContent.includes("⚠") &&
        $("modalBox").textContent.includes("Ini peringatan"));
  click(document.querySelector('#modalBox [data-act="ok"]'));
  push(["exit_confirm"]);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T17 keluar -> confirm_exit(true)", lastCall("confirm_exit") &&
        lastCall("confirm_exit")[1] === true);
  push(["exit_confirm"]);
  click(document.querySelector('#modalBox [data-act="cancel"]'));
  check("T17 batal keluar -> confirm_exit(false)",
        lastCall("confirm_exit") && lastCall("confirm_exit")[1] === false);

  // ---- T18 Queue: render, run, hapus, kosongkan ----
  push(["queue_refresh", [
    { url: "https://youtu.be/q1", label: "Video (720p)" },
    { url: "https://youtu.be/q2", label: "Audio (MP3)" },
  ]]);
  check("T18 badge & tombol run",
        $("badgeQueue").textContent === "2" &&
        $("btnQueueRun").textContent.includes("(2)") &&
        !$("btnQueueRun").disabled && !$("btnQueueClear").disabled);
  click($("btnQueueRun"));
  check("T18 run -> run_queue('5')", lastCall("run_queue") &&
        lastCall("run_queue")[1] === "5");
  click($("queueList").querySelector(".item-btn.remove"));
  check("T18 hapus item pertama -> remove_from_queue(q1)",
        lastCall("remove_from_queue") &&
        lastCall("remove_from_queue")[1] === "https://youtu.be/q1");
  push(["queue_added", "x"]);
  check("T18 queue_added -> kolom URL kosong", $("urlInput").value === "");
  click($("btnQueueClear"));
  check("T18 kosongkan -> clear_queue", lastCall("clear_queue") !== null);
  push(["queue_refresh", []]);
  check("T18 queue kosong -> run & clear nonaktif",
        $("btnQueueRun").disabled && $("btnQueueClear").disabled &&
        $("badgeQueue").hidden === true);

  // ---- T19 Chips & clipboard paste & auto-paste ----
  push(["status_refresh", { ytdlpVersion: "2026.12.01", ffmpegOk: false }]);
  check("T19 chip ffmpeg warn", $("chipFfmpeg").className.includes("warn"));
  stubClipboard = "https://youtu.be/paste1";
  click($("btnPaste"));
  await wait(30);
  check("T19 tombol Paste isi URL dari clipboard",
        $("urlInput").value === "https://youtu.be/paste1");
  $("urlInput").value = "";
  window.dispatchEvent(new window.Event("focus"));
  await wait(30);
  check("T19 auto-paste saat fokus (URL kosong)",
        $("urlInput").value === "https://youtu.be/paste1");
  $("urlInput").value = "";
  S_LAST: window.dispatchEvent(new window.Event("focus"));
  await wait(30);
  check("T19 auto-paste tidak isi ulang URL yang sama (anti spam)",
        $("urlInput").value === "");

  // ---- T20 Settings: SEMUA kontrol tersimpan (debounce) ----
  $("resSelect").value = "1080p";
  change($("resSelect"));
  $("codecSelect").value = "M4A (AAC)";
  change($("codecSelect"));
  $("aqualitySelect").value = "320 kbps (terbaik)";
  change($("aqualitySelect"));
  $("volSelect").value = "Normalisasi (Loudnorm)";
  change($("volSelect"));
  $("chanSelect").value = "Mono";
  change($("chanSelect"));
  $("alangSelect").value = "en — Dubbed";
  change($("alangSelect"));
  $("cookiesSelect").value = "Cookies tersimpan";
  change($("cookiesSelect"));
  $("delaySelect").value = "30";
  change($("delaySelect"));
  $("tagsCheck").checked = true;
  change($("tagsCheck"));
  await wait(450);
  const sv = lastCall("save_settings");
  check("T20 SEMUA kontrol tersimpan di save_settings",
        sv && sv[1].resolution === "1080p" && sv[1].audio_codec === "M4A (AAC)" &&
        sv[1].audio_quality === "320 kbps (terbaik)" &&
        sv[1].volume === "Normalisasi (Loudnorm)" && sv[1].channels === "Mono" &&
        sv[1].audio_tags === true && sv[1].queue_delay === "30" &&
        sv[1].cookies === "Cookies tersimpan", sv && sv[1]);
  $("ipv4Select").value = "Otomatis (IPv4/IPv6)";
  change($("ipv4Select"));
  check("T20 ganti jaringan -> apply_ipv4_mode(false)",
        lastCall("apply_ipv4_mode") && lastCall("apply_ipv4_mode")[1] === false);
  await wait(450);
  check("T20 force_ipv4 false tersimpan",
        lastCall("save_settings")[1].force_ipv4 === false);
  $("codecSelect").value = "FLAC (lossless)";
  change($("codecSelect"));
  check("T20 lossless -> kualitas nonaktif", $("aqualitySelect").disabled === true);
  $("codecSelect").value = "MP3";
  change($("codecSelect"));
  check("T20 MP3 -> kualitas aktif lagi", $("aqualitySelect").disabled === false);

  // ---- T21 Bootstrap dengan settings tersimpan diterapkan ke UI ----
  push(["boot", {
    ...BOOT_BASE,
    settings: {
      resolution: "1080p", fmt: "audio", audio_codec: "Opus",
      audio_quality: "320 kbps (terbaik)", volume: "Normalisasi (Loudnorm)",
      channels: "Mono", audio_tags: true, queue_delay: "20", cookies: "Edge",
      force_ipv4: false,
    },
    status: { ytdlpVersion: null, ffmpegOk: false },
  }]);
  check("T21 settings diterapkan: resolusi/codec/kualitas/volume/channel/delay/cookies",
        $("resSelect").value === "1080p" && $("codecSelect").value === "Opus" &&
        $("aqualitySelect").value === "320 kbps (terbaik)" &&
        $("volSelect").value === "Normalisasi (Loudnorm)" &&
        $("chanSelect").value === "Mono" && $("delaySelect").value === "20" &&
        // settings lama "Edge" (browser) tidak ada di pilihan baru -> fallback "Tidak ada"
        $("cookiesSelect").value === "Tidak ada");
  check("T21 fmt audio tersimpan -> opsi audio tampil & resolusi nonaktif",
        $("audioOpts").hidden === false && $("resSelect").disabled === true);
  check("T21 audio_tags diterapkan", $("tagsCheck").checked === true);
  check("T21 force_ipv4 false -> jaringan otomatis + apply_ipv4_mode(false)",
        $("ipv4Select").value === "Otomatis (IPv4/IPv6)" &&
        lastCall("apply_ipv4_mode") && lastCall("apply_ipv4_mode")[1] === false);
  check("T21 chip yt-dlp belum ada (merah)",
        $("chipYtdlp").className.includes("bad"));
  click(document.querySelector('#fmtSeg [data-fmt="video"]')); // reset ke video

  // ---- T22 Tombol alat (sidebar) ----
  click($("btnSetup"));
  check("T22 Install Prasyarat -> setup()", lastCall("setup") !== null);
  click($("btnUpdate"));
  check("T22 Update yt-dlp -> update_ytdlp()", lastCall("update_ytdlp") !== null);
  click($("btnOpenFolder"));
  check("T22 Buka Folder -> open_downloads()", lastCall("open_downloads") !== null);
  click($("btnUninstall"));
  check("T22 Uninstall -> uninstall()", lastCall("uninstall") !== null);

  // ---- T23 Toast: maksimal 4 + kelas error ----
  for (let i = 0; i < 6; i++) push(["summary", `toast ${i}`, false]);
  check("T23 toast maksimal 4", $("toastWrap").childElementCount === 4,
        $("toastWrap").childElementCount);
  push(["summary", "toast gagal", true]);
  check("T23 toast error berkelas err",
        $("toastWrap").lastElementChild.className.includes("err"));

  // ---- T25 Auto-paste via event native window_focus (fix fokus WebView2) ----
  $("urlInput").value = "";
  stubClipboard = "https://youtu.be/fokus1";
  push(["window_focus", true]);
  await wait(30);
  check("T25 event window_focus -> URL auto terisi (tanpa Ctrl+V)",
        $("urlInput").value === "https://youtu.be/fokus1");
  push(["window_focus", true]);
  await wait(30);
  check("T25 fokus ulang dgn clipboard sama -> tidak isi ulang (anti spam)",
        $("urlInput").value === "https://youtu.be/fokus1");
  $("urlInput").value = "ketikan manual user";
  stubClipboard = "https://youtu.be/lain";
  push(["window_focus", true]);
  await wait(30);
  check("T25 fokus saat kolom berisi -> ketikan user TIDAK ditimpa",
        $("urlInput").value === "ketikan manual user");
  $("urlInput").value = "";

  // ---- T26 Halaman Pengaturan: toggle auto-paste ON/OFF ----
  click(document.querySelector('.nav-item[data-page="settings"]'));
  check("T26 halaman Pengaturan tampil", $("page-settings").hidden === false);
  check("T26 toggle auto-paste ON (default)", $("autoPasteCheck").checked === true);
  $("autoPasteCheck").checked = false;
  change($("autoPasteCheck"));
  await wait(450);
  check("T26 toggle OFF -> save_settings auto_paste false",
        lastCall("save_settings") && lastCall("save_settings")[1].auto_paste === false);
  $("urlInput").value = "";
  stubClipboard = "https://youtu.be/afterToggle";
  push(["window_focus", true]);
  await wait(30);
  check("T26 auto-paste OFF -> clipboard TIDAK diisi otomatis",
        $("urlInput").value === "");
  $("autoPasteCheck").checked = true;
  change($("autoPasteCheck"));
  await wait(450);
  push(["window_focus", true]);
  await wait(30);
  check("T26 toggle ON lagi -> clipboard diisi otomatis",
        $("urlInput").value === "https://youtu.be/afterToggle");
  check("T26 settings tersimpan auto_paste true",
        lastCall("save_settings")[1].auto_paste === true);

  // ---- T27 Cookies manual UI: dropdown terkunci & terbuka ----
  check("T27 dropdown cookies bawaan disabled (belum valid)",
        $("cookiesSelect").disabled === true && $("cookiesSelect").value === "Tidak ada");
  $("cookiesText").value = "__Secure-1PSID=abc";
  click($("btnCookiesCheck"));
  check("T27 Cek Cookies -> check_cookies(text) dipanggil",
        lastCall("check_cookies") && lastCall("check_cookies")[1] === "__Secure-1PSID=abc");
  push(["boot", { ...BOOT_BASE, cookiesValid: true, cookiesCount: 3,
                  settings: { cookies: "Cookies tersimpan" } }]);
  check("T27 cookiesValid -> dropdown aktif & pilihan 'Cookies tersimpan'",
        !$("cookiesSelect").disabled &&
        $("cookiesSelect").value === "Cookies tersimpan" &&
        $("btnCookiesClear").hidden === false,
        { disabled: $("cookiesSelect").disabled, value: $("cookiesSelect").value,
          clearHidden: $("btnCookiesClear").hidden, busy: S_BUSY_PROBE() });
  click($("btnDownload"));
  dl = lastCall("start_download");
  check("T27 payload cookies 'Cookies tersimpan'",
        dl && dl[1].cookies === "Cookies tersimpan");
  push(["boot", { ...BOOT_BASE, cookiesValid: false, cookiesCount: 0, settings: {} }]);
  check("T27 cookiesValid false -> dropdown terkunci + reset Tidak ada + hint Pengaturan",
        $("cookiesSelect").disabled === true &&
        $("cookiesSelect").value === "Tidak ada" &&
        $("cookiesHint").textContent.includes("Pengaturan"));
  check("T27 tombol Hapus Cookies SELALU tampil (bisa hapus kapan pun)",
        $("btnCookiesClear").hidden === false);
  click($("btnCookiesClear"));
  check("T27 klik Hapus -> modal konfirmasi tampil",
        $("modalOverlay").hidden === false);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T27 konfirmasi ya -> clear_cookies dipanggil + textarea dikosongkan",
        lastCall("clear_cookies") !== null && $("cookiesText").value === "");
  click(document.querySelector('.nav-item[data-page="download"]'));

  // ---- T24 Bersihkan tampilan ----
  click($("btnClearScreen"));
  check("T24 bersihkan -> log 1 baris & status Siap & URL kosong",
        $("logBox").childElementCount === 1 &&
        $("statusText").textContent === "Siap." && $("urlInput").value === "");

  console.log(`\n== ${pass} pass, ${fails.length} fail ==`);
  if (fails.length) {
    console.log("GAGAL: " + fails.join(" · "));
    process.exit(1);
  }
  process.exit(0);
})().catch((e) => {
  console.error("CRASH:", e);
  process.exit(1);
});
