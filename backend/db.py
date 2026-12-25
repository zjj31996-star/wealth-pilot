import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

try:
    _CN_TZ: Any = ZoneInfo("Asia/Shanghai")
except Exception:
    _CN_TZ = timezone(timedelta(hours=8))


def _today_cn_str() -> str:
    return datetime.now(_CN_TZ).strftime("%Y-%m-%d")

from .knowledge_seed import BUILTIN_KNOWLEDGE_CARDS

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("WEALTH_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "wealth.db"

# 4 core asset buckets (pure funds / fixed income / gold — no individual stocks)
DEFAULT_ALLOCATIONS = [
    ("cash_fixed", "现金与固收", 40.0, 70.0, "#34d399"),
    ("broad_index", "宽基指数", 30.0, 50.0, "#818cf8"),
    ("sector_theme", "行业主题", 20.0, 30.0, "#fb7185"),
    ("gold", "黄金贵金属", 10.0, 20.0, "#fbbf24"),
]

EQUITY_CATEGORIES = {"broad_index", "sector_theme"}

PRESET_SECTORS = [
    "现金固收",
    "大盘宽基",
    "核心/稳健宽基",
    "成长宽基(双创)",
    "国防军工",
    "PCB/算力电子",
    "黄金贵金属",
    "红利低波",
    "能源",
    "有色资源",
    "医药健康",
    "消费",
    "新能源",
    "其他主题",
]


def _normalize_sub_tags(raw: str) -> str:
    parts = [p.strip() for p in re.split(r"[,，、;；]+", str(raw or "")) if p.strip()]
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return ",".join(seen)


def clean_asset_name(name: str, code: str = "") -> str:
    """Strip redundant trailing code parentheses like '光伏ETF（515790）' -> '光伏ETF'."""
    txt = (name or "").strip()
    if not txt:
        return txt
    c = (code or "").strip().upper()
    if c:
        txt = re.sub(rf"[\s]*[（(]\s*{re.escape(c)}\s*[)）]\s*$", "", txt, flags=re.IGNORECASE).strip()
    txt = re.sub(r"[\s]*[（(]\s*\d{6}\s*[)）]\s*$", "", txt).strip()
    return txt or (name or "").strip()


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return f"{salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(_hash_password(password, salt_hex), stored_hash)


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_conn():
    ensure_data_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                account_type TEXT NOT NULL DEFAULT 'cash_fixed',
                cash_balance REAL NOT NULL DEFAULT 0.0,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS holdings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'broad_index',
                sector TEXT NOT NULL DEFAULT '宽基大盘',
                market TEXT NOT NULL DEFAULT 'cn_fund',
                unit_label TEXT NOT NULL DEFAULT '份',
                account_id INTEGER NOT NULL,
                shares REAL NOT NULL DEFAULT 0.0,
                avg_cost REAL NOT NULL DEFAULT 0.0,
                current_price REAL NOT NULL DEFAULT 0.0,
                prev_price REAL NOT NULL DEFAULT 0.0,
                official_day_pct REAL,
                price_updated_at TEXT NOT NULL DEFAULT '',
                thesis TEXT NOT NULL DEFAULT '',
                stop_profit_pct REAL,
                stop_loss_pct REAL,
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE RESTRICT,
                UNIQUE(code, account_id)
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT NOT NULL,
                holding_id INTEGER,
                account_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                amount REAL NOT NULL,
                shares REAL NOT NULL DEFAULT 0.0,
                price REAL NOT NULL DEFAULT 0.0,
                fee REAL NOT NULL DEFAULT 0.0,
                as_new_principal INTEGER NOT NULL DEFAULT 0,
                realized_pnl REAL NOT NULL DEFAULT 0.0,
                reason TEXT NOT NULL DEFAULT '',
                emotion TEXT NOT NULL DEFAULT 'calm',
                lesson TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (holding_id) REFERENCES holdings(id) ON DELETE SET NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS allocation_targets (
                category TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                target_pct REAL NOT NULL DEFAULT 0.0,
                max_pct REAL NOT NULL DEFAULT 100.0,
                color TEXT NOT NULL DEFAULT '#60a5fa'
            );

            CREATE TABLE IF NOT EXISTS daily_snapshots (
                snap_date TEXT PRIMARY KEY,
                total_assets REAL NOT NULL,
                net_principal REAL NOT NULL,
                total_profit REAL NOT NULL,
                day_profit REAL NOT NULL DEFAULT 0.0,
                unit_nav REAL NOT NULL DEFAULT 1.0,
                nav_units REAL NOT NULL DEFAULT 0.0,
                equity_ratio REAL NOT NULL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS dca_plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                holding_id INTEGER NOT NULL,
                account_id INTEGER NOT NULL,
                frequency TEXT NOT NULL DEFAULT 'monthly',
                day_of_period INTEGER NOT NULL DEFAULT 10,
                amount REAL NOT NULL DEFAULT 500.0,
                active INTEGER NOT NULL DEFAULT 1,
                last_executed_date TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (holding_id) REFERENCES holdings(id) ON DELETE CASCADE,
                FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS watchlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sector TEXT NOT NULL,
                code TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'sector_theme',
                market TEXT NOT NULL DEFAULT 'cn_fund',
                cycle_type TEXT NOT NULL DEFAULT '成长景气',
                plain_intro TEXT NOT NULL DEFAULT '',
                key_indicators TEXT NOT NULL DEFAULT '',
                main_risks TEXT NOT NULL DEFAULT '',
                suggested_max_pct REAL NOT NULL DEFAULT 10.0,
                current_price REAL NOT NULL DEFAULT 0.0,
                year_return_pct REAL,
                year_max_drawdown_pct REAL,
                year_percentile REAL,
                volatility_level TEXT NOT NULL DEFAULT '',
                stats_updated_at TEXT NOT NULL DEFAULT '',
                target_entry_price REAL,
                planned_budget REAL NOT NULL DEFAULT 2000.0,
                sim_enabled INTEGER NOT NULL DEFAULT 0,
                sim_start_date TEXT NOT NULL DEFAULT '',
                sim_entry_price REAL NOT NULL DEFAULT 0.0,
                sim_amount REAL NOT NULL DEFAULT 1000.0,
                step_card_done INTEGER NOT NULL DEFAULT 0,
                step_risk_checked INTEGER NOT NULL DEFAULT 0,
                step_checklist_done INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'researching',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS tx_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL DEFAULT '小豆AI解析',
                trade_date TEXT NOT NULL,
                account_name TEXT NOT NULL DEFAULT '支付宝/天天基金',
                holding_code TEXT NOT NULL DEFAULT '',
                holding_name TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'broad_index',
                sector TEXT NOT NULL DEFAULT '宽基大盘',
                market TEXT NOT NULL DEFAULT 'cn_fund',
                unit_label TEXT NOT NULL DEFAULT '份',
                action TEXT NOT NULL DEFAULT 'buy',
                amount REAL NOT NULL,
                shares REAL NOT NULL DEFAULT 0.0,
                price REAL NOT NULL DEFAULT 0.0,
                fee REAL NOT NULL DEFAULT 0.0,
                as_new_principal INTEGER NOT NULL DEFAULT 1,
                reason TEXT NOT NULL DEFAULT '',
                emotion TEXT NOT NULL DEFAULT 'calm',
                raw_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS knowledge_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE,
                level TEXT NOT NULL DEFAULT 'L1',
                topic TEXT NOT NULL DEFAULT '理财技巧',
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                actionable_tip TEXT NOT NULL DEFAULT '',
                quiz_question TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'builtin',
                status TEXT NOT NULL DEFAULT 'unread',
                user_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                mastered_at TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS learning_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_date TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '',
                stage TEXT NOT NULL DEFAULT '启蒙试水期',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                has_image INTEGER NOT NULL DEFAULT 0,
                tool_events_json TEXT NOT NULL DEFAULT '[]',
                usage_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS ai_jobs (
                id TEXT PRIMARY KEY,
                user_msg_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'processing',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );
            """
        )

        # Lightweight schema migration for existing DBs
        ai_cols = {r["name"] for r in conn.execute("PRAGMA table_info(ai_messages)").fetchall()}
        if "usage_json" not in ai_cols:
            conn.execute("ALTER TABLE ai_messages ADD COLUMN usage_json TEXT NOT NULL DEFAULT '{}'")
        h_cols = {r["name"] for r in conn.execute("PRAGMA table_info(holdings)").fetchall()}
        if "official_day_pct" not in h_cols:
            conn.execute("ALTER TABLE holdings ADD COLUMN official_day_pct REAL")
        if "sub_tags" not in h_cols:
            conn.execute("ALTER TABLE holdings ADD COLUMN sub_tags TEXT NOT NULL DEFAULT ''")
        tx_cols = {r["name"] for r in conn.execute("PRAGMA table_info(transactions)").fetchall()}
        if "import_source" not in tx_cols:
            conn.execute("ALTER TABLE transactions ADD COLUMN import_source TEXT NOT NULL DEFAULT 'manual'")

        # Default settings
        default_pwd = os.getenv("WEALTH_PASSWORD", "123456")
        defaults = {
            "password_hash": _hash_password(default_pwd),
            "password_is_default": "1" if default_pwd == "123456" else "0",
            "session_secret": secrets.token_hex(32),
            "api_key": f"wp_{secrets.token_urlsafe(24)}",
            "monthly_budget": "2000",
            "risk_max_equity_pct": "50",
            "single_sector_max_pct": "15",
            "track_cash": "0",
            "investor_goal": "认知涨一格、仓位进一格：先打稳固收与宽基底座，学懂板块规律后再分批配置行业基金",
            "ai_provider": "gemini",
            "ai_api_key": "",
            "ai_model": "gemini-2.5-flash",
            "ai_base_url": "https://generativelanguage.googleapis.com/v1beta",
            "ai_proxy_url": "http://127.0.0.1:18080",
            "ai_write_mode": "safe",
            "ai_usage_prompt_tokens": "0",
            "ai_usage_completion_tokens": "0",
            "ai_usage_total_tokens": "0",
            "ai_usage_calls": "0",
            "ai_usage_turns": "0",
            "ai_usage_last_model": "",
            "ai_usage_reset_at": "",
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))

        for cat, label, target_pct, max_pct, color in DEFAULT_ALLOCATIONS:
            conn.execute(
                """
                INSERT OR IGNORE INTO allocation_targets(category, label, target_pct, max_pct, color)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cat, label, target_pct, max_pct, color),
            )
            conn.execute(
                "UPDATE allocation_targets SET label=? WHERE category=? AND label IN ('现金与稳健固收', '宽基与稳健指数', '行业与主题基金', '黄金避险')",
                (label, cat),
            )

        # Idempotent cleanup of legacy metadata pollution & duplicate code suffixes
        conn.execute(
            """
            UPDATE transactions
            SET import_source = CASE WHEN import_source='manual' THEN 'ocr_import' ELSE import_source END,
                reason = ''
            WHERE reason LIKE '由%核对入账' OR reason = 'AI 助手直接入账'
            """
        )
        for wr in conn.execute("SELECT id, name, code FROM watchlist").fetchall():
            cleaned = clean_asset_name(wr["name"], wr["code"])
            if cleaned != wr["name"]:
                conn.execute("UPDATE watchlist SET name=? WHERE id=?", (cleaned, wr["id"]))
        for hr in conn.execute("SELECT id, name, code, sector, sub_tags, thesis FROM holdings").fetchall():
            cleaned = clean_asset_name(hr["name"], hr["code"])
            new_sector = "国防军工" if hr["sector"] == "军工" else hr["sector"]
            new_sub = hr["sub_tags"] or ""
            if hr["code"] == "018178" and not new_sub:
                new_sub = "偏半导体"
            elif hr["code"] == "001701" and not new_sub:
                new_sub = "主动混合"
            new_thesis = hr["thesis"] or ""
            if any(
                new_thesis.startswith(prefix)
                for prefix in (
                    "从京东黄金截图导入",
                    "2026-12-10 买入",
                    "2026-12-11 周五买入",
                    "上周五买入的宽基指数定投试水",
                    "主动混合，偏科技/PCB方向",
                )
            ):
                new_thesis = ""
            if (
                cleaned != hr["name"]
                or new_sector != hr["sector"]
                or new_sub != (hr["sub_tags"] or "")
                or new_thesis != (hr["thesis"] or "")
            ):
                conn.execute(
                    "UPDATE holdings SET name=?, sector=?, sub_tags=?, thesis=? WHERE id=?",
                    (cleaned, new_sector, new_sub, new_thesis, hr["id"]),
                )

        # Seed built-in knowledge cards (idempotent via slug)
        for card in BUILTIN_KNOWLEDGE_CARDS:
            conn.execute(
                """
                INSERT OR IGNORE INTO knowledge_cards(
                    slug, level, topic, title, summary, actionable_tip, quiz_question, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'builtin')
                """,
                (
                    card["slug"],
                    card["level"],
                    card["topic"],
                    card["title"],
                    card["summary"],
                    card["actionable_tip"],
                    card["quiz_question"],
                ),
            )

        acc_count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        if acc_count == 0:
            conn.execute(
                "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
                ("默认资金账户", "cash_fixed", 0.0, "初始默认账户，可在仓库页修改或新增"),
            )


