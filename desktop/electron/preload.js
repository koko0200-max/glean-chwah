/**
 * 拾遗 Desktop — preload script v0.5.0
 *
 * Exposes a safe `gleanchwah` bridge to renderer via contextBridge.
 * All IPC channels are whitelisted here — no direct Node access.
 */

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("gleanchwah", {
  // API
  getApiUrl: () => ipcRenderer.invoke("get-api-url"),

  // File dialog
  openFileDialog: () => ipcRenderer.invoke("open-file-dialog"),

  // Notifications
  notify: (title, body) => ipcRenderer.invoke("show-notification", { title, body }),

  // Platform info
  getPlatform: () => ipcRenderer.invoke("get-platform"),
  getVersion: () => ipcRenderer.invoke("get-version"),

  // Backend status check
  getApiStatus: () => ipcRenderer.invoke("get-api-status"),

  // Auto-start
  getAutoStart: () => ipcRenderer.invoke("get-auto-start"),
  setAutoStart: (enable) => ipcRenderer.invoke("set-auto-start", enable),

  // Auto-update
  checkForUpdates: () => ipcRenderer.invoke("check-for-updates"),
  downloadUpdate: () => ipcRenderer.invoke("download-update"),
  installUpdate: () => ipcRenderer.invoke("install-update"),

  // Event listeners (renderer → main)
  onUpdateAvailable: (cb) => {
    ipcRenderer.on("update-available", (_e, info) => cb(info));
  },
  onUpdateProgress: (cb) => {
    ipcRenderer.on("update-progress", (_e, progress) => cb(progress));
  },
  onUpdateDownloaded: (cb) => {
    ipcRenderer.on("update-downloaded", () => cb());
  },
  onUpdateStatus: (cb) => {
    ipcRenderer.on("update-status", (_e, status) => cb(status));
  },
  onAppInfo: (cb) => {
    ipcRenderer.on("app-info", (_e, info) => cb(info));
  },

  // Cleanup
  removeAllListeners: (channel) => {
    ipcRenderer.removeAllListeners(channel);
  },
});
