const electron = require("electron");
console.log("[TEST] typeof electron:", typeof electron);
console.log("[TEST] electron.constructor.name:", electron.constructor.name);
console.log("[TEST] electron.length:", electron.length);
console.log("[TEST] Has 'app' key:", electron.hasOwnProperty('app'));
console.log("[TEST] electron.app:", electron.app);

// Try accessing via different methods
const app = electron.app || (electron.default && electron.default.app);
console.log("[TEST] app via fallback:", app);

// Check if it's a Buffer
if (Buffer.isBuffer(electron)) {
  console.log("[TEST] electron is a Buffer! First 20 bytes:", electron.slice(0, 20).toString('hex'));
}

process.exit(0);