# ---------- Settings ----------
def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def update_password(new_password: str) -> None:
    set_setting("password_hash", _hash_password(new_password))
    set_setting("password_is_default", "0")


def _mask_secret(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 8:
        return "*" * len(val)
    return val[:4] + "****" + val[-4:]


def _default_ai_profiles() -> Dict[str, Dict[str, Any]]:
    cur_provider = get_setting("ai_provider", "openai")
    cur_model = get_setting("ai_model", "glm-5.3-flash")
    cur_base = get_setting("ai_base_url", "https://open.bigmodel.cn/api/paas/v4")
    cur_key = get_setting("ai_api_key", "")
    cur_proxy = get_setting("ai_proxy_url", "")
    return {
        "slot1": {
            "label": "方案 1 · 日常极速",
            "provider": cur_provider,
            "model": cur_model,
            "base_url": cur_base,
            "api_key": cur_key,
            "proxy_url": cur_proxy,
        },
        "slot2": {
            "label": "方案 2 · DeepSeek / 深度主力",
            "provider": "openai",
            "model": "deepseek-chat",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "",
            "proxy_url": "",
        },
    }


def get_ai_profiles_raw() -> Dict[str, Dict[str, Any]]:
    raw = get_setting("ai_profiles_json", "")
    defaults = _default_ai_profiles()
    if not raw:
        set_setting("ai_profiles_json", json.dumps(defaults, ensure_ascii=False))
        if not get_setting("ai_active_slot", ""):
            set_setting("ai_active_slot", "slot1")
        return defaults
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return defaults
    except Exception:
        return defaults
    out: Dict[str, Dict[str, Any]] = {}
    for slot in ("slot1", "slot2"):
        base_slot = dict(defaults[slot])
        if isinstance(parsed.get(slot), dict):
            for k in ("label", "provider", "model", "base_url", "api_key", "proxy_url"):
                if parsed[slot].get(k) is not None:
                    base_slot[k] = str(parsed[slot][k])
        out[slot] = base_slot
    return out


def get_ai_profiles_public() -> Dict[str, Dict[str, Any]]:
    raw = get_ai_profiles_raw()
    pub: Dict[str, Dict[str, Any]] = {}
    for slot, cfg in raw.items():
        k = cfg.get("api_key", "")
        pub[slot] = {
            "label": cfg.get("label") or slot,
            "provider": cfg.get("provider") or "openai",
            "model": cfg.get("model") or "",
            "base_url": cfg.get("base_url") or "",
            "proxy_url": cfg.get("proxy_url") or "",
            "api_key_configured": bool(k),
            "api_key_masked": _mask_secret(k),
        }
    return pub


def _apply_ai_profile_to_active(slot: str, cfg: Dict[str, Any]) -> None:
    set_setting("ai_active_slot", slot)
    if cfg.get("provider") in ("gemini", "openai"):
        set_setting("ai_provider", cfg["provider"])
    set_setting("ai_model", (cfg.get("model") or "").strip())
    set_setting("ai_base_url", (cfg.get("base_url") or "").strip())
    set_setting("ai_api_key", (cfg.get("api_key") or "").strip())
    set_setting("ai_proxy_url", (cfg.get("proxy_url") or "").strip())


def save_ai_profile(slot: str, data: Dict[str, Any], activate: bool = True) -> Dict[str, Any]:
    if slot not in ("slot1", "slot2"):
        raise ValueError("AI 方案仅支持 slot1 或 slot2")
    profiles = get_ai_profiles_raw()
    cur = dict(profiles[slot])
    if data.get("label") is not None and str(data["label"]).strip():
        cur["label"] = str(data["label"]).strip()
    if data.get("provider") in ("gemini", "openai"):
        cur["provider"] = data["provider"]
    if data.get("model") is not None and str(data["model"]).strip():
        cur["model"] = str(data["model"]).strip()
    if data.get("base_url") is not None:
        cur["base_url"] = str(data["base_url"]).strip()
    if data.get("proxy_url") is not None:
        cur["proxy_url"] = str(data["proxy_url"]).strip()
    if data.get("api_key") is not None and str(data["api_key"]).strip():
        cur["api_key"] = str(data["api_key"]).strip()
    profiles[slot] = cur
    set_setting("ai_profiles_json", json.dumps(profiles, ensure_ascii=False))
    active_slot = get_setting("ai_active_slot", "slot1")
    if activate or active_slot == slot:
        _apply_ai_profile_to_active(slot, cur)
    return get_all_settings_public()


def switch_ai_profile(slot: str) -> Dict[str, Any]:
    if slot not in ("slot1", "slot2"):
        raise ValueError("AI 方案仅支持 slot1 或 slot2")
    profiles = get_ai_profiles_raw()
    cfg = profiles[slot]
    _apply_ai_profile_to_active(slot, cfg)
    return get_all_settings_public()


def get_readonly_api_key() -> str:
    """Return dedicated read-only API key for external brief consumers (lazy init, never touches main api_key)."""
    cur = get_setting("readonly_api_key", "").strip()
    if not cur:
        cur = f"wpr_{secrets.token_urlsafe(24)}"
        set_setting("readonly_api_key", cur)
    return cur


def rotate_readonly_api_key() -> str:
    """Generate and persist a new read-only API key without affecting main api_key or AI keys."""
    new_key = f"wpr_{secrets.token_urlsafe(24)}"
    set_setting("readonly_api_key", new_key)
    return new_key


def get_pinned_sector_curves() -> List[str]:
    """Return user's pinned sector/sub-sector ETF symbols for home sparkline strip (max 6)."""
    raw = get_setting("pinned_sector_curves", '["562500"]')
    try:
        arr = json.loads(raw) if raw else []
    except Exception:
        arr = []
    if not isinstance(arr, list):
        return []
    out: List[str] = []
    for x in arr:
        s = str(x or "").strip()
        if s and s not in out:
            out.append(s)
        if len(out) >= 6:
            break
    return out


def get_all_settings_public() -> Dict[str, Any]:
    ai_key = get_setting("ai_api_key", "")
    active_slot = get_setting("ai_active_slot", "slot1")
    if active_slot not in ("slot1", "slot2"):
        active_slot = "slot1"
    thinking_mode = get_setting("ai_thinking_mode", "fast")
    if thinking_mode not in ("fast", "deep"):
        thinking_mode = "fast"
    return {
        "password_is_default": get_setting("password_is_default", "1") == "1",
        "api_key": get_setting("api_key", ""),
        "readonly_api_key": get_readonly_api_key(),
        "monthly_budget": float(get_setting("monthly_budget", "2000")),
        "risk_max_equity_pct": float(get_setting("risk_max_equity_pct", "50")),
        "single_sector_max_pct": float(get_setting("single_sector_max_pct", "15")),
        "track_cash": get_setting("track_cash", "0") == "1",
        "investor_goal": get_setting("investor_goal", ""),
        "pinned_sector_curves": get_pinned_sector_curves(),
        "preset_sectors": PRESET_SECTORS,
        "ai_provider": get_setting("ai_provider", "gemini"),
        "ai_api_key_configured": bool(ai_key),
        "ai_api_key_masked": _mask_secret(ai_key),
        "ai_model": get_setting("ai_model", "gemini-2.5-flash"),
        "ai_base_url": get_setting("ai_base_url", "https://generativelanguage.googleapis.com/v1beta"),
        "ai_proxy_url": get_setting("ai_proxy_url", "http://127.0.0.1:18080"),
        "ai_write_mode": get_setting("ai_write_mode", "safe"),
        "ai_thinking_mode": thinking_mode,
        "ai_active_slot": active_slot,
        "ai_profiles": get_ai_profiles_public(),
        "ai_usage": get_ai_usage_stats(),
    }


def get_ai_usage_stats() -> Dict[str, Any]:
    """Return cumulative AI token usage counters stored in settings."""
    def _int(key: str) -> int:
        try:
            return int(float(get_setting(key, "0") or 0))
        except ValueError:
            return 0

    return {
        "prompt_tokens": _int("ai_usage_prompt_tokens"),
        "completion_tokens": _int("ai_usage_completion_tokens"),
        "total_tokens": _int("ai_usage_total_tokens"),
        "calls": _int("ai_usage_calls"),
        "turns": _int("ai_usage_turns"),
        "last_model": get_setting("ai_usage_last_model", ""),
        "reset_at": get_setting("ai_usage_reset_at", ""),
    }


def record_ai_usage(usage: Dict[str, Any], is_turn: bool = True) -> None:
    """Atomically increment cumulative AI token usage counters."""
    prompt_inc = max(0, int(usage.get("prompt_tokens") or 0))
    comp_inc = max(0, int(usage.get("completion_tokens") or 0))
    total_inc = max(0, int(usage.get("total_tokens") or (prompt_inc + comp_inc)))
    calls_inc = max(0, int(usage.get("calls") or 0))
    turns_inc = 1 if is_turn else 0
    model_name = str(usage.get("model") or "").strip()

    with get_conn() as conn:
        def _add(key: str, delta: int) -> None:
            if delta <= 0:
                return
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            cur = int(float(row["value"] or 0)) if row else 0
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(cur + delta)),
            )

        _add("ai_usage_prompt_tokens", prompt_inc)
        _add("ai_usage_completion_tokens", comp_inc)
        _add("ai_usage_total_tokens", total_inc)
        _add("ai_usage_calls", calls_inc)
        _add("ai_usage_turns", turns_inc)
        if model_name:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                ("ai_usage_last_model", model_name),
            )


