/**
 * 拾遗桌面端 — Electron 主进程 v0.9.2
 *
 * Features:
 *  - 系统托盘图标 (关闭→隐藏到托盘)
 *  - 开机自启 (可配置)
 *  - 桌面通知
 *  - 自动启动 Python API 服务器
 *  - 单实例锁
 *  - 自动更新 (从 GitHub Releases)
 *  - 生产环境：加载构建后的 UI
 *  - 开发环境：从 Vite 开发服务器加载
 */

// ── Safe Electron import ────────────────────────────────────────────────────
// In development, node_modules/electron (npm package) may shadow the built-in
// Electron module. Detect this and provide a clear error message.
const _electronModule = require("electron");
const isElectronBuiltin = typeof _electronModule === "object" && _electronModule.app;
if (!isElectronBuiltin) {
  console.error(
    "[拾遗] FATAL: require('electron') did not return the built-in Electron module.\n" +
    "  This happens when node_modules/electron (npm package) shadows it.\n" +
    "  To run in development, use: npm run dev  (which uses electron .)\n" +
    "  Or start the server + browser directly:  python -m desktop.server.api  then open http://localhost:8765"
  );
  process.exit(1);
}

const {
  app, BrowserWindow, ipcMain, dialog, Tray, Menu,
  Notification, nativeImage,
} = _electronModule;
const path = require("path");
const { spawn } = require("child_process");
const fs = require("fs");

// ── GPU / Compatibility switches (must be set before app.whenReady) ────────
if (app.commandLine) {
  app.commandLine.appendSwitch("disable-gpu-sandbox");
  app.commandLine.appendSwitch("disable-software-rasterizer");
  // Uncomment next line if GPU driver is incompatible:
  // app.commandLine.appendSwitch("disable-gpu");
}

// ── Configuration ──────────────────────────────────────────────────────────

function _env(name, fallback) {
  const val = process.env[name];
  if (val !== undefined && val !== "") return val;
  if (name.startsWith("GLEANCHWAH_")) {
    const shortVal = process.env[name.slice(11)];
    if (shortVal !== undefined && shortVal !== "") return shortVal;
  }
  return fallback;
}

const API_PORT = parseInt(_env("GLEANCHWAH_API_PORT", "8765"), 10);
const UI_PORT = parseInt(_env("GLEANCHWAH_UI_PORT", "5173"), 10);
const isDev = process.env.NODE_ENV !== "production" && !(app.isPackaged ?? true);
const TITLE = "拾遗";
const VERSION = (app.getVersion ? app.getVersion() : "0.9.2") || "0.9.2";

// Python interpreter used ONLY as a dev/diagnostic fallback. In production the
// self-contained PyInstaller runtime (gleanchwah-server) is launched instead —
// see tools/build_desktop_runtime.py and docs/FROZEN_RUNTIME.md.
const PYTHON = process.platform === "win32"
  ? (() => {
      const venvPy = path.join(__dirname, "..", "..", ".venv", "Scripts", "python.exe");
      if (fs.existsSync(venvPy)) return venvPy;
      return "python";
    })()
  : "python3";

// Self-contained server runtime — embedded Python is preferred (smaller, faster),
// PyInstaller onefile kept as fallback for legacy installs.
function findServerRuntime() {
  if (!(app.isPackaged ?? false)) return null;
  const serverDir = path.join(process.resourcesPath, "server");

  // Option 1: Embedded Python runtime (python-embed/) — preferred, ships with the
  // standard NSIS build produced by `tools/build_embedded_runtime.py`.
  const embedDir = path.join(serverDir, "python-embed");
  const embedPy = path.join(embedDir, process.platform === "win32" ? "python.exe" : "bin/python3");
  const entryPoint = path.join(embedDir, "gleanchwah_server.py");
  if (fs.existsSync(embedPy) && fs.existsSync(entryPoint)) {
    return { type: "embed", python: embedPy, entry: entryPoint, cwd: embedDir };
  }

  // Option 2: PyInstaller onefile executable (legacy fallback)
  if (process.platform === "win32") {
    const exePath = path.join(serverDir, "gleanchwah-server.exe");
    if (fs.existsSync(exePath)) return { type: "exe", path: exePath };
  } else {
    const binPath = path.join(serverDir, "gleanchwah-server");
    if (fs.existsSync(binPath)) return { type: "exe", path: binPath };
  }

  return null;
}

