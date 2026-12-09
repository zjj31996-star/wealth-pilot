import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(__dirname, "..", "..", "frontend");
const dstDir = path.resolve(__dirname, "..", "www");

fs.rmSync(dstDir, { recursive: true, force: true });
fs.mkdirSync(dstDir, { recursive: true });

// Copy icon for splash screen
fs.copyFileSync(path.join(srcDir, "icon.svg"), path.join(dstDir, "icon.svg"));

// Build a permanent Auto-Updating WebView Launcher Shell:
// User enters their private VPS HTTPS URL once -> App saves it in localStorage
// and always loads the live latest UI directly inside the native Android WebView
// (zero future APK reinstalls needed, and zero private domain leaked in GitHub!).
const launcherHtml = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover" />
  <title>理财成长仓库</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
      padding: 24px; background: #0f172a; color: #f8fafc;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "HarmonyOS Sans SC", sans-serif;
    }
    .card {
      width: 100%; max-width: 380px; background: #1e293b; border: 1px solid rgba(148,163,184,0.18);
      border-radius: 24px; padding: 28px 22px; text-align: center;
      box-shadow: 0 20px 50px rgba(0,0,0,0.4);
    }
    img { width: 64px; height: 64px; border-radius: 16px; margin-bottom: 14px; }
    h1 { margin: 0 0 6px; font-size: 20px; }
    p { margin: 0 0 18px; font-size: 13px; color: #94a3b8; line-height: 1.5; }
    input {
      width: 100%; padding: 12px 14px; border-radius: 12px; border: 1px solid rgba(148,163,184,0.28);
      background: #0f172a; color: #f8fafc; font-size: 14px; outline: none; margin-bottom: 12px;
    }
    input:focus { border-color: #3b82f6; }
    button {
      width: 100%; padding: 12px; border: none; border-radius: 12px; background: #2563eb;
      color: #fff; font-size: 14px; font-weight: 600; cursor: pointer;
    }
    .ghost { background: transparent; border: 1px solid rgba(148,163,184,0.25); color: #cbd5e1; margin-top: 8px; }
    .msg { font-size: 12.5px; color: #fb7185; margin-top: 10px; min-height: 18px; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div id="loadingBox" class="card hidden">
    <img src="./icon.svg" alt="logo" />
    <h1>理财成长仓库</h1>
    <p id="loadStatus">正在连接服务器并加载最新版界面...</p>
    <button class="ghost" onclick="showSetup()">修改服务器地址</button>
  </div>

  <div id="setupBox" class="card hidden">
    <img src="./icon.svg" alt="logo" />
    <h1>绑定你的理财服务器</h1>
    <p>只需填写一次。绑定后每次打开软件自动热更新最新界面，无需再重新下载安装 APK。</p>
    <input id="urlInput" type="url" placeholder="https://你的域名/wealth-app" />
    <button id="btnGo" onclick="connectAndSave()">连接并进入仓库</button>
    <div id="errMsg" class="msg"></div>
  </div>

  <script>
    const KEY = "wp_live_server_url";

    function normalizeUrl(raw) {
      let u = (raw || "").trim().replace(/\\/+$/, "");
      if (u && !/^https?:\\/\\//i.test(u)) u = "https://" + u;
      return u;
    }

    function showSetup(err) {
      document.getElementById("loadingBox").classList.add("hidden");
      document.getElementById("setupBox").classList.remove("hidden");
      document.getElementById("urlInput").value = localStorage.getItem(KEY) || "";
      document.getElementById("errMsg").textContent = err || "";
    }

    async function launch(url) {
      document.getElementById("setupBox").classList.add("hidden");
      document.getElementById("loadingBox").classList.remove("hidden");
      document.getElementById("loadStatus").textContent = "正在连接最新界面...";
      try {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), 8000);
        const r = await fetch(url + "/api/health", { signal: ctrl.signal, cache: "no-store" });
        clearTimeout(t);
        if (!r.ok) throw new Error("服务器返回 " + r.status);
        window.location.replace(url + "/");
      } catch (e) {
        showSetup("暂时无法连接服务器，请检查网络或代理后重试：" + (e.message || e));
      }
    }

    async function connectAndSave() {
      const btn = document.getElementById("btnGo");
      const url = normalizeUrl(document.getElementById("urlInput").value);
      if (!url) { document.getElementById("errMsg").textContent = "请输入服务器地址"; return; }
      btn.disabled = true;
      btn.textContent = "正在测试连通...";
      document.getElementById("errMsg").textContent = "";
      try {
        const r = await fetch(url + "/api/health", { cache: "no-store" });
        const d = await r.json();
        if (d.status !== "ok") throw new Error("健康检查未通过");
        localStorage.setItem(KEY, url);
        window.location.replace(url + "/");
      } catch (e) {
        document.getElementById("errMsg").textContent = "连接失败，请核对地址或网络状态";
      } finally {
        btn.disabled = false;
        btn.textContent = "连接并进入仓库";
      }
    }

    const saved = localStorage.getItem(KEY);
    if (saved) launch(saved);
    else showSetup();
  </script>
</body>
</html>
`;

fs.writeFileSync(path.join(dstDir, "index.html"), launcherHtml, "utf-8");
console.log("Built permanent Auto-Updating Android Launcher in", dstDir);