def reset_ai_usage_stats() -> Dict[str, Any]:
    """Reset cumulative AI token usage counters to zero."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    for k, v in (
        ("ai_usage_prompt_tokens", "0"),
        ("ai_usage_completion_tokens", "0"),
        ("ai_usage_total_tokens", "0"),
        ("ai_usage_calls", "0"),
        ("ai_usage_turns", "0"),
        ("ai_usage_reset_at", now_str),
    ):
        set_setting(k, v)
    return get_ai_usage_stats()


def list_ai_messages(limit: int = 40) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM (SELECT * FROM ai_messages ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def append_ai_message(
    role: str,
    content: str,
    has_image: bool = False,
    tool_events_json: str = "[]",
    usage_json: str = "{}",
) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO ai_messages(role, content, has_image, tool_events_json, usage_json) VALUES (?, ?, ?, ?, ?)",
            (role, content, 1 if has_image else 0, tool_events_json, usage_json),
        )
        return dict(conn.execute("SELECT * FROM ai_messages WHERE id = ?", (cur.lastrowid,)).fetchone())


def clear_ai_messages() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM ai_messages")


def create_ai_job(job_id: str, user_msg_id: int) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO ai_jobs(id, user_msg_id, status, error, updated_at) VALUES (?, ?, 'processing', '', datetime('now', 'localtime'))",
            (job_id, user_msg_id),
        )


def finish_ai_job(job_id: str, status: str = "done", error: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE ai_jobs SET status = ?, error = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (status, error[:500], job_id),
        )


def recover_interrupted_ai_jobs() -> int:
    """Mark any in-flight AI jobs interrupted by a server restart as failed and notify the chat feed."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, user_msg_id FROM ai_jobs WHERE status = 'processing' ORDER BY created_at ASC"
        ).fetchall()
        if not rows:
            return 0
        for r in rows:
            conn.execute(
                "UPDATE ai_jobs SET status = 'failed', error = '服务重启导致后台任务中断', updated_at = datetime('now', 'localtime') WHERE id = ?",
                (r["id"],),
            )
        conn.execute(
            "INSERT INTO ai_messages(role, content, has_image, tool_events_json, usage_json) VALUES ('assistant', ?, 0, '[]', '{}')",
            ("⚠️ 云端服务刚才重启更新，上一条正在后台处理的消息被中断，请重新发送。",),
        )
        return len(rows)


def get_ai_jobs_status() -> Dict[str, Any]:
    with get_conn() as conn:
        active = conn.execute("SELECT COUNT(*) FROM ai_jobs WHERE status = 'processing'").fetchone()[0]
        last_err_row = conn.execute(
            "SELECT error FROM ai_jobs WHERE status = 'failed' AND error != '' ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        return {
            "processing": active > 0,
            "active_count": int(active),
            "last_error": str(last_err_row["error"]) if last_err_row else "",
        }


# ---------- Accounts ----------
def list_accounts() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT a.*, COALESCE(SUM(h.shares * h.current_price), 0) AS holdings_value
            FROM accounts a
            LEFT JOIN holdings h ON h.account_id = a.id
            GROUP BY a.id
            ORDER BY a.id ASC
            """
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["total_value"] = round(d["cash_balance"] + d["holdings_value"], 2)
            out.append(d)
        return out


def get_or_create_account_by_name(name: str, account_type: str = "fund") -> int:
    clean = name.strip() or "默认资金账户"
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM accounts WHERE name = ?", (clean,)).fetchone()
        if row:
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, 0.0, '自动创建')",
            (clean, account_type),
        )
        return int(cur.lastrowid)


def create_account(name: str, account_type: str, cash_balance: float, note: str = "") -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
            (name.strip(), account_type, round(cash_balance, 2), note.strip()),
        )
        acc_id = cur.lastrowid
        if cash_balance > 0:
            conn.execute(
                """
                INSERT INTO transactions(trade_date, account_id, action, amount, as_new_principal, reason, emotion)
                VALUES (?, ?, 'deposit', ?, 1, '开户初始资金', '')
                """,
                (date.today().isoformat(), acc_id, round(cash_balance, 2)),
            )
        return dict(conn.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone())


def update_account(account_id: int, name: str, account_type: str, cash_balance: float, note: str = "") -> Dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE accounts SET name=?, account_type=?, cash_balance=?, note=? WHERE id=?",
            (name.strip(), account_type, round(cash_balance, 2), note.strip(), account_id),
        )
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if not row:
            raise ValueError("账户不存在")
        return dict(row)


# ---------- Holdings ----------
def list_holdings() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT h.*, a.name AS account_name, at.label AS category_label, at.color AS category_color
            FROM holdings h
            JOIN accounts a ON a.id = h.account_id
            LEFT JOIN allocation_targets at ON at.category = h.category
            ORDER BY (h.shares * h.current_price) DESC, h.id DESC
            """
        ).fetchall()
        today_cn = _today_cn_str()
        try:
            today_date = date.fromisoformat(today_cn)
        except ValueError:
            today_date = date.today()

        # Precompute FIFO open lots per holding_id for objective holding days & 7-day redemption fee tracking
        tx_rows = conn.execute(
            """
            SELECT holding_id, trade_date, action, shares
            FROM transactions
            WHERE holding_id IS NOT NULL AND action IN ('buy', 'sell') AND shares > 0
            ORDER BY trade_date ASC, id ASC
            """
        ).fetchall()
        fifo_lots: Dict[int, List[List[Any]]] = {}
        today_buy_shares: Dict[int, float] = {}
        for tr in tx_rows:
            hid = int(tr["holding_id"])
            sh = float(tr["shares"])
            if tr["action"] == "buy":
                tx_d_str = str(tr["trade_date"])[:10]
                if tx_d_str == today_cn:
                    today_buy_shares[hid] = today_buy_shares.get(hid, 0.0) + sh
                try:
                    dt_obj = date.fromisoformat(tx_d_str)
                except ValueError:
                    dt_obj = today_date
                fifo_lots.setdefault(hid, []).append([dt_obj, sh])
            elif tr["action"] == "sell":
                lots = fifo_lots.get(hid) or []
                rem = sh
                while rem > 1e-6 and lots:
                    if lots[0][1] <= rem + 1e-6:
                        rem -= lots[0][1]
                        lots.pop(0)
                    else:
                        lots[0][1] -= rem
                        rem = 0.0

        items = []
        for r in rows:
            d = dict(r)
            mv = d["shares"] * d["current_price"]
            cost_val = d["shares"] * d["avg_cost"]
            pnl = mv - cost_val
            pnl_pct = (pnl / cost_val * 100.0) if cost_val > 0 else 0.0
            price_date = str(d.get("price_updated_at") or "").strip()[:10]
            price_is_today = price_date == today_cn
            t_buy_sh = today_buy_shares.get(int(d["id"]), 0.0)
            day_eligible_sh = max(0.0, d["shares"] - t_buy_sh)
            raw_day_pnl = (
                d["shares"] * (d["current_price"] - d["prev_price"])
                if d["prev_price"] and d["prev_price"] > 0
                else 0.0
            )
            today_day_pnl = (
                day_eligible_sh * (d["current_price"] - d["prev_price"])
                if d["prev_price"] and d["prev_price"] > 0
                else 0.0
            )
            if d.get("official_day_pct") is not None:
                raw_day_pct = float(d["official_day_pct"])
            else:
                raw_day_pct = (
                    (d["current_price"] - d["prev_price"]) / d["prev_price"] * 100.0
                    if d["prev_price"] and d["prev_price"] > 0
                    else 0.0
                )
            lots = fifo_lots.get(int(d["id"])) or []
            if lots and d["shares"] > 0:
                first_dt = lots[0][0]
                holding_days: Optional[int] = max(0, (today_date - first_dt).days)
                first_buy_date: Optional[str] = first_dt.isoformat()
                free_7d = 0.0
                locked_7d = 0.0
                next_free_dt: Optional[date] = None
                for lot_dt, lot_sh in lots:
                    if (today_date - lot_dt).days >= 7:
                        free_7d += lot_sh
                    else:
                        locked_7d += lot_sh
                        unlock_dt = lot_dt + timedelta(days=7)
                        if next_free_dt is None or unlock_dt < next_free_dt:
                            next_free_dt = unlock_dt
                # Cap free/locked sum to actual holding shares in case of manual edits
                lot_total = free_7d + locked_7d
                if lot_total > 0 and abs(lot_total - d["shares"]) > 0.01:
                    scale = d["shares"] / lot_total
                    free_7d *= scale
                    locked_7d *= scale
                free_7d_shares = round(free_7d, 2)
                locked_7d_shares = round(locked_7d, 2)
                next_free_7d_date = next_free_dt.isoformat() if next_free_dt else None
            else:
                holding_days = None
                first_buy_date = None
                free_7d_shares = 0.0
                locked_7d_shares = 0.0
                next_free_7d_date = None

            d["market_value"] = round(mv, 2)
            d["cost_value"] = round(cost_val, 2)
            d["unrealized_pnl"] = round(pnl, 2)
            d["unrealized_pnl_pct"] = round(pnl_pct, 2)
            d["price_date"] = price_date
            d["price_is_today"] = price_is_today
            d["latest_day_pnl"] = round(raw_day_pnl, 2)
            d["latest_day_pct"] = round(raw_day_pct, 2)
            d["today_buy_shares"] = round(t_buy_sh, 6)
            d["day_pnl"] = round(today_day_pnl, 2) if price_is_today else 0.0
            d["day_pct"] = round(raw_day_pct, 2) if price_is_today else 0.0
            d["holding_days"] = holding_days
            d["first_buy_date"] = first_buy_date
            d["free_7d_shares"] = free_7d_shares
            d["locked_7d_shares"] = locked_7d_shares
            d["next_free_7d_date"] = next_free_7d_date
            items.append(d)
        return items


