try {
  const electron = require("electron");
  console.log("[TEST] electron module keys:", Object.keys(electron).join(", "));
  console.log("[TEST] app type:", typeof electron.app);
  console.log("[TEST] app value:", electron.app);
} catch (e) {
  console.error("[TEST] require electron failed:", e.message);
}

const { app, BrowserWindow } = require("electron");

if (!app) {
  console.error("[TEST] app is undefined/null!");
  process.exit(1);
}

app.whenReady().then(() => {
  console.log("[TEST] App ready!");
  const win = new BrowserWindow({ width: 800, height: 600, title: "Test", show: true });
  win.loadURL("http://127.0.0.1:8765");
  win.once("ready-to-show", () => { console.log("[TEST] ready-to-show"); win.show(); });
  win.webContents.on("did-finish-load", () => console.log("[TEST] page loaded"));
  win.webContents.on("did-fail-load", (e, c, d, u) => console.error(`[TEST] fail: ${c} ${d}`));
  setTimeout(() => { if (!win.isVisible()) { console.log("[TEST] fallback show"); win.show(); } }, 5000);
});

app.on("window-all-closed", () => app.quit());
