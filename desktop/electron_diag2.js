console.log("process.type:", process.type);
console.log("process.versions.electron:", process.versions.electron);
console.log("process.versions.node:", process.versions.node);
console.log("module.paths:", JSON.stringify(module.paths));
try {
  const resolved = require.resolve("electron");
  console.log("require.resolve('electron'):", resolved);
} catch(e) {
  console.log("require.resolve failed:", e.message);
}