def create_or_get_holding(
    code: str,
    name: str,
    category: str,
    sector: str,
    market: str,
    account_id: int,
    unit_label: str = "份",
    current_price: float = 0.0,
    thesis: str = "",
    stop_profit_pct: Optional[float] = None,
    stop_loss_pct: Optional[float] = None,
    sub_tags: str = "",
) -> Dict[str, Any]:
    clean_code = code.strip().upper()
    clean_name = clean_asset_name(name, clean_code)
    clean_sector = sector.strip() or "其他主题"
    clean_sub = _normalize_sub_tags(sub_tags)
    clean_unit = "克" if unit_label == "克" else "份"
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT * FROM holdings WHERE code = ? AND account_id = ?",
            (clean_code, account_id),
        ).fetchone()
        if existing:
            return dict(existing)
        cur = conn.execute(
            """
            INSERT INTO holdings(
                code, name, category, sector, sub_tags, market, unit_label, account_id,
                shares, avg_cost, current_price, prev_price, thesis, stop_profit_pct, stop_loss_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?)
            """,
            (
                clean_code,
                clean_name,
                category,
                clean_sector,
                clean_sub,
                market,
                clean_unit,
                account_id,
                current_price,
                current_price,
                thesis.strip(),
                stop_profit_pct,
                stop_loss_pct,
            ),
        )
        return dict(conn.execute("SELECT * FROM holdings WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_holding_meta(
    holding_id: int,
    name: Optional[str] = None,
    category: Optional[str] = None,
    sector: Optional[str] = None,
    sub_tags: Optional[str] = None,
    market: Optional[str] = None,
    unit_label: Optional[str] = None,
    shares: Optional[float] = None,
    avg_cost: Optional[float] = None,
    current_price: Optional[float] = None,
    thesis: Optional[str] = None,
    stop_profit_pct: Optional[float] = None,
    stop_loss_pct: Optional[float] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM holdings WHERE id = ?", (holding_id,)).fetchone()
        if not row:
            raise ValueError("持仓标的不存在")
        new_price = current_price if current_price is not None else row["current_price"]
        new_prev = row["current_price"] if (current_price is not None and row["current_price"] > 0) else row["prev_price"]
        new_official_pct = None if current_price is not None else row["official_day_pct"]
        price_ts = _today_cn_str() + " " + datetime.now(_CN_TZ).strftime("%H:%M") if current_price is not None else row["price_updated_at"]
        clean_name = clean_asset_name(name, row["code"]) if name is not None else row["name"]
        clean_sub = _normalize_sub_tags(sub_tags) if sub_tags is not None else (row["sub_tags"] or "")
        conn.execute(
            """
            UPDATE holdings
            SET name=?, category=?, sector=?, sub_tags=?, market=?, unit_label=?, shares=?, avg_cost=?,
                current_price=?, prev_price=?, official_day_pct=?, price_updated_at=?, thesis=?,
                stop_profit_pct=?, stop_loss_pct=?, updated_at=datetime('now', 'localtime')
            WHERE id=?
            """,
            (
                clean_name,
                category if category is not None else row["category"],
                sector.strip() if sector is not None else row["sector"],
                clean_sub,
                market if market is not None else row["market"],
                unit_label if unit_label is not None else row["unit_label"],
                round(float(shares), 6) if shares is not None else row["shares"],
                round(float(avg_cost), 6) if avg_cost is not None else row["avg_cost"],
                new_price,
                new_prev,
                new_official_pct,
                price_ts,
                thesis.strip() if thesis is not None else row["thesis"],
                stop_profit_pct if stop_profit_pct is not None else row["stop_profit_pct"],
                stop_loss_pct if stop_loss_pct is not None else row["stop_loss_pct"],
                holding_id,
            ),
        )
        return dict(conn.execute("SELECT * FROM holdings WHERE id = ?", (holding_id,)).fetchone())


def delete_holding(holding_id: int, force: bool = False) -> None:
    with get_conn() as conn:
        h = conn.execute("SELECT * FROM holdings WHERE id = ?", (holding_id,)).fetchone()
        if not h:
            raise ValueError("持仓标的不存在")
        if not force:
            if float(h["shares"] or 0.0) > 1e-6:
                raise ValueError("该标的仍有持仓份额，请先卖出清仓或删除对应买入流水后再删除")
            t_cnt = conn.execute("SELECT COUNT(*) FROM transactions WHERE holding_id = ?", (holding_id,)).fetchone()[0]
            if t_cnt > 0:
                raise ValueError("该标的关联了历史交易流水，直接删除会破坏账本与本金核对；请先在流水页清理相关记录")
        conn.execute("DELETE FROM dca_plans WHERE holding_id = ?", (holding_id,))
        conn.execute("UPDATE transactions SET holding_id = NULL WHERE holding_id = ?", (holding_id,))
        conn.execute("DELETE FROM holdings WHERE id = ?", (holding_id,))


def _tx_cash_delta(action: str, amount: float, fee: float, as_new_principal: int) -> float:
    amt = float(amount or 0.0)
    f = float(fee or 0.0)
    if action in ("deposit", "dividend", "interest"):
        return amt
    if action == "withdraw":
        return -amt
    if action == "buy":
        return 0.0 if int(as_new_principal or 0) == 1 else -(amt + f)
    if action == "sell":
        return max(0.0, amt - f)
    return 0.0


def _dry_replay_holding_shares(conn: sqlite3.Connection, holding_id: int) -> float:
    rows = conn.execute(
        """
        SELECT action, shares
        FROM transactions
        WHERE holding_id = ? AND action IN ('buy', 'sell')
        ORDER BY trade_date ASC, id ASC
        """,
        (holding_id,),
    ).fetchall()
    sh = 0.0
    for r in rows:
        tx_sh = float(r["shares"] or 0.0)
        if r["action"] == "buy":
            sh += tx_sh
        elif r["action"] == "sell":
            sh = max(0.0, sh - min(sh, tx_sh))
    return round(sh, 6)


def _detect_opening_balance(conn: sqlite3.Connection, holding_id: int, cur_shares: float, cur_avg: float) -> Tuple[float, float]:
    """Preserve any unrecorded manual opening shares if current shares exceed tx replay."""
    replayed = _dry_replay_holding_shares(conn, holding_id)
    if cur_shares > replayed + 1e-4:
        return round(cur_shares - replayed, 6), float(cur_avg or 0.0)
    return 0.0, 0.0


def _replay_holding_txs(
    conn: sqlite3.Connection,
    holding_id: int,
    opening_shares: float = 0.0,
    opening_avg: float = 0.0,
    validate_no_oversell: bool = True,
) -> Tuple[float, float]:
    """Chronologically replay buy/sell txs for a holding to keep shares, avg_cost, and realized_pnl exact."""
    rows = conn.execute(
        """
        SELECT id, trade_date, action, amount, shares, price, fee, realized_pnl
        FROM transactions
        WHERE holding_id = ? AND action IN ('buy', 'sell')
        ORDER BY trade_date ASC, id ASC
        """,
        (holding_id,),
    ).fetchall()
    sh = float(opening_shares or 0.0)
    avg = float(opening_avg or 0.0) if sh > 1e-6 else 0.0
    for r in rows:
        act = r["action"]
        amt = float(r["amount"] or 0.0)
        tx_sh = float(r["shares"] or 0.0)
        fee = float(r["fee"] or 0.0)
        if act == "buy":
            total_cost = sh * avg + amt + fee
            sh += tx_sh
            avg = (total_cost / sh) if sh > 1e-6 else 0.0
        elif act == "sell":
            if validate_no_oversell and (sh <= 1e-6 or tx_sh > sh + 1e-4):
                raise ValueError(
                    f"{r['trade_date']} 卖出份额({tx_sh:.4f})超过当时可用持仓({sh:.4f})，请检查交易日期或份额"
                )
            sell_sh = min(sh, tx_sh)
            new_realized = round((amt - fee) - (sell_sh * avg), 2)
            if abs(new_realized - float(r["realized_pnl"] or 0.0)) > 0.005:
                conn.execute("UPDATE transactions SET realized_pnl=? WHERE id=?", (new_realized, r["id"]))
            sh = max(0.0, sh - sell_sh)
            avg = avg if sh > 1e-6 else 0.0

    new_sh = round(sh, 6)
    new_avg = round(avg, 6) if new_sh > 1e-6 else 0.0
    conn.execute(
        """
        UPDATE holdings
        SET shares=?, avg_cost=?, updated_at=datetime('now', 'localtime')
        WHERE id=?
        """,
        (new_sh, new_avg, holding_id),
    )
    return new_sh, new_avg


def _validate_amount_shares_price(action: str, amount: float, shares: float, price: float) -> None:
    if shares > 0 and price > 0:
        expected = shares * price
        if abs(amount - expected) > max(1.0, expected * 0.15):
            label = "卖出" if action == "sell" else "买入"
            raise ValueError(
                f"{label}金额(¥{amount:.2f})与 份额×单价(¥{expected:.2f})差异超过 15%，请核对金额、份额与单价"
            )


def delete_account(account_id: int) -> None:
    with get_conn() as conn:
        h_cnt = conn.execute("SELECT COUNT(*) FROM holdings WHERE account_id = ?", (account_id,)).fetchone()[0]
        if h_cnt > 0:
            raise ValueError("该账户下仍有持仓标的，请先清空或转移持仓后再删除账户")
        t_cnt = conn.execute("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (account_id,)).fetchone()[0]
        if t_cnt > 0:
            raise ValueError("该账户存在历史交易流水，建议修改名称/清零余额而不是直接删除")
        conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))


def edit_transaction(
    tx_id: int,
    trade_date: Optional[str] = None,
    amount: Optional[float] = None,
    shares: Optional[float] = None,
    price: Optional[float] = None,
    fee: Optional[float] = None,
    as_new_principal: Optional[bool] = None,
    reason: Optional[str] = None,
    emotion: Optional[str] = None,
    lesson: Optional[str] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not row:
            raise ValueError("交易记录不存在")
        act = row["action"]
        new_date = trade_date if trade_date is not None else row["trade_date"]
        new_amount = round(float(amount), 2) if amount is not None else float(row["amount"])
        if new_amount <= 0:
            raise ValueError("交易金额必须大于 0")
        new_price = round(float(price), 6) if price is not None else float(row["price"])
        new_fee = round(float(fee), 2) if fee is not None else float(row["fee"])
        new_as_new = (1 if as_new_principal else 0) if as_new_principal is not None else int(row["as_new_principal"])

        if shares is not None:
            new_shares = round(float(shares), 6)
        elif act in ("buy", "sell") and (amount is not None or price is not None) and new_price > 0:
            new_shares = round(new_amount / new_price, 6)
        else:
            new_shares = float(row["shares"])

        if act in ("buy", "sell"):
            if new_shares <= 0 or new_price <= 0:
                raise ValueError("买入/卖出流水的份额与单价必须大于 0")
            _validate_amount_shares_price(act, new_amount, new_shares, new_price)

        opening_sh, opening_avg = 0.0, 0.0
        hid = row["holding_id"]
        if hid and act in ("buy", "sell"):
            h = conn.execute("SELECT shares, avg_cost FROM holdings WHERE id = ?", (hid,)).fetchone()
            if h:
                opening_sh, opening_avg = _detect_opening_balance(conn, hid, float(h["shares"]), float(h["avg_cost"]))

        new_realized = float(row["realized_pnl"] or 0.0)
        if act in ("dividend", "interest"):
            new_realized = new_amount

        conn.execute(
            """
            UPDATE transactions
            SET trade_date=?, amount=?, shares=?, price=?, fee=?, as_new_principal=?,
                realized_pnl=?, reason=?, emotion=?, lesson=?
            WHERE id=?
            """,
            (
                new_date,
                new_amount,
                new_shares,
                new_price,
                new_fee,
                new_as_new,
                round(new_realized, 2),
                reason.strip() if reason is not None else row["reason"],
                emotion if emotion is not None else row["emotion"],
                lesson.strip() if lesson is not None else row["lesson"],
                tx_id,
            ),
        )

        # Reconcile account cash delta
        acc = conn.execute("SELECT cash_balance FROM accounts WHERE id = ?", (row["account_id"],)).fetchone()
        if acc:
            old_delta = _tx_cash_delta(act, float(row["amount"]), float(row["fee"]), int(row["as_new_principal"]))
            new_delta = _tx_cash_delta(act, new_amount, new_fee, new_as_new)
            cash = max(0.0, float(acc["cash_balance"]) + (new_delta - old_delta))
            conn.execute("UPDATE accounts SET cash_balance=? WHERE id=?", (round(cash, 2), row["account_id"]))

        # Chronologically replay holding shares, avg_cost, and realized_pnl
        if hid and act in ("buy", "sell"):
            _replay_holding_txs(conn, hid, opening_sh, opening_avg, validate_no_oversell=True)

        return dict(conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone())


def delete_transaction(tx_id: int, rollback_position: bool = True) -> Dict[str, Any]:
    """Delete a transaction and optionally reverse its impact on holding shares, avg_cost, & account cash."""
    with get_conn() as conn:
        tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not tx:
            raise ValueError("交易记录不存在")
        d = dict(tx)
        opening_sh, opening_avg = 0.0, 0.0
        hid = d["holding_id"]
        if rollback_position and hid and d["action"] in ("buy", "sell"):
            h = conn.execute("SELECT shares, avg_cost FROM holdings WHERE id = ?", (hid,)).fetchone()
            if h:
                opening_sh, opening_avg = _detect_opening_balance(conn, hid, float(h["shares"]), float(h["avg_cost"]))

        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))

        if rollback_position:
            acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (d["account_id"],)).fetchone()
            if acc:
                old_delta = _tx_cash_delta(d["action"], float(d["amount"]), float(d["fee"]), int(d["as_new_principal"]))
                cash = max(0.0, float(acc["cash_balance"]) - old_delta)
                conn.execute("UPDATE accounts SET cash_balance=? WHERE id=?", (round(cash, 2), d["account_id"]))
            if hid and d["action"] in ("buy", "sell"):
                h = conn.execute("SELECT id FROM holdings WHERE id = ?", (hid,)).fetchone()
                if h:
                    _replay_holding_txs(conn, hid, opening_sh, opening_avg, validate_no_oversell=True)
        return d


