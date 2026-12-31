// Webex Assist — desktop app (prototype).
//
// What Electron is: a desktop app made from a web page (Chromium) plus a Node.js "main process" that
// can do desktop things (windows, tray icon, notifications, starting other programs).
//
// How this prototype fits together:
//   1. The main process (this file) starts the existing Python server as a child process
//      ("sidecar"): `python -m listener`, the same thing you'd run in a terminal. It keeps polling
//      Webex, triaging, and serving the web UI on http://127.0.0.1:8000.
//      (If a server is already running on that port, the app just uses it.)
//   2. A window shows that web UI, so the app looks and works exactly like the browser version.
//   3. A tray / menu-bar icon keeps it running in the background: closing the window hides it;
//      Quit (in the tray menu) stops the app and the server.
//   4. Alerts: the server is started with DESKTOP_NOTIFIER=electron, so instead of popping up its own
//      notification it sends a `desktop_alert` event on its live-updates stream (/api/events, SSE).
//      We listen to that stream here and show a native notification under this app's name.
//      Clicking it opens the message in the window.
//
// All labels come from copy.json (no user-facing text in code).

const { app, BrowserWindow, Menu, Notification, Tray, nativeImage, session, shell } = require("electron");
const { spawn } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const path = require("path");
const copy = require("./copy.json");

const ROOT = path.resolve(__dirname, ".."); // the project folder (Python app, ui/, .env, data/)
const PORT = Number(process.env.PORT || 8000);
// 127.0.0.1, not "localhost": the server listens on IPv4, and Node may resolve localhost to IPv6 first.
const BASE = `http://127.0.0.1:${PORT}`;
const ACTION = "http://webex-assist.action/"; // fake links on the problem page (retry / login)
// Desktop-only lock (D-20): a fresh secret each start. The Python server we start requires it on every
// request, and we add it to every request this app makes, so a web browser on localhost gets "403".
const APP_TOKEN = crypto.randomBytes(24).toString("hex");
const TOKEN_HEADER = { "X-App-Token": APP_TOKEN };

let win = null;
let tray = null;
let server = null; // the Python child process, if we started it
let serverLog = []; // last lines of its output, shown when something goes wrong
let quitting = false;

const fill = (text, values = {}) => text.replace(/\{(\w+)\}/g, (m, k) => (k in values ? values[k] : m));

// ---------- the Python server ----------

