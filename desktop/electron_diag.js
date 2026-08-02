const electron = require("electron");
console.log("typeof electron:", typeof electron);
console.log("electron keys:", Object.getOwnPropertyNames(electron).slice(0, 20).join(", "));
if (typeof electron === "object" && electron.app) {
  console.log("app exists:", typeof electron.app);
} else {
  console.log("app MISSING! electron value:", String(electron).substring(0, 100));
}