// ── State ──────────────────────────────────────────────────────────────────

let mainWindow = null;
let tray = null;
let apiProcess = null;
let isQuitting = false;

// ── Single instance ────────────────────────────────────────────────────────

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
    }
  });
}

// ── Auto-start on boot ─────────────────────────────────────────────────────

function setAutoStart(enable) {
  app.setLoginItemSettings({
    openAtLogin: enable,
    path: process.execPath,
    args: [],
  });
}

// ── API Server ─────────────────────────────────────────────────────────────

function findServerPath() {
  // Production: extraResources path
  const prodPaths = [
    path.join(process.resourcesPath, "server", "api.py"),
    path.join(__dirname, "..", "..", "server", "api.py"),
  ];
  for (const p of prodPaths) {
    if (fs.existsSync(p)) return p;
  }

  // Development: relative to project root
  const devPath = path.join(__dirname, "..", "server", "api.py");
  if (fs.existsSync(devPath)) return devPath;

  return path.resolve("server", "api.py");
}

function startApiServer() {
  // Preferred: self-contained runtime — no external Python needed.
  const runtime = findServerRuntime();
  if (runtime) {
    if (runtime.type === "exe") {
      console.log(`[Electron] Starting bundled API server: ${runtime.path}`);
      apiProcess = spawn(runtime.path, [], {
        cwd: app.getPath("userData"),
        env: {
          ...process.env,
          GLEANCHWAH_API_PORT: String(API_PORT),
          API_PORT: String(API_PORT),
          PYTHONUNBUFFERED: "1",
        },
        stdio: ["ignore", "pipe", "pipe"],
      });
    } else {
      // Embedded Python runtime
      console.log(`[Electron] Starting embedded Python API server: ${runtime.python}`);
      apiProcess = spawn(runtime.python, [runtime.entry], {
        cwd: runtime.cwd,
        env: {
          ...process.env,
          GLEANCHWAH_API_PORT: String(API_PORT),
          API_PORT: String(API_PORT),
          PYTHONUNBUFFERED: "1",
        },
        stdio: ["ignore", "pipe", "pipe"],
      });
    }
    wireApiProcessLogging(runtime.path || runtime.python);
    return;
  }

  // Fallback: development / diagnostic — run from source with system Python.
  const serverPath = findServerPath();
  console.log(`[Electron] Starting API server (source): ${serverPath}`);
  if (!fs.existsSync(serverPath)) {
    console.error(`[Electron] Server not found at: ${serverPath}`);
    return;
  }
  const projectRoot = app.isPackaged
    ? path.dirname(serverPath)
    : path.resolve(__dirname, "..", "..");
  apiProcess = spawn(PYTHON, ["-m", "desktop.server.api"], {
    cwd: projectRoot,
    env: {
      ...process.env,
      GLEANCHWAH_API_PORT: String(API_PORT),
      API_PORT: String(API_PORT),  // backward compatibility
      PYTHONUNBUFFERED: "1",
      PYTHONPATH: projectRoot,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  wireApiProcessLogging(serverPath);
}

// Shared stdio + lifecycle handling for the API subprocess.
function wireApiProcessLogging(label) {
  if (!apiProcess) return;
  apiProcess.stdout.on("data", (d) => {
    const line = d.toString().trim();
    if (line) console.log(`[API] ${line}`);
  });
  apiProcess.stderr.on("data", (d) => {
    const line = d.toString().trim();
    if (line) console.log(`[API] ${line}`);
  });
  apiProcess.on("exit", (code) => {
    console.log(`[API] exited with code ${code}`);
    if (!isQuitting) {
      console.log("[Electron] Restarting API server in 2s...");
      setTimeout(startApiServer, 2000);
    }
  });
}

// ── Tray Icon ──────────────────────────────────────────────────────────────

function createTray() {
  const iconPath = path.join(__dirname, "..", "build", "tray-icon.png");
  let trayIcon;

  try {
    if (fs.existsSync(iconPath)) {
      trayIcon = nativeImage.createFromPath(iconPath);
    }
  } catch {
    // fallback below
  }

  if (!trayIcon) {
    // Create 16x16 indigo icon programmatically
    const iconSize = 16;
    const buf = Buffer.alloc(iconSize * iconSize * 4);
    for (let i = 0; i < iconSize * iconSize; i++) {
      buf[i * 4] = 0x4f;
      buf[i * 4 + 1] = 0x46;
      buf[i * 4 + 2] = 0xe5;
      buf[i * 4 + 3] = 0xff;
    }
    trayIcon = nativeImage.createFromBuffer(buf, { width: iconSize, height: iconSize });
  }

  try {
    tray = new Tray(trayIcon);
  } catch {
    return; // Tray not supported
  }

  tray.setToolTip(`${TITLE} v${VERSION}`);

  const contextMenu = Menu.buildFromTemplate([
    {
      label: "打开拾遗",
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    { type: "separator" },
    { label: `API 端口: ${API_PORT}`, enabled: false },
    { label: `版本: ${VERSION}`, enabled: false },
    { type: "separator" },
    {
      label: "开机自启",
      type: "checkbox",
      checked: app.getLoginItemSettings().openAtLogin,
      click: (mi) => {
        setAutoStart(mi.checked);
      },
    },
    { type: "separator" },
    {
      label: "退出",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);

  tray.setContextMenu(contextMenu);
  tray.on("click", () => {
    if (mainWindow) {
      mainWindow.isVisible() ? mainWindow.hide() : mainWindow.show();
    }
  });
}

// ── Main Window ────────────────────────────────────────────────────────────

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    title: `${TITLE} v${VERSION}`,
    show: false,
    titleBarStyle: process.platform === "darwin" ? "hiddenInset" : "default",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (isDev) {
    mainWindow.loadURL(`http://localhost:${UI_PORT}`);
    mainWindow.webContents.openDevTools({ mode: "detach" });
  }
  // Production load is handled by the API-health probe below so we don't
  // hit did-fail-load while PyInstaller is still decompressing.

  mainWindow.once("ready-to-show", () => {
    mainWindow.show();
    mainWindow.webContents.send("app-info", { version: VERSION });
  });

  // Fallback: if ready-to-show doesn't fire within 8s, show anyway
  setTimeout(() => {
    if (mainWindow && !mainWindow.isVisible()) {
      console.warn("[Electron] ready-to-show timeout — showing window anyway");
      mainWindow.show();
    }
  }, 8000);

  // Log page load errors for debugging
  mainWindow.webContents.on("did-fail-load", (_event, code, desc, url) => {
    console.error(`[Electron] Page load failed: ${code} ${desc} (${url})`);
  });

  // Forward renderer console messages to main-process stderr so silent
  // errors (e.g. a failing React mount) are visible in the Electron log.
  mainWindow.webContents.on(
    "console-message",
    (_event, level, message, line, sourceId) => {
      const lvl = ["DEBUG", "INFO", "WARN", "ERROR"][level] || "LOG";
      console.log(`[Renderer ${lvl}] ${message} (${sourceId}:${line})`);
    }
  );

  // CRITICAL: The bundled API server (PyInstaller onefile) can take 25-40s
  // to start because it must decompress and import a large codebase. If we
  // loadURL() before that, did-fail-load fires and the user sees a blank
  // window with no UI. Poll the API health endpoint and loadURL only once
  // it answers, with retries every 2s up to 90s.
  if (!isDev) {
    let loadAttempts = 0;
    const tryLoad = () => {
      loadAttempts += 1;
      const req = require("http").get(
        `http://127.0.0.1:${API_PORT}/api/health`,
        (res) => {
          if (res.statusCode === 200) {
            console.log(
              `[Electron] API ready (after ${loadAttempts} probe(s)) — loading UI`
            );
            mainWindow.loadURL(`http://127.0.0.1:${API_PORT}`).catch((err) => {
              console.error("[Electron] loadURL failed:", err);
            });
          } else {
            scheduleRetry();
          }
          res.resume();
        }
      );
      req.on("error", scheduleRetry);
      req.setTimeout(2000, () => {
        req.destroy();
        scheduleRetry();
      });
    };
    const scheduleRetry = () => {
      if (loadAttempts >= 45) {
        console.error(
          `[Electron] API did not become ready after ${loadAttempts} attempts (90s). Loading UI anyway — user will see an error page.`
        );
        mainWindow.loadURL(`http://127.0.0.1:${API_PORT}`).catch(() => {});
        return;
      }
      setTimeout(tryLoad, 2000);
    };
    tryLoad();
  }

  mainWindow.on("close", (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// ── IPC Handlers ───────────────────────────────────────────────────────────

ipcMain.handle("get-api-url", () => `http://127.0.0.1:${API_PORT}`);

ipcMain.handle("open-file-dialog", async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ["openFile", "openDirectory"],
    filters: [
      { name: "Documents", extensions: ["pdf", "docx", "xlsx", "pptx", "md", "txt", "csv"] },
      { name: "All Files", extensions: ["*"] },
    ],
  });
  return result.filePaths;
});

ipcMain.handle("show-notification", (_event, { title, body }) => {
  if (Notification.isSupported()) {
    new Notification({ title, body, icon: path.join(__dirname, "..", "build", "tray-icon.png") }).show();
  }
});

ipcMain.handle("get-platform", () => process.platform);
ipcMain.handle("get-version", () => VERSION);

ipcMain.handle("get-auto-start", () => app.getLoginItemSettings().openAtLogin);
ipcMain.handle("set-auto-start", (_event, enable) => {
  setAutoStart(enable);
  return app.getLoginItemSettings().openAtLogin;
});

ipcMain.handle("get-api-status", async () => {
  try {
    const http = require("http");
    return new Promise((resolve) => {
      const req = http.get(`http://127.0.0.1:${API_PORT}/api/health`, (res) => {
        let data = "";
        res.on("data", (chunk) => (data += chunk));
        res.on("end", () => {
          try {
            resolve({ running: true, data: JSON.parse(data) });
          } catch {
            resolve({ running: true, data: { raw: data } });
          }
        });
      });
      req.on("error", () => resolve({ running: false }));
      req.setTimeout(3000, () => {
        req.destroy();
        resolve({ running: false });
      });
    });
  } catch {
    return { running: false };
  }
});

// ── App Lifecycle ──────────────────────────────────────────────────────────

app.whenReady().then(() => {
  startApiServer();

  // Wait for API to start, then create UI
  setTimeout(() => {
    createTray();
    createWindow();
    // Wire auto-update (electron-updater). Lazy-required inside try/catch so a
    // missing dependency can never crash the whole app on startup.
    try {
      require("./updater").initAutoUpdater(mainWindow);
    } catch (e) {
      console.warn("[Electron] Auto-update unavailable:", e && e.message);
    }
  }, 2000);

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    } else if (mainWindow) {
      mainWindow.show();
    }
  });
});

app.on("before-quit", () => {
  isQuitting = true;
  if (apiProcess) {
    apiProcess.kill();
    apiProcess = null;
  }
});

app.on("window-all-closed", () => {
  // macOS stays in dock; on other platforms we hide to tray
});
