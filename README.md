# WealthPilot · 个人理财成长仓库（小豆云电脑 + 安卓 APK 版）

> **核心理念**：认知涨一格，仓位进一格。  
> 不买个股、不盲目推热基——专注 **现金固收 + 宽基指数 + 行业主题基金 + 黄金（ETF/积存金）**，结合 **技巧成长学院 + 板块研学/近1年排雷/0元模拟 + 定投计划 + 增量再平衡 + 小豆 AI 仓库闭环**。

---

## 一、目录结构

```text
wealth_pilot/
├── backend/                     # FastAPI + SQLite 后端与国内行情/排雷引擎
│   ├── knowledge_seed.py        # 内置 16 节 L1-L4 渐进理财实战技巧库
│   ├── db.py                    # SQLite 数据层（资产、板块、观察池、定投、草稿箱、学院）
│   ├── market.py                # 国内行情同步（天天基金 + 腾讯 ETF + 近 1 年历史排雷）
│   ├── analytics.py             # XIRR、个人净值、增量再平衡、小豆 AI 报告导出
│   └── main.py                  # REST API + 登录鉴权 + 静态托管
├── frontend/                    # 安卓原生质感移动端界面（零外部 CDN 依赖）
├── android-app/                 # Capacitor 6 安卓 .apk 封装工程
├── .github/workflows/           # GitHub Actions 云端自动编译安卓 .apk
├── scripts/
│   ├── daily_sync.py            # 小豆云电脑每日 cron 定时同步与 AI 报告刷新
│   └── xiaodou_import.py        # 小豆 AI 写入草稿箱 / 推送新技巧卡 / 导入板块研学卡
├── deploy/                      # 海外 VPS HTTPS + frp 穿透配置（总内存 <25MB）
├── start.sh                     # 小豆云电脑一键启动脚本
└── start.bat                    # Windows 本地预览启动脚本
```

---

## 二、快速部署指南（3 步走完）

### 第 1 步：在小豆云电脑启动后端（存全部数据）
1. 把本文件夹传到小豆云电脑（例如 `~/wealth_pilot`）。
2. 启动服务（首次运行会自动建 `.venv` 并安装 `fastapi`、`uvicorn`、`httpx`）：
   ```bash
   cd ~/wealth_pilot
   chmod +x start.sh
   nohup ./start.sh > wealth.log 2>&1 &
   ```
3. 配置每日自动同步净值 & 刷新 AI 报告（`crontab -e`）：
   ```cron
   # 每个工作日 15:35（ETF收盘）和 21:30（场外基金净值公布后）自动同步
   35 15 * * 1-5 cd ~/wealth_pilot && .venv/bin/python scripts/daily_sync.py >> sync.log 2>&1
   30 21 * * 1-5 cd ~/wealth_pilot && .venv/bin/python scripts/daily_sync.py >> sync.log 2>&1
   ```

### 第 2 步：用海外 VPS 配好 HTTPS 穿透（仅占 ~25MB 内存）
1. 在你的域名解析商处，添加一条 A 记录：`wealth.你的域名.com` → 指向你的海外 VPS 公网 IP。
2. 在海外 VPS 上下载 `frp`（[GitHub Releases](https://github.com/fatedier/frp/releases)）和 `Caddy`：
   * 修改 `deploy/frps.toml` 里的 `auth.token` 为强密码，后台运行：`nohup ./frps -c frps.toml > frps.log 2>&1 &`
   * 修改 `deploy/Caddyfile` 里的域名，启动 Caddy，自动免费签发 HTTPS 证书。
3. 在小豆云电脑里修改 `deploy/frpc.toml`（填入 VPS IP、相同 `auth.token` 与域名），后台运行：
   ```bash
   nohup ./frpc -c deploy/frpc.toml > frpc.log 2>&1 &
   ```
4. 浏览器打开 `https://wealth.你的域名.com/api/health`，看到 `{"status":"ok"}` 即打通！

### 第 3 步：GitHub Actions 一键云端编译安卓 `.apk`
1. 在 GitHub 新建一个**私有仓库**（注意 `.gitignore` 已自动屏蔽 `data/` 和数据库文件，绝不会泄露你的财务数据）。
2. 把 `wealth_pilot` 目录里的文件推送到该仓库的 `main` 分支。
3. 打开 GitHub 仓库 → **Actions** → 点击 **Build Android APK (WealthPilot)** → 等待约 3 分钟构建完成，在页面下方 **Artifacts** 直接下载 `WealthPilot-android-apk`，解压得到 `WealthPilot-android.apk` 传到安卓手机安装！
4. 打开手机上的 **「理财成长仓库」** App：
   * 服务器地址填：`https://wealth.你的域名.com`（点「测连通」确认）
   * 初始默认密码：`123456`（登录后请立刻在「设置」页修改！）

---

## 三、怎么让小豆 AI 帮你编辑数据与复盘？

项目内置了专为小豆 AI 设计的安全编辑工具 `scripts/xiaodou_cli.py` 和操作手册 `XIAODOU_GUIDE.md`（**每次编辑自动生成备份快照，改错可在手机 App「我的 → 数据快照备份」一键回滚**）。

### 首次授权（发给小豆一次即可）
在手机 App **「学院 → 小豆 AI 助手与复盘」** 点 **「复制小豆编辑授权指令」** 发给小豆，以后直接用自然语言指挥小豆即可：
* **校准持仓**：*“小豆，把招行积存金最新份额改成 5.5 克、现价改成 632。”*
* **识图入草稿箱**：把支付宝/天天基金截图发给小豆，*“帮我识别并推到草稿箱”*，你在手机 App 核对数字点确认入账。
* **修正/删除错账**：*“小豆，删掉刚才记错的那笔 500 块交易并回滚持仓。”*
* **调整定投/预算**：*“小豆，把每月定投沪深300的金额改成 1200。”*
* **获取新理财技巧**：*“小豆，结合我现在的持仓弱项，给我推 1 张新的 3 分钟理财技巧卡到成长学院。”*
* **研学陌生板块**：*“小豆，帮我写一份 PCB 板块的研学卡导入观察池，并跑一下近 1 年排雷体检。”*
