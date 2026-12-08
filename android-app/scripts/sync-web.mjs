import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(__dirname, "..", "..", "frontend");
const dstDir = path.resolve(__dirname, "..", "www");

fs.rmSync(dstDir, { recursive: true, force: true });
fs.mkdirSync(dstDir, { recursive: true });

for (const entry of fs.readdirSync(srcDir)) {
  const srcPath = path.join(srcDir, entry);
  const dstPath = path.join(dstDir, entry);
  if (fs.statSync(srcPath).isFile()) {
    fs.copyFileSync(srcPath, dstPath);
  }
}

console.log(`Synced frontend assets from ${srcDir} -> ${dstDir}`);
