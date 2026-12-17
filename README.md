# WealthPilot · 个人理财成长仓库（v1.3.0 纯净账本 · 云端常驻 + 热更新 APK）

> **核心理念**：记录与分析解耦，认知涨一格，仓位进一格。  
> **投资边界**：仅做 **现金固收 + 宽基指数 + 行业主题基金 + 黄金（ETF/积存金）**，不买个股、不盲目推热基。

---

## 一、核心能力（纯净账本 v1.3.0）

- **纯净事实账本（记录与分析解耦）**
  - `import_source` 与用户主观备注严格隔离，账单/截图导入不伪造情绪、逻辑与复盘字段；
  - 持有期不足 90 天自动屏蔽失真 XIRR，闲置现金统计支持随时开关；
  - 一键导出纯事实 4 模块 `ai_portfolio_report.md` 与 `ai_portfolio_snapshot.json`。
- **双层分类 + FIFO 持有跟踪**
  - 一级板块分类 `sector` + 二级属性标签 `sub_tags`（如 `偏半导体`、`主动混合`）；
  - 按交易流水 **FIFO** 自动计算真实持有天数与满 7 天免赎回费份额。
- **实时行情与盘中估值**
  - 国内上海金银铂（`Au99.99` / `Ag` / `Pt`，元/克）+ A/美股核心指数（含科创 50 / 科创 100）+ **12 大双层可展开行业赛道 ETF**（支持二级细分与领涨高亮）；
  - 交易日盘中自动按跟踪 ETF/指数或重仓股算实时估值，晚间自动切换官方确认净值。
- **内置 AI 引擎 & 外部联网 AI 闭环**
  - 内置 AI 支持双套模型方案 0ms 秒切、⚡ 极速 / 🧠 深度思考档位、后台队列持久化、`web_search` 联网及 Token 统计；
  - 支持 **4 档场景化外部 AI 提示词**（月度体检 / 突发解读 / 季度排雷 / 自由提问）一键复制，以及外部 AI `JSON` 结论安全校验导入。

---

## 二、目录结构

```text
wealth_pilot/
├── AGENTS.md                    # 多 AI 协作与工程规范（架构、脱敏红线、交付格式）
├── backend/                     # FastAPI + SQLite 后端与国内行情/分析引擎
│   ├── main.py                  # REST API、登录鉴权、动态资源版本戳缓存控制
│   ├── db.py                    # SQLite 数据层、幂等迁移、FIFO 计算、AI 任务持久化
│   ├── market.py                # 贵金属/指数/12大双层赛道 ETF、盘中估值与近 1 年排雷
│   ├── analytics.py             # XIRR、增量再平衡、纯事实报告与 4 档外部 AI 提示词
│   ├── ai_agent.py              # 双模型方案切换、联网检索与 Token 统计
│   └── knowledge_seed.py        # 内置 L1-L4 渐进理财实战技巧库
├── frontend/                    # 零构建原生 HTML/CSS/JS PWA（无外部 CDN 依赖）
├── android-app/                 # Capacitor 永久热更新安卓 WebView 壳工程
├── .github/workflows/           # GitHub Actions（android-app 变更时云端打包 APK）
├── scripts/
│   ├── daily_sync.py            # 交易日定时行情同步与 AI 报告刷新
│   ├── xiaodou_cli.py           # 服务端 CLI（含自动备份、holding/tx/export-prompt 等）
│   ├── xiaodou_import.py        # CLI/JSON 批量导入草稿箱、技巧卡与观察池
│   └── xiaodou_remote.py        # 基于 X-API-Key 的远程 HTTPS 数据管理 CLI
├── deploy/                      # 历史反向代理参考模板（当前生产已转为 VPS 直连常驻）
├── start.sh / start.bat         # Linux / Windows 通用启动脚本
└── requirements.txt             # Python 轻量依赖（FastAPI / Uvicorn / httpx）
```

---

## 三、生产运行架构（云端 VPS 24 小时常驻）

系统已从早期电脑端彻底迁移为 **云端 Linux VPS 单机 24 小时常驻运行**（轻量低内存占用，不依赖任何本地电脑开机）：

```text
浏览器 / 安卓热更新 APK
        │  HTTPS
        ▼
Cloudflare Tunnel ──▶ Nginx (127.0.0.1) ──▶ Uvicorn / FastAPI (127.0.0.1:18899)
                                                  │
                                                  ▼
                                        SQLite (data/wealth.db)
```

- **服务托管**：`systemd` 守护单进程 `uvicorn backend.main:app`（`TZ=Asia/Shanghai`），内存上限严格控制；
- **定时任务**：交易日工作日 `09:00–23:30` 每 30 分钟按北京时间自动跑 `scripts/daily_sync.py` 刷新净值、金价与报告；
- **数据隐私**：`data/`、`*.db`、`backups/`、`.venv/`、`.env*` 与 `*.local.*` 全部由 `.gitignore` 严格隔离，仅源码同步至 GitHub。

---

## 四、快速本地/服务端启动（通用）

1. **安装并启动后端**：
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 18899 --workers 1
   ```
   *(或直接执行 `./start.sh` / Windows 下双击 `start.bat`)*
2. **命令行运维与提示词导出**：
   ```bash
   # 查看账本概况与持仓
   .venv/bin/python scripts/xiaodou_cli.py inspect --section all

   # 刷新行情并导出纯事实报告
   .venv/bin/python scripts/xiaodou_cli.py sync

   # 按场景导出外部联网 AI 提示词（monthly / event / quarterly / custom）
   .venv/bin/python scripts/xiaodou_cli.py export-prompt --mode monthly --budget 2000
   ```
3. **安卓端（永久热更新）**：
   - 日常改动 `frontend/` 与 `backend/` 后手机端打开即自动热更新，**无需重新编译 APK**；
   - 仅当修改 `android-app/` 时，`.github/workflows/build-android-apk.yml` 会自动云端打包并发布至 GitHub Release。

---

## 五、AI 协同开发说明

- 本仓库根目录已配备通用协作指南 **[`AGENTS.md`](./AGENTS.md)**：任何 AI 助手（Gemini 网页版、Jules、Antigravity、Claude 等）读取仓库后均可按统一工程规范生成标准 `git diff` 或 PR，经维护者核验接口后直接发布上线。
