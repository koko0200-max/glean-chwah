const { app, BrowserWindow } = require("electron");

console.log("[TEST] App module loaded successfully");
console.log("[TEST] app.isPackaged:", app.isPackaged);
console.log("[TEST] app.getName():", app.getName ? app.getName() : "N/A");

app.whenReady().then(() => {
  console.log("[TEST] App ready, creating window...");
  const win = new BrowserWindow({
    width: 800,
    height: 600,
    title: "Electron Test - 拾遗",
    show: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  win.loadURL("http://127.0.0.1:8765");
  
  win.once("ready-to-show", () => {
    console.log("[TEST] ready-to-show fired!");
    win.show();
  });

  win.webContents.on("did-fail-load", (e, code, desc, url) => {
    console.error(`[TEST] Load FAILED: ${code} ${desc} (${url})`);
  });

  win.webContents.on("did-finish-load", () => {
    console.log("[TEST] Page loaded OK!");
  });

  setTimeout(() => {
    if (!win.isVisible()) {
      console.log("[TEST] Fallback: showing window after 5s");
      win.show();
    } else {
      console.log("[TEST] Window already visible");
    }
  }, 5000);

  console.log("[TEST] Window created");
});

app.on("window-all-closed", () => app.quit());