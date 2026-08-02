/**
 * 拾遗自动更新模块 — GitHub Releases 检查→下载→替换
 *
 * Uses electron-updater for automatic updates from GitHub Releases.
 * Runs in the main process, exposes IPC to renderer for status display.
 */

const { app, ipcMain, BrowserWindow } = require("electron");
const { autoUpdater } = require("electron-updater");
const log = require("electron-log");

// ── Configure ──────────────────────────────────────────────────────────────

autoUpdater.logger = log;
autoUpdater.logger.transports.file.level = "info";
autoUpdater.autoDownload = false; // Let user decide
autoUpdater.autoInstallOnAppQuit = true;

let updateWindow = null;

// ── Event handlers ─────────────────────────────────────────────────────────

autoUpdater.on("checking-for-update", () => {
  log.info("Checking for updates...");
  if (updateWindow) updateWindow.webContents.send("update-status", "checking");
});

autoUpdater.on("update-available", (info) => {
  log.info("Update available:", info.version);
  if (updateWindow) {
    updateWindow.webContents.send("update-available", {
      version: info.version,
      releaseDate: info.releaseDate,
      releaseNotes: info.releaseNotes,
    });
  }
});

autoUpdater.on("update-not-available", () => {
  log.info("No update available");
  if (updateWindow) updateWindow.webContents.send("update-status", "up-to-date");
});

autoUpdater.on("error", (err) => {
  log.error("Update error:", err.message);
  if (updateWindow) {
    updateWindow.webContents.send("update-status", "error");
    updateWindow.webContents.send("update-error", err.message);
  }
});

autoUpdater.on("download-progress", (progress) => {
  if (updateWindow) updateWindow.webContents.send("update-progress", progress);
});

autoUpdater.on("update-downloaded", () => {
  log.info("Update downloaded — ready to install");
  if (updateWindow) updateWindow.webContents.send("update-downloaded");
});

// ── IPC ────────────────────────────────────────────────────────────────────

ipcMain.handle("check-for-updates", async () => {
  try {
    const result = await autoUpdater.checkForUpdates();
    return { version: result?.updateInfo?.version || null };
  } catch (e) {
    return { error: e.message };
  }
});

ipcMain.handle("download-update", async () => {
  try {
    await autoUpdater.downloadUpdate();
    return { ok: true };
  } catch (e) {
    return { error: e.message };
  }
});

ipcMain.handle("install-update", () => {
  autoUpdater.quitAndInstall(false, true);
});

// ── Check on startup ───────────────────────────────────────────────────────

function initAutoUpdater(win) {
  updateWindow = win;
  // Check for updates after a short delay (don't block startup)
  setTimeout(() => {
    if (!app.isPackaged) {
      log.info("Dev mode — skipping update check");
      return;
    }
    autoUpdater.checkForUpdates().catch((e) => {
      log.warn("Update check failed:", e.message);
    });
  }, 5000);
}

module.exports = { initAutoUpdater };