function pythonCommand() {
  if (process.env.WEBEX_ASSIST_PYTHON) return process.env.WEBEX_ASSIST_PYTHON;
  const venv = process.platform === "win32"
    ? path.join(ROOT, ".venv", "Scripts", "python.exe")
    : path.join(ROOT, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return process.platform === "win32" ? "python" : "python3";
}

function logFile() {
  return path.join(app.getPath("userData"), "server.log");
}

function remember(chunk) {
  const text = chunk.toString();
  fs.appendFile(logFile(), text, () => {});
  serverLog.push(...text.split(/\r?\n/).filter(Boolean));
  serverLog = serverLog.slice(-60);
}

// Run `python <args>` in the project folder. Our env vars win over .env (python-dotenv doesn't override).
function runPython(args, extraEnv = {}) {
  const child = spawn(pythonCommand(), args, {
    cwd: ROOT,
    env: { ...process.env, PYTHONUNBUFFERED: "1", ...extraEnv },
    windowsHide: true,
  });
  child.stdout.on("data", remember);
  child.stderr.on("data", remember);
  return child;
}

function startServer() {
  serverLog = [];
  return new Promise((resolve) => {
    server = runPython(["-m", "listener"], { DESKTOP_NOTIFIER: "electron", PORT: String(PORT), APP_TOKEN });
    server.on("error", () => { server = null; resolve("pythonMissing"); }); // e.g. python not found
    server.on("exit", () => {
      server = null;
      if (!quitting) resolve("serverFailed"); // stopped before (or after) becoming healthy
      if (!quitting && win && healthyOnce) showProblem("serverFailed");
    });
    waitUntilHealthy(30000).then((ok) => { if (ok) resolve("ok"); });
  });
}

function stopServer() {
  return new Promise((resolve) => {
    if (!server) return resolve();
    const child = server;
    child.once("exit", () => resolve());
    child.kill(); // SIGTERM: uvicorn shuts down cleanly (about 2 seconds)
    setTimeout(() => { try { child.kill("SIGKILL"); } catch (e) { /* already gone */ } resolve(); }, 5000);
  });
}

function getJson(urlPath, method = "GET", body = null) {
  return new Promise((resolve) => {
    const data = body ? JSON.stringify(body) : null;
    const req = http.request(`${BASE}${urlPath}`, {
      method,
      timeout: 3000,
      headers: { ...TOKEN_HEADER, ...(data ? { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(data) } : {}) },
    }, (res) => {
      let text = "";
      res.on("data", (c) => (text += c));
      res.on("end", () => { try { resolve(res.statusCode < 300 ? JSON.parse(text) : null); } catch (e) { resolve(null); } });
    });
    req.on("error", () => resolve(null));
    req.on("timeout", () => { req.destroy(); resolve(null); });
    if (data) req.write(data);
    req.end();
  });
}

let healthyOnce = false;
async function waitUntilHealthy(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const health = await getJson("/health");
    if (health && health.ok) {
      healthyOnce = true;
      return true;
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

// ---------- live updates (SSE) → native notifications ----------

// Node has no EventSource, so read the stream by hand: events are blocks of
// "event: <type>" / "data: <json>" lines separated by a blank line.
function listenForEvents() {
  const retry = () => setTimeout(listenForEvents, 3000);
  const req = http.get(`${BASE}/api/events`, { headers: TOKEN_HEADER }, (res) => {
    let buffer = "";
    res.setEncoding("utf8");
    res.on("data", (chunk) => {
      buffer += chunk.replace(/\r\n/g, "\n");
      let end;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        handleEvent(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
      }
    });
    res.on("end", retry);
  });
  req.on("error", retry);
}

function handleEvent(block) {
  let type = "message";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) type = line.slice(6).trim();
    else if (line.startsWith("data:")) data += line.slice(5).trim();
  }
  let payload = {};
  try { payload = data ? JSON.parse(data) : {}; } catch (e) { return; }
  if (type === "desktop_alert") showAlert(payload);
}

function showAlert({ title, body, url }) {
  console.log(`[alert] ${title}: ${body}`);
  if (!Notification.isSupported()) return;
  const note = new Notification({ title, body, silent: false });
  note.on("click", () => openWindow(url));
  note.show();
}

// ---------- window ----------

// Links from the server look like http://localhost:8000/#/summaries?id=3; keep only the #/… part.
function pageUrl(url) {
  const hash = url && url.includes("#") ? url.slice(url.indexOf("#")) : "";
  return `${BASE}/${hash}`;
}

function createWindow() {
  win = new BrowserWindow({
    width: 1280,
    height: 820,
    title: copy.appName,
    icon: path.join(__dirname, "assets", "icon.png"),
    show: false,
    // The page is our local web UI; it gets no Node.js access (Electron's safe defaults, stated here).
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.once("ready-to-show", () => win.show());
  // Closing the window keeps the app (and alerts) running in the tray; Quit is in the tray menu.
  win.on("close", (e) => { if (!quitting) { e.preventDefault(); win.hide(); } });
  // Links that leave the app (e.g. to Webex) open in the normal browser.
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: "deny" }; });
  // The problem page uses fake links for its buttons.
  win.webContents.on("will-navigate", (e, url) => {
    if (url.startsWith(ACTION)) { e.preventDefault(); onAction(url.slice(ACTION.length)); }
    else if (!url.startsWith(BASE)) { e.preventDefault(); shell.openExternal(url); }
  });
}

function openWindow(url) {
  if (!win) createWindow();
  if (url) win.loadURL(pageUrl(url));
  win.show();
  win.focus();
}

