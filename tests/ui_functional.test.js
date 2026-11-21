/* ============================================================
   YT DOWNLOAD — Test fungsional UI (tanpa screenshot, murni log)

   Menjalankan ui/index.html + ui/app.js dalam DOM headless (jsdom):
   klik tombol/segmen & input diketik via event DOM asli, backend
   pywebview.api di-stub lalu assert dipanggil dengan payload benar.
   Yang diuji = PERILAKU (atribut, disabled, teks, panggilan API) —
   bukan tampilan visual.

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

const BOOT = {
  resolutions: [
    { label: "360p", fmt: "bestvideo[height<=360]+bestaudio/best[height<=360]/best" },
    { label: "480p", fmt: "bestvideo[height<=480]+bestaudio/best[height<=480]/best" },
    { label: "720p", fmt: "bestvideo[height<=720]+bestaudio/best[height<=720]/best" },
    { label: "1080p", fmt: "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best" },
    { label: "Best (tertinggi)", fmt: "bestvideo+bestaudio/best" },
  ],
  defaultResolution: "720p",
  audioCodecs: ["MP3", "M4A (AAC)", "Opus", "Vorbis (OGG)", "FLAC (lossless)", "ALAC (lossless)", "WAV (lossless)"],
  audioQualities: ["320 kbps (terbaik)", "256 kbps", "192 kbps (bawaan)", "128 kbps", "96 kbps", "64 kbps (hemat)", "VBR q0 (terbaik)", "VBR q2 (rekomendasi)", "VBR q5 (sedang)"],
  volume: ["Mati (asli)", "Normalisasi (Loudnorm)"],
  channels: ["Stereo (asli)", "Mono"],
  audioLangAuto: "Asli (auto)",
  cookies: ["Tidak ada", "Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi"],
  ipv4: ["Paksa IPv4 (untuk WARP)", "Otomatis (IPv4/IPv6)"],
  queueDelays: ["5", "8", "10", "15", "20", "30", "60"],
  settings: {},
  status: { ytdlpVersion: "2026.11.10", ffmpegOk: true },
  title: "YT DOWNLOAD",
};

(async () => {
  // ---- T0 Bootstrap & dropdown terisi ----
  check("T0 on_ready dipanggil saat init", lastCall("on_ready") !== null);
  push(["boot", BOOT]);
  check("T0 dropdown resolusi 5 opsi", $("resSelect").options.length === 5);
  check("T0 default resolusi 720p", $("resSelect").value === "720p");
  check("T0 dropdown codec 7 opsi", $("codecSelect").options.length === 7);
  check("T0 dropdown delay 7 opsi", $("delaySelect").options.length === 7);
  check("T0 chip yt-dlp ok", $("chipYtdlp").className.includes("ok") &&
        $("chipYtdlp").textContent.includes("2026.11.10"));
  check("T0 apply_ipv4_mode dipanggil (default paksa IPv4)",
        lastCall("apply_ipv4_mode") && lastCall("apply_ipv4_mode")[1] === true);

  // ---- T1 Navigasi sidebar ----
  click(document.querySelector('.nav-item[data-page="queue"]'));
  check("T1 halaman Queue tampil", $("page-queue").hidden === false);
  check("T1 halaman Unduh tersembunyi", $("page-download").hidden === true);
  click(document.querySelector('.nav-item[data-page="download"]'));
  check("T1 kembali ke Unduh", $("page-download").hidden === false);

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
  $("codecSelect").dispatchEvent(new window.Event("change", { bubbles: true }));
  click($("btnDownload"));
  dl = lastCall("start_download");
  check("T6 payload audio: fmtKind/acodec",
        dl && dl[1].fmtKind === "audio" && dl[1].acodec === "Opus", dl && dl[1]);
  click(btnVideo);
  click($("btnQueueAdd"));
  check("T6 Tambah ke Queue -> add_to_queue", lastCall("add_to_queue") !== null);

  // ---- T7 Info video (track audio) ----
  push(["info_video", "Ch", 90, "Judul Video", [
    { label: "en — Original", format_ids: ["1"] },
    { label: "en — Dubbed", format_ids: ["2"] },
  ]]);
  check("T7 infoBox & dropdown bahasa terisi",
        $("infoBox").textContent.includes("Judul Video") &&
        $("alangSelect").options.length === 3);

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

  // ---- T9 Busy state ----
  push(["busy", true, "Mengunduh..."]);
  check("T9 busy -> tombol utama nonaktif",
        $("btnDownload").disabled && $("btnInfo").disabled && $("btnSetup").disabled);
  check("T9 busy -> Cancel/Jeda aktif", !$("btnCancel").disabled && !$("btnPause").disabled);
  check("T9 status tugas", $("statusText").textContent.includes("Mengunduh..."));
  check("T9 bar indeterminate saat mulai",
        $("barTotalFill").classList.contains("indeterminate"));
  push(["file_progress", 0.2, "", "", "", null, null]);
  check("T9 progres masuk -> determinate lagi",
        !$("barTotalFill").classList.contains("indeterminate"));

  // ---- T10 Fase ffmpeg (indeterminate File saja) ----
  push(["postprocess", "started", "Menggabungkan"]);
  check("T10 label & bar File berputar",
        $("lblFile").textContent.includes("Menggabungkan") &&
        $("barFileFill").classList.contains("indeterminate") &&
        !$("barTotalFill").classList.contains("indeterminate"));
  push(["postprocess", "finished"]);
  check("T10 selesai postprocess -> status Menyelesaikan",
        !$("barFileFill").classList.contains("indeterminate"));

  // ---- T11 Jeda & summary & worker_done ----
  push(["pause_state", true]);
  check("T11 tombol Jeda jadi Lanjut", $("btnPause").textContent.includes("Lanjut"));
  push(["pause_state", false]);
  check("T11 kembali ke Jeda", $("btnPause").textContent.includes("Jeda"));
  push(["summary", "✅ Selesai uji", false]);
  check("T11 summary -> status", $("statusText").textContent === "✅ Selesai uji",
        JSON.stringify($("statusText").textContent));
  const lastToast = $("toastWrap").lastElementChild;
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

  // ---- T13 Riwayat gagal: render, retry terpilih & semua ----
  push(["failed_refresh", [
    { title: "Gagal A", url: "https://youtu.be/a1", playlist: "", kind: "single" },
    { title: "Gagal B", url: "https://youtu.be/a2", playlist: "PL", kind: "playlist" },
  ]]);
  check("T13 2 baris gagal + badge",
        $("failedList").querySelectorAll(".item-row").length === 2 &&
        $("badgeFailed").textContent === "2" && !$("badgeFailed").hidden);
  const cbA = $("failedList").querySelectorAll(".item-check")[0];
  click(cbA); // jsdom: click pada checkbox = toggle
  click($("btnFailRetrySel"));
  check("T13 retry terpilih -> retry_failed([urlA])",
        lastCall("retry_failed") &&
        JSON.stringify(lastCall("retry_failed")[1]) === '["https://youtu.be/a1"]');
  click($("btnFailRetryAll"));
  check("T13 retry semua -> 2 url",
        lastCall("retry_failed")[1].length === 2);

  // ---- T14 Riwayat unduhan: render & aksi ----
  push(["history_refresh", [
    { title: "Riwayat 1", url: "https://youtu.be/h1", path: "downloads\\x.mp4",
      kind: "single", fmt: BOOT.resolutions[2].fmt, time: "2026-11-22 10:00:00" },
  ]]);
  check("T14 1 baris riwayat + badge",
        $("historyList").querySelectorAll(".item-row").length === 1);
  click($("historyList").querySelector(".item-check"));
  click($("btnHistCopyLink"));
  check("T14 salin link -> copy_to_clipboard([url])",
        lastCall("copy_to_clipboard") &&
        JSON.stringify(lastCall("copy_to_clipboard")[1]) === '["https://youtu.be/h1"]');
  click($("btnHistOpenFile"));
  check("T14 buka file -> open_history_file(url)",
        lastCall("open_history_file") &&
        lastCall("open_history_file")[1] === "https://youtu.be/h1");
  click($("btnHistToQueue"));
  check("T14 riwayat -> queue", lastCall("history_to_queue") !== null);

  // ---- T15 Modal pilih format (unduh ulang) ----
  click($("btnHistRedownload"));
  check("T15 modal format terbuka", $("modalOverlay").hidden === false);
  click(document.querySelector('#fcSeg [data-fmt="audio"]'));
  check("T15 pilih audio -> panel video sembunyi",
        $("fcVideo").hidden === true && $("fcAudio").hidden === false);
  $("fcCodec").value = "FLAC";
  $("fcCodec").dispatchEvent(new window.Event("change", { bubbles: true }));
  check("T15 FLAC -> kualitas nonaktif", $("fcQual").disabled === true);
  $("fcCodec").value = "MP3";
  $("fcCodec").dispatchEvent(new window.Event("change", { bubbles: true }));
  click(document.querySelector('#modalBox [data-act="ok"]'));
  const redl = lastCall("redownload");
  check("T15 OK -> redownload(urls, choice audio)",
        redl && redl[1][0] === "https://youtu.be/h1" &&
        redl[2].fmtKind === "audio" && redl[2].codec === "MP3", redl && redl[2]);

  // ---- T16 Modal worker: konfirmasi & rentang playlist ----
  push(["modal", { id: 7, kind: "confirm", title: "Konfirmasi", message: "Lanjut?" }]);
  check("T16 modal confirm tampil", $("modalOverlay").hidden === false);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T16 jawaban ya -> answer_modal(7, true)",
        lastCall("answer_modal") && lastCall("answer_modal")[1] === 7 &&
        lastCall("answer_modal")[2] === true);
  push(["modal", { id: 9, kind: "playlist_range", total: 12, message: "12 video" }]);
  const inp = $("rangeInput");
  check("T16 modal rentang punya input", inp !== null);
  inp.value = "5-10";
  inp.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  check("T16 Enter rentang -> answer_modal(9, '5-10')",
        lastCall("answer_modal") && lastCall("answer_modal")[1] === 9 &&
        lastCall("answer_modal")[2] === "5-10");

  // ---- T17 Modal keluar saat busy ----
  push(["exit_confirm"]);
  click(document.querySelector('#modalBox [data-act="ok"]'));
  check("T17 keluar -> confirm_exit(true)", lastCall("confirm_exit") &&
        lastCall("confirm_exit")[1] === true);

  // ---- T18 Queue: render, run, hapus ----
  push(["queue_refresh", [
    { url: "https://youtu.be/q1", label: "Video (720p)" },
    { url: "https://youtu.be/q2", label: "Audio (MP3)" },
  ]]);
  check("T18 badge & tombol run",
        $("badgeQueue").textContent === "2" &&
        $("btnQueueRun").textContent.includes("(2)") &&
        !$("btnQueueRun").disabled);
  click($("btnQueueRun"));
  check("T18 run -> run_queue('5')", lastCall("run_queue") &&
        lastCall("run_queue")[1] === "5");
  click($("queueList").querySelector(".item-btn.remove"));
  check("T18 hapus item pertama -> remove_from_queue(q1)",
        lastCall("remove_from_queue") &&
        lastCall("remove_from_queue")[1] === "https://youtu.be/q1");
  push(["queue_added", "x"]);
  check("T18 queue_added -> kolom URL kosong", $("urlInput").value === "");

  // ---- T19 Chips & paste clipboard ----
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

  // ---- T20 Settings debounce ----
  $("resSelect").value = "1080p";
  $("resSelect").dispatchEvent(new window.Event("change", { bubbles: true }));
  await wait(450);
  const sv = lastCall("save_settings");
  check("T20 ubah resolusi -> save_settings (debounced)",
        sv && sv[1].resolution === "1080p", sv && sv[1]);
  $("codecSelect").value = "FLAC (lossless)";
  $("codecSelect").dispatchEvent(new window.Event("change", { bubbles: true }));
  check("T20 lossless -> kualitas nonaktif", $("aqualitySelect").disabled === true);
  $("codecSelect").value = "MP3";
  $("codecSelect").dispatchEvent(new window.Event("change", { bubbles: true }));
  check("T20 MP3 -> kualitas aktif lagi", $("aqualitySelect").disabled === false);

  // ---- T21 Bersihkan tampilan ----
  click($("btnClearScreen"));
  check("T21 bersihkan -> log 1 baris & status Siap & URL kosong",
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