def update_dca_plan(
    plan_id: int,
    frequency: Optional[str] = None,
    day_of_period: Optional[int] = None,
    amount: Optional[float] = None,
    active: Optional[bool] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dca_plans WHERE id = ?", (plan_id,)).fetchone()
        if not row:
            raise ValueError("定投计划不存在")
        conn.execute(
            "UPDATE dca_plans SET frequency=?, day_of_period=?, amount=?, active=?, note=? WHERE id=?",
            (
                frequency if frequency is not None else row["frequency"],
                int(day_of_period) if day_of_period is not None else row["day_of_period"],
                round(float(amount), 2) if amount is not None else row["amount"],
                (1 if active else 0) if active is not None else row["active"],
                note.strip() if note is not None else row["note"],
                plan_id,
            ),
        )
        return dict(conn.execute("SELECT * FROM dca_plans WHERE id = ?", (plan_id,)).fetchone())


def update_draft(draft_id: int, patch: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {
        "trade_date", "account_name", "holding_code", "holding_name", "category",
        "sector", "market", "unit_label", "action", "amount", "shares", "price",
        "fee", "as_new_principal", "reason", "emotion", "raw_note",
    }
    updates = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if "name" in updates:
        updates["name"] = clean_asset_name(str(updates["name"]), str(updates.get("code") or ""))
    with get_conn() as conn:
        if updates:
            set_clause = ", ".join(f"{k}=?" for k in updates.keys())
            conn.execute(f"UPDATE tx_drafts SET {set_clause} WHERE id=?", list(updates.values()) + [draft_id])
        row = conn.execute("SELECT * FROM tx_drafts WHERE id = ?", (draft_id,)).fetchone()
        if not row:
            raise ValueError("草稿不存在")
        return dict(row)


def delete_knowledge_card(card_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM knowledge_cards WHERE id = ?", (card_id,))


def create_db_backup(tag: str = "auto") -> Dict[str, Any]:
    """Create a timestamped SQLite backup before Xiaodou AI batch edits."""
    ensure_data_dir()
    backup_dir = DATA_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    safe_tag = "".join(ch for ch in tag if ch.isalnum() or ch in ("-", "_"))[:24] or "auto"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = backup_dir / f"wealth_{ts}_{safe_tag}.db"
    if DB_PATH.exists():
        # Flush WAL cleanly via sqlite3 backup API
        src_conn = sqlite3.connect(str(DB_PATH))
        dst_conn = sqlite3.connect(str(dst))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()
    return {"backup_file": dst.name, "path": str(dst), "created_at": ts}


def list_db_backups() -> List[Dict[str, Any]]:
    backup_dir = DATA_DIR / "backups"
    if not backup_dir.exists():
        return []
    files = sorted(backup_dir.glob("wealth_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "backup_file": p.name,
            "size_kb": round(p.stat().st_size / 1024.0, 1),
            "modified_at": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for p in files[:30]
    ]


def restore_db_backup(backup_file: str) -> Dict[str, Any]:
    backup_dir = DATA_DIR / "backups"
    src = (backup_dir / Path(backup_file).name).resolve()
    if not src.exists() or src.parent != backup_dir.resolve():
        raise ValueError(f"备份文件不存在: {backup_file}")
    # Keep a safety snapshot before restoring
    create_db_backup("pre_restore")
    shutil.copy2(str(src), str(DB_PATH))
    for suffix in ("-wal", "-shm"):
        extra = Path(str(DB_PATH) + suffix)
        if extra.exists():
            extra.unlink()
    return {"restored_from": src.name, "ok": True}


# ---------- Transactions ----------
def record_transaction(
    trade_date: str,
    account_id: int,
    action: str,
    amount: float,
    holding_id: Optional[int] = None,
    shares: float = 0.0,
    price: float = 0.0,
    fee: float = 0.0,
    as_new_principal: bool = False,
    reason: str = "",
    emotion: str = "",
    lesson: str = "",
    import_source: str = "manual",
) -> Dict[str, Any]:
    valid_actions = {"deposit", "withdraw", "buy", "sell", "dividend", "interest"}
    if action not in valid_actions:
        raise ValueError(f"不支持的交易类型: {action}")
    if amount <= 0:
        raise ValueError("交易金额必须大于 0")

    with get_conn() as conn:
        acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if not acc:
            raise ValueError("所选资金账户不存在")

        realized_pnl = 0.0
        new_cash = float(acc["cash_balance"])
        effective_new_principal = 0
        opening_sh, opening_avg = 0.0, 0.0

        if action == "deposit":
            new_cash += amount
            effective_new_principal = 1
        elif action == "withdraw":
            new_cash = max(0.0, new_cash - amount)
            effective_new_principal = 1
        elif action in ("dividend", "interest"):
            new_cash += amount
            realized_pnl = amount
        elif action == "buy":
            if not holding_id:
                raise ValueError("买入交易必须选择或创建基金/标的")
            h = conn.execute("SELECT * FROM holdings WHERE id = ?", (holding_id,)).fetchone()
            if not h:
                raise ValueError("持仓标的不存在")
            both_supplied = shares > 0 and price > 0
            if shares <= 0 and price > 0:
                shares = amount / price
            elif price <= 0 and shares > 0:
                price = amount / shares
            if shares <= 0 or price <= 0:
                raise ValueError("买入时份额(或克数)与单价必须大于 0")
            if both_supplied:
                _validate_amount_shares_price("buy", amount, shares, price)

            opening_sh, opening_avg = _detect_opening_balance(conn, holding_id, float(h["shares"]), float(h["avg_cost"]))
            new_cur_price = float(h["current_price"]) if float(h["current_price"]) > 0 else price
            new_prev_price = float(h["prev_price"]) if float(h["prev_price"]) > 0 else new_cur_price
            conn.execute(
                "UPDATE holdings SET current_price=?, prev_price=? WHERE id=?",
                (new_cur_price, new_prev_price, holding_id),
            )
            if as_new_principal:
                effective_new_principal = 1
            else:
                new_cash = max(0.0, new_cash - (amount + fee))
        elif action == "sell":
            if not holding_id:
                raise ValueError("卖出交易必须选择持仓标的")
            h = conn.execute("SELECT * FROM holdings WHERE id = ?", (holding_id,)).fetchone()
            if not h:
                raise ValueError("持仓标的不存在")
            old_shares = float(h["shares"])
            if old_shares <= 1e-6:
                raise ValueError("当前持仓份额为 0，无法卖出")
            both_supplied = shares > 0 and price > 0
            if shares <= 0 and price > 0:
                shares = amount / price
            elif price <= 0 and shares > 0:
                price = amount / shares
            if shares <= 0 or price <= 0:
                raise ValueError("卖出时份额与成交单价必须有效")
            if both_supplied:
                _validate_amount_shares_price("sell", amount, shares, price)

            opening_sh, opening_avg = _detect_opening_balance(conn, holding_id, old_shares, float(h["avg_cost"]))
            new_cash += max(0.0, amount - fee)

        conn.execute("UPDATE accounts SET cash_balance=? WHERE id=?", (round(new_cash, 2), account_id))
        cur = conn.execute(
            """
            INSERT INTO transactions(
                trade_date, holding_id, account_id, action, amount, shares, price,
                fee, as_new_principal, realized_pnl, reason, emotion, lesson, import_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade_date,
                holding_id,
                account_id,
                action,
                round(amount, 2),
                round(shares, 6),
                round(price, 6),
                round(fee, 2),
                effective_new_principal,
                round(realized_pnl, 2),
                reason.strip(),
                (emotion or "").strip(),
                lesson.strip(),
                (import_source or "manual").strip(),
            ),
        )
        tx_id = cur.lastrowid
        if holding_id and action in ("buy", "sell"):
            _replay_holding_txs(conn, holding_id, opening_sh, opening_avg, validate_no_oversell=True)
        return dict(conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone())


def update_transaction_lesson(tx_id: int, lesson: str, reason: Optional[str] = None, emotion: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not row:
            raise ValueError("交易记录不存在")
        conn.execute(
            "UPDATE transactions SET lesson=?, reason=?, emotion=? WHERE id=?",
            (
                lesson.strip(),
                reason.strip() if reason is not None else row["reason"],
                emotion if emotion is not None else row["emotion"],
                tx_id,
            ),
        )
        return dict(conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone())


def list_transactions(limit: int = 100) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT t.*, a.name AS account_name,
                   COALESCE(h.name, '') AS holding_name,
                   COALESCE(h.code, '') AS holding_code,
                   COALESCE(h.sector, '') AS holding_sector
            FROM transactions t
            JOIN accounts a ON a.id = t.account_id
            LEFT JOIN holdings h ON h.id = t.holding_id
            ORDER BY t.trade_date DESC, t.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


# ---------- DCA Plans ----------
def _is_dca_due(plan: Dict[str, Any], today_obj: date) -> bool:
    if not plan["active"]:
        return False
    last_str = plan.get("last_executed_date") or ""
    last_d = None
    if last_str:
        try:
            last_d = date.fromisoformat(last_str)
        except ValueError:
            last_d = None
    if plan["frequency"] == "monthly":
        if last_d and last_d.year == today_obj.year and last_d.month == today_obj.month:
            return False
        return today_obj.day >= min(28, int(plan["day_of_period"]))
    # weekly: day_of_period is 1..7 (Mon..Sun)
    week_start = today_obj - timedelta(days=today_obj.weekday())
    if last_d and last_d >= week_start:
        return False
    return today_obj.isoweekday() >= int(plan["day_of_period"])


def list_dca_plans() -> List[Dict[str, Any]]:
    today_obj = date.today()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.*, h.name AS holding_name, h.code AS holding_code, h.current_price AS holding_price,
                   h.sector AS holding_sector, a.name AS account_name
            FROM dca_plans p
            JOIN holdings h ON h.id = p.holding_id
            JOIN accounts a ON a.id = p.account_id
            ORDER BY p.active DESC, p.id ASC
            """
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["is_due"] = _is_dca_due(d, today_obj)
            out.append(d)
        return out


def create_dca_plan(holding_id: int, account_id: int, frequency: str, day_of_period: int, amount: float, note: str = "") -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO dca_plans(holding_id, account_id, frequency, day_of_period, amount, note)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (holding_id, account_id, frequency, int(day_of_period), round(amount, 2), note.strip()),
        )
        return dict(conn.execute("SELECT * FROM dca_plans WHERE id = ?", (cur.lastrowid,)).fetchone())


def toggle_dca_plan(plan_id: int, active: bool) -> Dict[str, Any]:
    with get_conn() as conn:
        conn.execute("UPDATE dca_plans SET active=? WHERE id=?", (1 if active else 0, plan_id))
        row = conn.execute("SELECT * FROM dca_plans WHERE id = ?", (plan_id,)).fetchone()
        if not row:
            raise ValueError("定投计划不存在")
        return dict(row)


def delete_dca_plan(plan_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM dca_plans WHERE id = ?", (plan_id,))


def execute_dca_plan(plan_id: int, amount_override: Optional[float] = None, price_override: Optional[float] = None, as_new_principal: bool = True) -> Dict[str, Any]:
    with get_conn() as conn:
        plan = conn.execute(
            """
            SELECT p.*, h.current_price AS holding_price, h.name AS holding_name
            FROM dca_plans p
            JOIN holdings h ON h.id = p.holding_id
            WHERE p.id = ?
            """,
            (plan_id,),
        ).fetchone()
        if not plan:
            raise ValueError("定投计划不存在")
        amt = float(amount_override) if amount_override and amount_override > 0 else float(plan["amount"])
        prc = float(price_override) if price_override and price_override > 0 else float(plan["holding_price"])
        if prc <= 0:
            raise ValueError("当前标的净值为 0，请先刷新行情或手动输入成交价")
    tx = record_transaction(
        trade_date=date.today().isoformat(),
        account_id=int(plan["account_id"]),
        action="buy",
        amount=amt,
        holding_id=int(plan["holding_id"]),
        price=prc,
        as_new_principal=as_new_principal,
        reason=f"按计划执行定投：{plan['note'] or plan['holding_name']}",
        emotion="dca",
    )
    with get_conn() as conn:
        conn.execute("UPDATE dca_plans SET last_executed_date=? WHERE id=?", (date.today().isoformat(), plan_id))
    return tx


# ---------- Watchlist & Sector Research ----------
def list_watchlist() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM watchlist ORDER BY status ASC, id DESC").fetchall()
        items = []
        for r in rows:
            d = dict(r)
            # Calculate simulated paper return if active
            if d["sim_enabled"] and d["sim_entry_price"] > 0 and d["current_price"] > 0:
                sim_pct = (d["current_price"] - d["sim_entry_price"]) / d["sim_entry_price"] * 100.0
                sim_pnl = d["sim_amount"] * sim_pct / 100.0
                d["sim_pnl_pct"] = round(sim_pct, 2)
                d["sim_pnl_amount"] = round(sim_pnl, 2)
            else:
                d["sim_pnl_pct"] = None
                d["sim_pnl_amount"] = None
            d["hit_target"] = bool(
                d["target_entry_price"]
                and d["current_price"] > 0
                and d["current_price"] <= float(d["target_entry_price"])
            )
            items.append(d)
        return items


def create_watchlist_item(data: Dict[str, Any]) -> Dict[str, Any]:
    clean_code = (data.get("code") or "").strip().upper()
    clean_name = clean_asset_name(data["name"], clean_code)
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO watchlist(
                sector, code, name, category, market, cycle_type, plain_intro,
                key_indicators, main_risks, suggested_max_pct, current_price,
                target_entry_price, planned_budget, step_card_done
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["sector"].strip(),
                clean_code,
                clean_name,
                data.get("category") or "sector_theme",
                data.get("market") or "cn_fund",
                data.get("cycle_type") or "成长景气",
                (data.get("plain_intro") or "").strip(),
                (data.get("key_indicators") or "").strip(),
                (data.get("main_risks") or "").strip(),
                float(data.get("suggested_max_pct") or 10.0),
                float(data.get("current_price") or 0.0),
                data.get("target_entry_price"),
                float(data.get("planned_budget") or 2000.0),
                1 if (data.get("plain_intro") or "").strip() else 0,
            ),
        )
        return dict(conn.execute("SELECT * FROM watchlist WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_watchlist_item(item_id: int, patch: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {
        "sector", "code", "name", "category", "market", "cycle_type",
        "plain_intro", "key_indicators", "main_risks", "suggested_max_pct",
        "current_price", "year_return_pct", "year_max_drawdown_pct", "year_percentile",
        "volatility_level", "stats_updated_at", "target_entry_price", "planned_budget",
        "sim_enabled", "sim_start_date", "sim_entry_price", "sim_amount",
        "step_card_done", "step_risk_checked", "step_checklist_done", "status",
    }
    updates = {k: v for k, v in patch.items() if k in allowed and v is not None}
    if "name" in updates:
        updates["name"] = clean_asset_name(str(updates["name"]), str(updates.get("code") or ""))
    if not updates:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM watchlist WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise ValueError("观察池条目不存在")
            return dict(row)

    set_clause = ", ".join(f"{k}=?" for k in updates.keys())
    vals = list(updates.values()) + [item_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE watchlist SET {set_clause}, updated_at=datetime('now', 'localtime') WHERE id=?", vals)
        row = conn.execute("SELECT * FROM watchlist WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise ValueError("观察池条目不存在")
        return dict(row)


def delete_watchlist_item(item_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM watchlist WHERE id = ?", (item_id,))


# ---------- AI Transaction Drafts ----------
def list_drafts(status: Optional[str] = "pending") -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM tx_drafts WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tx_drafts ORDER BY id DESC LIMIT 100").fetchall()
        return [dict(r) for r in rows]


def create_draft(d: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO tx_drafts(
                source, trade_date, account_name, holding_code, holding_name, category,
                sector, market, unit_label, action, amount, shares, price, fee,
                as_new_principal, reason, emotion, raw_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                d.get("source") or "小豆AI解析",
                d.get("trade_date") or date.today().isoformat(),
                d.get("account_name") or "支付宝/天天基金",
                (d.get("holding_code") or "").strip().upper(),
                (d.get("holding_name") or "").strip(),
                d.get("category") or "broad_index",
                d.get("sector") or "宽基大盘",
                d.get("market") or "cn_fund",
                d.get("unit_label") or "份",
                d.get("action") or "buy",
                float(d["amount"]),
                float(d.get("shares") or 0.0),
                float(d.get("price") or 0.0),
                float(d.get("fee") or 0.0),
                1 if d.get("as_new_principal", True) else 0,
                (d.get("reason") or "").strip(),
                (d.get("emotion") or "").strip(),
                (d.get("raw_note") or "").strip(),
            ),
        )
        return dict(conn.execute("SELECT * FROM tx_drafts WHERE id = ?", (cur.lastrowid,)).fetchone())


def approve_draft(draft_id: int, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tx_drafts WHERE id = ?", (draft_id,)).fetchone()
        if not row:
            raise ValueError("草稿不存在")
        if row["status"] != "pending":
            raise ValueError("该草稿已处理")
        d = dict(row)
    if overrides:
        amt_changed = overrides.get("amount") is not None and abs(float(overrides["amount"]) - float(d["amount"] or 0)) > 1e-6
        price_changed = overrides.get("price") is not None and abs(float(overrides["price"]) - float(d["price"] or 0)) > 1e-6
        has_shares_override = overrides.get("shares") is not None and float(overrides["shares"]) > 0
        for k, v in overrides.items():
            if v is not None:
                d[k] = v
        # If user adjusted amount/price in the confirm modal without overriding shares, recalculate shares cleanly
        if (amt_changed or price_changed) and not has_shares_override and float(d.get("price") or 0) > 0:
            d["shares"] = 0.0

    acc_id = get_or_create_account_by_name(d["account_name"])
    holding_id = None
    if d["action"] in ("buy", "sell"):
        code = (d["holding_code"] or d["holding_name"]).strip().upper()
        if not code:
            raise ValueError("买入/卖出草稿必须填写标的代码或名称")
        if d["action"] == "sell":
            with get_conn() as conn:
                existing_h = conn.execute(
                    "SELECT id FROM holdings WHERE account_id = ? AND code = ?",
                    (acc_id, code),
                ).fetchone()
            if not existing_h:
                raise ValueError(f"该账户下未找到可卖出的持仓标的: {code}")
            holding_id = int(existing_h["id"])
        else:
            h = create_or_get_holding(
                code=code,
                name=d["holding_name"] or code,
                category=d["category"],
                sector=d["sector"],
                market=d["market"],
                account_id=acc_id,
                unit_label=d["unit_label"],
                current_price=float(d["price"] or 0.0),
                thesis="",
            )
            holding_id = h["id"]

    tx = record_transaction(
        trade_date=d["trade_date"],
        account_id=acc_id,
        action=d["action"],
        amount=float(d["amount"]),
        holding_id=holding_id,
        shares=float(d["shares"] or 0.0),
        price=float(d["price"] or 0.0),
        fee=float(d["fee"] or 0.0),
        as_new_principal=bool(d["as_new_principal"]),
        reason=(d["reason"] or "").strip(),
        emotion=(d.get("emotion") or "").strip(),
        import_source=(d["source"] or "ocr_import").strip(),
    )
    with get_conn() as conn:
        conn.execute("UPDATE tx_drafts SET status='approved' WHERE id=?", (draft_id,))
    return tx


def reject_draft(draft_id: int) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE tx_drafts SET status='rejected' WHERE id=?", (draft_id,))


# ---------- Knowledge Academy ----------
def list_knowledge_cards(level: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        if level:
            rows = conn.execute(
                "SELECT * FROM knowledge_cards WHERE level = ? ORDER BY source DESC, id ASC",
                (level,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM knowledge_cards ORDER BY CASE WHEN source='xiaodou_ai' THEN 0 ELSE 1 END, level ASC, id ASC"
            ).fetchall()
        all_rows = conn.execute("SELECT status, level, source FROM knowledge_cards").fetchall()

    cards = [dict(r) for r in rows]
    total = len(all_rows)
    mastered = sum(1 for r in all_rows if r["status"] == "mastered")
    ai_pushed = sum(1 for r in all_rows if r["source"] == "xiaodou_ai")
    # Pick "today's lesson": first unread AI card or first unread built-in card
    today_card = next((c for c in cards if c["status"] != "mastered"), cards[0] if cards else None)
    return {
        "cards": cards,
        "today_card": today_card,
        "stats": {
            "total": total,
            "mastered": mastered,
            "ai_pushed": ai_pushed,
            "progress_pct": round((mastered / total * 100.0), 1) if total > 0 else 0.0,
        },
    }


def create_knowledge_card(data: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO knowledge_cards(
                slug, level, topic, title, summary, actionable_tip, quiz_question, source, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'unread')
            """,
            (
                data.get("slug"),
                data.get("level") or "L2",
                data.get("topic") or "小豆定制技巧",
                data["title"].strip(),
                data["summary"].strip(),
                (data.get("actionable_tip") or "").strip(),
                (data.get("quiz_question") or "").strip(),
                data.get("source") or "xiaodou_ai",
            ),
        )
        return dict(conn.execute("SELECT * FROM knowledge_cards WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_knowledge_card(card_id: int, status: Optional[str] = None, user_note: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM knowledge_cards WHERE id = ?", (card_id,)).fetchone()
        if not row:
            raise ValueError("知识卡片不存在")
        new_status = status if status in ("unread", "learning", "mastered") else row["status"]
        new_note = user_note.strip() if user_note is not None else row["user_note"]
        mastered_at = datetime.now().strftime("%Y-%m-%d %H:%M") if new_status == "mastered" else row["mastered_at"]
        conn.execute(
            "UPDATE knowledge_cards SET status=?, user_note=?, mastered_at=? WHERE id=?",
            (new_status, new_note, mastered_at, card_id),
        )
        return dict(conn.execute("SELECT * FROM knowledge_cards WHERE id = ?", (card_id,)).fetchone())


# ---------- Allocation Targets & Logs ----------
def list_allocation_targets() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM allocation_targets ORDER BY target_pct DESC, category ASC").fetchall()
        return [dict(r) for r in rows]


def save_allocation_targets(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        for item in items:
            conn.execute(
                "UPDATE allocation_targets SET target_pct=?, max_pct=? WHERE category=?",
                (float(item["target_pct"]), float(item["max_pct"]), item["category"]),
            )
    return list_allocation_targets()


def list_learning_logs(limit: int = 50) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM learning_logs ORDER BY log_date DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def create_learning_log(log_date: str, title: str, content: str, tags: str, stage: str) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO learning_logs(log_date, title, content, tags, stage) VALUES (?, ?, ?, ?, ?)",
            (log_date, title.strip(), content.strip(), tags.strip(), stage.strip()),
        )
        return dict(conn.execute("SELECT * FROM learning_logs WHERE id = ?", (cur.lastrowid,)).fetchone())


def clear_all_portfolio_data() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            DELETE FROM dca_plans;
            DELETE FROM transactions;
            DELETE FROM tx_drafts;
            DELETE FROM watchlist;
            DELETE FROM holdings;
            DELETE FROM daily_snapshots;
            DELETE FROM learning_logs;
            DELETE FROM accounts;
            """
        )
        conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
            ("默认资金账户", "cash_fixed", 0.0, "初始默认账户"),
        )


def load_demo_data() -> None:
    """Populate realistic Chinese fund-only learning portfolio + watchlist + DCA + AI draft demo."""
    clear_all_portfolio_data()
    today = date.today()
    with get_conn() as conn:
        conn.execute("DELETE FROM accounts")
        acc_bank = conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
            ("招商银行(现金与积存金)", "cash_fixed", 3800.0, "备用金、定期与积存金"),
        ).lastrowid
        acc_fund = conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
            ("支付宝/天天基金", "fund", 1100.0, "纯债、宽基联接与行业基金"),
        ).lastrowid
        acc_etf = conn.execute(
            "INSERT INTO accounts(name, account_type, cash_balance, note) VALUES (?, ?, ?, ?)",
            ("东方财富(ETF专户)", "etf", 650.0, "低费率场内宽基与行业ETF"),
        ).lastrowid

        h_bond = conn.execute(
            """
            INSERT INTO holdings(code, name, category, sector, market, unit_label, account_id, shares, avg_cost, current_price, prev_price, price_updated_at, thesis, stop_profit_pct, stop_loss_pct)
            VALUES ('000171', '易方达裕丰回报债券', 'cash_fixed', '现金固收', 'cn_fund', '份', ?, 4600, 1.6520, 1.7140, 1.7115, ?, '固收底座，控制组合整体回撤', 10, 4)
            """,
            (acc_fund, today.isoformat()),
        ).lastrowid
        h_hs300 = conn.execute(
            """
            INSERT INTO holdings(code, name, category, sector, market, unit_label, account_id, shares, avg_cost, current_price, prev_price, price_updated_at, thesis, stop_profit_pct, stop_loss_pct)
            VALUES ('510300', '沪深300ETF', 'broad_index', '宽基大盘', 'cn_etf', '份', ?, 1400, 3.7900, 4.0180, 3.9920, ?, '核心宽基月度定投，不猜短期涨跌', 25, 12)
            """,
            (acc_etf, today.isoformat()),
        ).lastrowid
        h_div = conn.execute(
            """
            INSERT INTO holdings(code, name, category, sector, market, unit_label, account_id, shares, avg_cost, current_price, prev_price, price_updated_at, thesis, stop_profit_pct, stop_loss_pct)
            VALUES ('512890', '红利低波ETF', 'broad_index', '红利低波', 'cn_etf', '份', ?, 2200, 1.0620, 1.1260, 1.1210, ?, '高股息防守仓位，与弹性板块互补', 20, 10)
            """,
            (acc_etf, today.isoformat()),
        ).lastrowid
        h_gold = conn.execute(
            """
            INSERT INTO holdings(code, name, category, sector, market, unit_label, account_id, shares, avg_cost, current_price, prev_price, price_updated_at, thesis, stop_profit_pct, stop_loss_pct)
            VALUES ('GOLD_ACC', '招行积存金', 'gold', '黄金贵金属', 'manual', '克', ?, 4.5, 588.0, 622.5, 620.0, ?, '按克小额积存，对冲权益波动与通胀', 20, 10)
            """,
            (acc_bank, today.isoformat()),
        ).lastrowid

        demo_txs = [
            ((today - timedelta(days=92)).isoformat(), None, acc_bank, "deposit", 5550, 0, 0, 0, 1, 0, "准备第一阶段学习资金，先建稳健底座", "calm", "从小资金开始确实心态更稳"),
            ((today - timedelta(days=88)).isoformat(), h_bond, acc_fund, "buy", 4956, 3000, 1.652, 0, 1, 0, "先用纯债/固收+打底", "calm", "回撤极小，很安心"),
            ((today - timedelta(days=70)).isoformat(), h_hs300, acc_etf, "buy", 2220, 600, 3.70, 1.0, 1, 0, "开启第一笔宽基定投", "dca", "机械定投减少盯盘焦虑"),
            ((today - timedelta(days=52)).isoformat(), h_gold, acc_bank, "buy", 2646, 4.5, 588.0, 0, 1, 0, "按克配置黄金积存金约 10%", "calm", "股跌金涨时组合平滑很多"),
            ((today - timedelta(days=40)).isoformat(), h_hs300, acc_etf, "buy", 3086, 800, 3.8575, 1.5, 1, 0, "看到连续拉升怕踏空临时多加了一笔", "fomo", "复盘：确实买在短期高点，以后严守定投节奏"),
            ((today - timedelta(days=28)).isoformat(), h_bond, acc_fund, "buy", 2643.2, 1600, 1.652, 0, 1, 0, "发工资按增量再平衡补固收", "dca", "用新钱调仓完全不交卖出费"),
            ((today - timedelta(days=14)).isoformat(), h_div, acc_etf, "buy", 2336.4, 2200, 1.062, 1.0, 1, 0, "配置红利低波平衡风格", "calm", "搭配沪深300攻守平衡"),
            ((today - timedelta(days=5)).isoformat(), h_div, acc_etf, "dividend", 52.8, 0, 0, 0, 0, 52.8, "红利低波分红到账", "calm", "第一笔真实分红，强化长期复利信心"),
        ]
        conn.executemany(
            """
            INSERT INTO transactions(
                trade_date, holding_id, account_id, action, amount, shares, price,
                fee, as_new_principal, realized_pnl, reason, emotion, lesson
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            demo_txs,
        )

        # DCA Plans (one due right now to demonstrate 1-click DCA!)
        conn.execute(
            """
            INSERT INTO dca_plans(holding_id, account_id, frequency, day_of_period, amount, active, last_executed_date, note)
            VALUES (?, ?, 'monthly', 1, 1000, 1, ?, '每月核心宽基定投')
            """,
            (h_hs300, acc_etf, (today - timedelta(days=35)).isoformat()),
        )
        conn.execute(
            """
            INSERT INTO dca_plans(holding_id, account_id, frequency, day_of_period, amount, active, last_executed_date, note)
            VALUES (?, ?, 'monthly', 15, 600, 1, ?, '每月固收底仓补充')
            """,
            (h_bond, acc_fund, today.isoformat()),
        )

        # Watchlist: Energy & PCB sector research cards (with 0-yuan simulation!)
        conn.execute(
            """
            INSERT INTO watchlist(
                sector, code, name, category, market, cycle_type, plain_intro, key_indicators,
                main_risks, suggested_max_pct, current_price, year_return_pct, year_max_drawdown_pct,
                year_percentile, volatility_level, stats_updated_at, target_entry_price, planned_budget,
                sim_enabled, sim_start_date, sim_entry_price, sim_amount,
                step_card_done, step_risk_checked, step_checklist_done, status
            ) VALUES
            (
                '能源', '159930', '能源ETF', 'sector_theme', 'cn_etf', '强周期+高股息',
                '覆盖煤炭、石油石化等传统能源龙头，盈利取决于大宗能源价格与高分红现金流。',
                '1. 秦皇岛动力煤价与布伦特原油；2. 板块股息率与长协比例；3. 工业用电量增速。',
                '经济下行导致能源需求回落、油煤价格周期性见顶回撤；切忌在涨价高潮追高。',
                10.0, 1.425, 16.8, 17.4, 54.0, '中波动', ?, 1.36, 2000,
                1, ?, 1.390, 1000, 1, 1, 0, 'simulating'
            ),
            (
                'PCB/算力电子', '515050', '5G通信/电子硬件ETF(参考)', 'sector_theme', 'cn_etf', '高弹性成长景气',
                'PCB(印制电路板)是电子产品与AI服务器的骨架，受益于算力服务器升级与高速多层板放量。',
                '1. 北美云厂商季度AI资本开支(CapEx)；2. 覆铜板/铜箔价格与稼动率；3. 头部PCB厂月度营收。',
                '行业波动极大(历史回撤常超35%)，极易因AI资本开支放缓或情绪拥挤出现大幅杀估值。',
                8.0, 1.280, 42.5, 29.8, 84.0, '高波动', ?, 1.15, 1500,
                1, ?, 1.310, 1000, 1, 1, 0, 'researching'
            )
            """,
            (
                today.isoformat(),
                (today - timedelta(days=12)).isoformat(),
                today.isoformat(),
                (today - timedelta(days=10)).isoformat(),
            ),
        )

        # Sample pending AI draft in Draft Box
        conn.execute(
            """
            INSERT INTO tx_drafts(
                source, trade_date, account_name, holding_code, holding_name, category, sector,
                market, unit_label, action, amount, shares, price, fee, as_new_principal,
                reason, emotion, raw_note, status
            ) VALUES (
                '小豆AI识图示例', ?, '支付宝/天天基金', '000171', '易方达裕丰回报债券', 'cash_fixed', '现金固收',
                'cn_fund', '份', 'buy', 500.0, 291.71, 1.7140, 0.0, 1,
                '支付宝账单截图自动识别：补仓固收底座', 'dca', '示例草稿：点击确认入账或丢弃测试审核流', 'pending'
            )
            """,
            (today.isoformat(),),
        )

        # Historical snapshots
        curve = [
            (90, 10506, 10506, 1.000, 0.0),
            (70, 12780, 12727, 1.004, 17.4),
            (52, 15460, 15373, 1.006, 15.1),
            (40, 18690, 18460, 1.013, 28.6),
            (28, 21210, 21103, 1.005, 24.4),
            (14, 23890, 23441, 1.021, 31.8),
            (5, 24410, 23441, 1.041, 32.5),
            (0, 24338.1, 23441, 1.045, 33.3),
        ]
        for days_ago, assets, prin, nav, eq_r in curve:
            d_str = (today - timedelta(days=days_ago)).isoformat()
            conn.execute(
                """
                INSERT OR REPLACE INTO daily_snapshots(
                    snap_date, total_assets, net_principal, total_profit, day_profit, unit_nav, nav_units, equity_ratio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (d_str, assets, prin, round(assets - prin, 2), 58.2 if days_ago == 0 else 0.0, nav, round(assets / nav, 4), eq_r),
            )

        conn.execute(
            """
            INSERT INTO learning_logs(log_date, title, content, tags, stage)
            VALUES (?, '学完四步法后再看 PCB 与能源的区别', '把能源和 PCB 放进模拟池跑了十几天，明显感受到 PCB 波动比能源大一倍。庆幸没有一上来就重仓追高，先继续读完止盈和回撤技巧卡再决定小额试水。', '板块对比,模拟观察,心态', '第2阶段 · 稳步定投期')
            """,
            ((today - timedelta(days=2)).isoformat(),),
        )