const escapeHtml = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function showProblem(kind) {
  if (!win) createWindow();
  const p = copy.problem;
  const message = fill(p[kind] || p.serverFailed, { command: pythonCommand(), port: PORT });
  const loginButton = kind === "notLoggedIn" ? `<a class="b" href="${ACTION}login">${escapeHtml(p.login)}</a>` : "";
  const html = `<!doctype html><meta charset="utf-8"><title>${escapeHtml(copy.appName)}</title>
<style>body{font:14px -apple-system,Segoe UI,sans-serif;margin:40px;color:#1f2937}
h1{font-size:20px}p{white-space:pre-wrap;line-height:1.5}
.b{display:inline-block;margin:8px 8px 0 0;padding:8px 14px;border-radius:6px;background:#2563eb;color:#fff;text-decoration:none}
pre{background:#f3f4f6;padding:12px;border-radius:6px;font-size:12px;white-space:pre-wrap;max-height:50vh;overflow:auto}</style>
<h1>${escapeHtml(p.title)}</h1><p>${escapeHtml(message)}</p>
${loginButton}<a class="b" href="${ACTION}retry">${escapeHtml(p.retry)}</a>
${serverLog.length ? `<h2 style="font-size:14px;margin-top:28px">${escapeHtml(p.logHeading)}</h2><pre>${escapeHtml(serverLog.join("\n"))}</pre>` : ""}`;
  win.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`);
  win.show();
}

// ---------- tray / menu bar ----------

function trayIcon() {
  const file = process.platform === "darwin" ? "trayTemplate.png" : "tray.png";
  const image = nativeImage.createFromPath(path.join(__dirname, "assets", file));
  if (process.platform === "darwin") image.setTemplateImage(true); // macOS recolors it for light/dark
  return process.platform === "darwin" ? image : image.resize({ width: 16, height: 16 });
}

function updateTray() {
  if (!tray) return;
  const t = copy.tray;
  tray.setToolTip(t.tooltip);
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: t.open, click: () => openWindow() },
    { type: "separator" },
    { label: t.login, click: () => onAction("login") },
    { label: t.openLog, click: () => shell.openPath(logFile()) },
    { type: "separator" },
    { label: t.quit, click: () => app.quit() },
  ]));
}

// ---------- start-up, retry, login ----------

async function boot() {
  if (!fs.existsSync(path.join(ROOT, "ui", "dist", "index.html"))) return showProblem("uiNotBuilt");
  // Reuse a server that's already running (e.g. started in a terminal); otherwise start our own.
  if (!(await waitUntilHealthy(1000))) {
    const result = await startServer();
    if (result !== "ok") {
      const notLoggedIn = serverLog.some((l) => /Not logged in|scripts\.login/.test(l));
      return showProblem(result === "pythonMissing" ? "pythonMissing" : notLoggedIn ? "notLoggedIn" : "serverFailed");
    }
  }
  updateTray();
  openWindow(`${BASE}/`);
}

async function onAction(action) {
  if (action === "retry") return boot();
  if (action === "login") {
    // The login script needs port 8000 for its callback, so stop our server while it runs.
    await stopServer();
    const login = runPython(["-m", "scripts.login"]);
    login.on("exit", () => boot());
    login.on("error", () => showProblem("pythonMissing"));
  }
}

// One copy of the app at a time: a second launch just shows the window.
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => openWindow());
  app.whenReady().then(() => {
    app.setName(copy.appName);
    // Every request the window makes to our server carries the secret (pages, API calls, SSE, downloads).
    session.defaultSession.webRequest.onBeforeSendHeaders((details, callback) => {
      if (details.url.startsWith(BASE)) details.requestHeaders["X-App-Token"] = APP_TOKEN;
      callback({ requestHeaders: details.requestHeaders });
    });
    if (process.platform === "darwin" && app.dock) app.dock.setIcon(path.join(__dirname, "assets", "icon.png"));
    tray = new Tray(trayIcon());
    tray.on("click", () => openWindow()); // Windows: click the tray icon to open
    updateTray();
    listenForEvents();
    boot();
  });
  app.on("activate", () => openWindow()); // macOS: click the Dock icon
  app.on("window-all-closed", () => { /* keep running in the tray */ });
  app.on("before-quit", (e) => {
    if (quitting) return;
    quitting = true;
    if (server) { e.preventDefault(); stopServer().then(() => app.quit()); }
  });
}
