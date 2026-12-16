# WealthPilot AI Collaboration & Engineering Guide (AGENTS.md)

This repository contains **WealthPilot**, a personal wealth ledger and growth platform. Any AI assistant (Gemini Web, Jules, Antigravity, Claude, Codex, etc.) working on this codebase MUST follow the rules below.

## 1. Product Scope & Core Principles
- **Asset Universe**: **Mutual Funds, ETFs, Fixed Income / Bonds, and Gold ONLY.** Do NOT design features around individual stock picking or day-trading individual equities.
- **Fact vs. Analysis Decoupling (Pure Ledger v1.3.0)**:
  - Keep factual ledger records strictly isolated from subjective analysis (`import_source` separated from user notes; suppress noisy XIRR within 90 days; toggleable idle cash calculation).
  - Export factual 4-module `ai_portfolio_report.md` and support external AI prompt copy + JSON import.
- **Classification & FIFO Tracking**:
  - Two-layer categorization: primary `sector` + secondary `sub_tags`.
  - Automatic FIFO holding-day tracking and >= 7-day redemption-fee-free share calculation from transaction history.

## 2. Repository Structure
- `backend/main.py`: FastAPI server, API routes, dynamic asset `mtime` cache-busting, auth middleware.
- `backend/db.py`: SQLite schema, idempotent migrations, holdings/transactions/watchlist/FIFO logic, `ai_jobs` async task persistence.
- `backend/analytics.py`: Portfolio metrics, XIRR, allocation breakdown, factual report generation.
- `backend/market.py`: Real-time Shanghai gold/silver/platinum (CNY/g), A-share & US core indices, 12 dual-layer expandable industry sector ETFs, intraday fund estimation (index/ETF proxy or top-10 holdings), and official NAV switching.
- `backend/ai_agent.py`: Built-in dual-profile AI model switching, fast/deep reasoning tiers, web search tool, and token accounting.
- `frontend/`: Zero-build vanilla HTML/CSS/JS PWA (`index.html`, `app.js`, `styles.css`, `manifest.json`, `sw.js`). Edit directly without adding bundlers or heavy frontend frameworks.
- `android-app/`: Capacitor permanent auto-updating WebView wrapper. Regular `frontend/` and `backend/` changes take effect immediately via live web loading—no APK rebuild is needed unless `android-app/` itself changes.
- `scripts/`: Scheduled market sync (`daily_sync.py`) and maintenance CLIs (`xiaodou_cli.py`, etc.).

## 3. Hard Guardrails (Security & Stability)
1. **No Secrets or Personal Data**: NEVER hardcode API keys, passwords, tokens, server IPs, or personal portfolio data in code or docs. Keep `data/`, `*.db`, `.env*`, `backups/`, and `*.local.*` strictly ignored by Git.
2. **Backward-Compatible SQLite Migrations**: Any new table/column in `backend/db.py` MUST use idempotent `CREATE TABLE IF NOT EXISTS` or guarded `ALTER TABLE` so existing production ledgers upgrade cleanly without data loss.
3. **Preserve Existing API Key / Model Settings**: Do not alter, reset, or hardcode user-configured model endpoints or API keys.
4. **Verify Market Symbols**: Whenever adding or changing ETF/index codes in `backend/market.py`, explicitly list every new symbol and expected name so the maintainer can verify live upstream responses before deployment.
5. **Lightweight Runtime**: Production runs on a constrained single-core VPS. Avoid heavy new Python/JS dependencies, background daemons, or memory-heavy caching.
6. **No Fabricated Subjective Fields on Import**: When importing screenshots, bills, or reconciling ledger entries, NEVER auto-fill subjective fields (`emotion`, `thesis`, `lesson`, or fabricated review notes). Leave them blank unless explicitly dictated by the user.

## 4. Verification & Delivery Format
Before finishing any code change:
- Run Python syntax check: `python3 -m py_compile backend/*.py`
- Run JS syntax check: `node --check frontend/app.js`
- Keep diffs minimal, preserve LF line endings, and match existing UI tokens (`styles.css` CSS variables) for both mobile and desktop layouts.

**Delivery preference by tool:**
- **Git-capable agents (e.g., Jules / CLI agents)**: Commit cleanly to a feature branch / Pull Request without force-pushing `main`; summarize changed files and verification steps for final production review.
- **Read-only web AI (e.g., Gemini Web)**: Output a single clean standard `git diff` (unified diff) block—do NOT package redundant ZIP archives unless explicitly requested—along with a short list of files changed and items to verify in production.
