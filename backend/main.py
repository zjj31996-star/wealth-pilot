import hashlib
import hmac
import json
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai_agent import get_ai_job_status, start_ai_chat_job, test_ai_connection
from .analytics import (
    compute_portfolio_summary,
    build_external_ai_prompt,
    export_ai_analysis_bundle,
    record_today_snapshot,
    simulate_incremental_rebalance,
)
from .db import (
    _today_cn_str,
    approve_draft,
    clean_asset_name,
    clear_ai_messages,
    clear_all_portfolio_data,
    create_account,
    create_db_backup,
    create_dca_plan,
    create_draft,
    create_knowledge_card,
    create_learning_log,
    create_or_get_holding,
    create_watchlist_item,
    delete_account,
    delete_dca_plan,
    delete_holding,
    delete_knowledge_card,
    delete_transaction,
    delete_watchlist_item,
    edit_transaction,
    execute_dca_plan,
    get_all_settings_public,
    get_pinned_sector_curves,
    get_readonly_api_key,
    get_setting,
    init_db,
    list_accounts,
    list_ai_messages,
    list_allocation_targets,
    list_db_backups,
    list_dca_plans,
    list_drafts,
    list_holdings,
    list_knowledge_cards,
    list_learning_logs,
    list_transactions,
    list_watchlist,
    load_demo_data,
    record_transaction,
    recover_interrupted_ai_jobs,
    reject_draft,
    reset_ai_usage_stats,
    restore_db_backup,
    rotate_readonly_api_key,
    save_ai_profile,
    save_allocation_targets,
    set_setting,
    switch_ai_profile,
    toggle_dca_plan,
    update_account,
    update_dca_plan,
    update_draft,
    update_holding_meta,
    update_knowledge_card,
    update_password,
    update_transaction_lesson,
    update_watchlist_item,
    verify_password,
)
from .market import (
    estimate_cn_funds_intraday_batch,
    fetch_1y_risk_stats,
    fetch_asset_trend,
    fetch_market_indices,
    lookup_quote,
    sync_all_prices,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="WealthPilot 个人理财成长仓库", version="1.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    recover_interrupted_ai_jobs()


# ---------- Auth & Login Rate Limit ----------
_LOGIN_FAIL_WINDOW = 300.0
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_FAILS: Dict[str, List[float]] = {}


def _get_client_ip(request: Request) -> str:
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return (request.client.host if request.client else "unknown") or "unknown"


def _check_login_rate_limit(ip: str) -> None:
    now = time.time()
    recent = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < _LOGIN_FAIL_WINDOW]
    if recent:
        _LOGIN_FAILS[ip] = recent
    elif ip in _LOGIN_FAILS:
        del _LOGIN_FAILS[ip]
    if len(recent) >= _LOGIN_MAX_ATTEMPTS:
        wait_sec = max(1, int(_LOGIN_FAIL_WINDOW - (now - recent[0])))
        raise HTTPException(
            status_code=429,
            detail=f"连续输错密码次数过多，请 {wait_sec} 秒后再试",
        )


def _record_login_fail(ip: str) -> None:
    now = time.time()
    recent = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < _LOGIN_FAIL_WINDOW]
    recent.append(now)
    _LOGIN_FAILS[ip] = recent
    # Prune stale keys periodically to bound memory
    if len(_LOGIN_FAILS) > 256:
        stale = [k for k, v in _LOGIN_FAILS.items() if not v or now - v[-1] >= _LOGIN_FAIL_WINDOW]
        for k in stale:
            _LOGIN_FAILS.pop(k, None)


def _sign_token(expires_at: int) -> str:
    secret = get_setting("session_secret", "fallback-secret").encode("utf-8")
    payload = str(expires_at)
    sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _verify_token(token: str) -> bool:
    try:
        payload, _ = token.split(".", 1)
        expires_at = int(payload)
    except ValueError:
        return False
    if expires_at < int(time.time()):
        return False
    return hmac.compare_digest(_sign_token(expires_at), token)


def require_auth(
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
) -> None:
    if x_api_key:
        stored = get_setting("api_key", "")
        if stored and hmac.compare_digest(x_api_key, stored):
            return
    if authorization and authorization.startswith("Bearer "):
        if _verify_token(authorization[7:].strip()):
            return
    raise HTTPException(status_code=401, detail="请先登录解锁您的个人理财仓库")


def require_readonly_auth(
    request: Request,
    x_readonly_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
) -> None:
    """Read-only endpoint guard: accepts dedicated X-Readonly-Key (with rate limit) or normal auth."""
    if x_readonly_key is not None:
        ro_ip = f"ro:{_get_client_ip(request)}"
        _check_login_rate_limit(ro_ip)
        stored_ro = get_readonly_api_key()
        if stored_ro and hmac.compare_digest(x_readonly_key.strip(), stored_ro):
            _LOGIN_FAILS.pop(ro_ip, None)
            return
        _record_login_fail(ro_ip)
        raise HTTPException(status_code=401, detail="无效的只读密钥 (X-Readonly-Key)")
    if x_api_key:
        stored = get_setting("api_key", "")
        if stored and hmac.compare_digest(x_api_key, stored):
            return
    if authorization and authorization.startswith("Bearer "):
        if _verify_token(authorization[7:].strip()):
            return
    raise HTTPException(status_code=401, detail="缺少只读鉴权头 X-Readonly-Key")


# ---------- Schemas ----------
class LoginReq(BaseModel):
    password: str


class PasswordChangeReq(BaseModel):
    old_password: str
    new_password: str = Field(min_length=4)


class SettingsUpdateReq(BaseModel):
    monthly_budget: Optional[float] = None
    risk_max_equity_pct: Optional[float] = None
    single_sector_max_pct: Optional[float] = None
    track_cash: Optional[bool] = None
    investor_goal: Optional[str] = None
    ai_provider: Optional[str] = None
    ai_api_key: Optional[str] = None
    ai_model: Optional[str] = None
    ai_base_url: Optional[str] = None
    ai_proxy_url: Optional[str] = None
    ai_write_mode: Optional[str] = None
    ai_thinking_mode: Optional[str] = None
    pinned_sector_curves: Optional[List[str]] = None


class AiChatReq(BaseModel):
    message: str = ""
    image_base64: Optional[str] = None
    image_mime: str = "image/jpeg"


class AccountReq(BaseModel):
    name: str = Field(min_length=1)
    account_type: str = "cash_fixed"
    cash_balance: float = 0.0
    note: str = ""


class HoldingReq(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str = "broad_index"
    sector: str = "成长宽基(双创)"
    sub_tags: str = ""
    market: str = "cn_fund"
    unit_label: str = "份"
    account_id: int
    current_price: float = 0.0
    thesis: str = ""
    stop_profit_pct: Optional[float] = None
    stop_loss_pct: Optional[float] = None


class HoldingPatchReq(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    sector: Optional[str] = None
    sub_tags: Optional[str] = None
    market: Optional[str] = None
    unit_label: Optional[str] = None
    shares: Optional[float] = None
    avg_cost: Optional[float] = None
    current_price: Optional[float] = None
    thesis: Optional[str] = None
    stop_profit_pct: Optional[float] = None
    stop_loss_pct: Optional[float] = None


class TransactionPatchReq(BaseModel):
    trade_date: Optional[str] = None
    amount: Optional[float] = None
    shares: Optional[float] = None
    price: Optional[float] = None
    fee: Optional[float] = None
    as_new_principal: Optional[bool] = None
    reason: Optional[str] = None
    emotion: Optional[str] = None
    lesson: Optional[str] = None


class DcaPatchReq(BaseModel):
    frequency: Optional[str] = None
    day_of_period: Optional[int] = None
    amount: Optional[float] = None
    active: Optional[bool] = None
    note: Optional[str] = None


class TransactionReq(BaseModel):
    trade_date: str = Field(default_factory=lambda: date.today().isoformat())
    account_id: int
    action: str
    amount: float
    holding_id: Optional[int] = None
    holding_code: Optional[str] = None
    holding_name: Optional[str] = None
    holding_category: str = "broad_index"
    holding_sector: str = "宽基大盘"
    holding_market: str = "cn_fund"
    holding_unit_label: str = "份"
    holding_thesis: str = ""
    shares: float = 0.0
    price: float = 0.0
    fee: float = 0.0
    as_new_principal: bool = True
    reason: str = ""
    emotion: str = ""
    lesson: str = ""


class LessonPatchReq(BaseModel):
    lesson: str = ""
    reason: Optional[str] = None
    emotion: Optional[str] = None


class DcaPlanReq(BaseModel):
    holding_id: int
    account_id: int
    frequency: str = "monthly"
    day_of_period: int = 10
    amount: float = 500.0
    note: str = ""


class DcaExecuteReq(BaseModel):
    amount: Optional[float] = None
    price: Optional[float] = None
    as_new_principal: bool = True


class WatchlistCreateReq(BaseModel):
    sector: str = Field(min_length=1)
    code: str = ""
    name: str = Field(min_length=1)
    category: str = "sector_theme"
    market: str = "cn_fund"
    cycle_type: str = "成长景气"
    plain_intro: str = ""
    key_indicators: str = ""
    main_risks: str = ""
    suggested_max_pct: float = 10.0
    current_price: float = 0.0
    target_entry_price: Optional[float] = None
    planned_budget: float = 2000.0


class WatchlistPatchReq(BaseModel):
    sector: Optional[str] = None
    code: Optional[str] = None
    name: Optional[str] = None
    category: Optional[str] = None
    market: Optional[str] = None
    cycle_type: Optional[str] = None
    plain_intro: Optional[str] = None
    key_indicators: Optional[str] = None
    main_risks: Optional[str] = None
    suggested_max_pct: Optional[float] = None
    current_price: Optional[float] = None
    target_entry_price: Optional[float] = None
    planned_budget: Optional[float] = None
    sim_enabled: Optional[int] = None
    sim_start_date: Optional[str] = None
    sim_entry_price: Optional[float] = None
    sim_amount: Optional[float] = None
    step_card_done: Optional[int] = None
    step_risk_checked: Optional[int] = None
    step_checklist_done: Optional[int] = None
    status: Optional[str] = None


class WatchlistPromoteReq(BaseModel):
    account_id: int
    amount: float
    price: float
    as_new_principal: bool = True
    reason: str = ""
    checklist_confirmed: bool = False
    skip_risk_check: bool = False


class DraftItemReq(BaseModel):
    source: str = "小豆AI解析"
    trade_date: str = Field(default_factory=lambda: date.today().isoformat())
    account_name: str = "支付宝/天天基金"
    holding_code: str = ""
    holding_name: str = ""
    category: str = "broad_index"
    sector: str = "宽基大盘"
    market: str = "cn_fund"
    unit_label: str = "份"
    action: str = "buy"
    amount: float
    shares: float = 0.0
    price: float = 0.0
    fee: float = 0.0
    as_new_principal: bool = True
    reason: str = ""
    emotion: str = ""
    raw_note: str = ""


class DraftApproveReq(BaseModel):
    trade_date: Optional[str] = None
    account_name: Optional[str] = None
    holding_code: Optional[str] = None
    holding_name: Optional[str] = None
    category: Optional[str] = None
    sector: Optional[str] = None
    amount: Optional[float] = None
    price: Optional[float] = None
    shares: Optional[float] = None
    fee: Optional[float] = None
    as_new_principal: Optional[bool] = None
    reason: Optional[str] = None
    emotion: Optional[str] = None


class KnowledgeCreateReq(BaseModel):
    slug: Optional[str] = None
    level: str = "L2"
    topic: str = "小豆定制技巧"
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    actionable_tip: str = ""
    quiz_question: str = ""
    source: str = "xiaodou_ai"


class KnowledgePatchReq(BaseModel):
    status: Optional[str] = None
    user_note: Optional[str] = None


class AllocationItem(BaseModel):
    category: str
    target_pct: float
    max_pct: float


class AllocationSaveReq(BaseModel):
    items: List[AllocationItem]


class LearningLogReq(BaseModel):
    log_date: str = Field(default_factory=lambda: date.today().isoformat())
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    tags: str = ""
    stage: str = "启蒙试水期"


# ---------- Auth Routes ----------
@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "app": "WealthPilot", "version": "1.3.0", "frontend_version": _frontend_version()}


@app.post("/api/auth/login")
def login(req: LoginReq, request: Request) -> Dict[str, Any]:
    ip = _get_client_ip(request)
    _check_login_rate_limit(ip)
    if not verify_password(req.password, get_setting("password_hash", "")):
        _record_login_fail(ip)
        raise HTTPException(status_code=401, detail="密码错误")
    _LOGIN_FAILS.pop(ip, None)
    expires_at = int(time.time()) + 30 * 24 * 3600
    return {
        "token": _sign_token(expires_at),
        "expires_at": expires_at,
        "password_is_default": get_setting("password_is_default", "1") == "1",
    }


@app.post("/api/auth/change-password", dependencies=[Depends(require_auth)])
def change_password(req: PasswordChangeReq) -> Dict[str, Any]:
    if not verify_password(req.old_password, get_setting("password_hash", "")):
        raise HTTPException(status_code=400, detail="原密码不正确")
    update_password(req.new_password)
    # Rotate session_secret so all previously issued tokens across other devices are immediately revoked
    set_setting("session_secret", secrets.token_hex(32))
    expires_at = int(time.time()) + 30 * 24 * 3600
    return {
        "ok": True,
        "message": "密码已更新，其余旧设备登录凭证已自动失效",
        "token": _sign_token(expires_at),
        "expires_at": expires_at,
    }


def _enrich_holdings_intraday(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    est_map = estimate_cn_funds_intraday_batch(items)
    for h in items:
        code = "".join(ch for ch in str(h.get("code") or "") if ch.isdigit())
        est = est_map.get(code)
        if est and not h.get("price_is_today"):
            est_pct = float(est["est_day_pct"])
            mv = float(h.get("market_value") or 0)
            cp = float(h.get("current_price") or 0)
            sh = float(h.get("shares") or 0)
            today_buy = float(h.get("today_buy_shares") or 0)
            eligible_mv = max(0.0, sh - today_buy) * cp if cp > 0 else mv
            h["est_day_pct"] = est_pct
            h["est_day_pnl"] = round(eligible_mv * est_pct / 100.0, 2)
            h["est_price"] = round(cp * (1.0 + est_pct / 100.0), 4) if cp > 0 else 0.0
            h["est_source"] = est["est_source"]
            h["est_updated_at"] = est["est_updated_at"]
        else:
            h["est_day_pct"] = None
            h["est_day_pnl"] = None
            h["est_price"] = None
            h["est_source"] = None
            h["est_updated_at"] = None
    return items


# ---------- Dashboard, Settings & Rebalance ----------
@app.get("/api/dashboard", dependencies=[Depends(require_auth)])
def get_dashboard() -> Dict[str, Any]:
    summary = compute_portfolio_summary()
    enriched = _enrich_holdings_intraday(list_holdings())
    est_items = [h for h in enriched if h.get("est_day_pnl") is not None]
    if est_items:
        est_total = sum(
            float(h["day_pnl"] or 0) if h.get("price_is_today") else float(h["est_day_pnl"] or 0)
            for h in enriched
            if h.get("shares", 0) > 0
        )
        summary["est_day_profit"] = round(est_total, 2)
        summary["has_intraday_est"] = True
        summary["est_updated_at"] = est_items[0].get("est_updated_at")
    else:
        summary["est_day_profit"] = summary.get("day_profit", 0.0)
        summary["has_intraday_est"] = False
        summary["est_updated_at"] = None
    return {"summary": summary, "settings": get_all_settings_public()}


def _build_dashboard_and_holdings() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    summary = compute_portfolio_summary()
    enriched = _enrich_holdings_intraday(list_holdings())
    est_items = [h for h in enriched if h.get("est_day_pnl") is not None]
    if est_items:
        est_total = sum(
            float(h["day_pnl"] or 0) if h.get("price_is_today") else float(h["est_day_pnl"] or 0)
            for h in enriched
            if h.get("shares", 0) > 0
        )
        summary["est_day_profit"] = round(est_total, 2)
        summary["has_intraday_est"] = True
        summary["est_updated_at"] = est_items[0].get("est_updated_at")
    else:
        summary["est_day_profit"] = summary.get("day_profit", 0.0)
        summary["has_intraday_est"] = False
        summary["est_updated_at"] = None
    return {"summary": summary, "settings": get_all_settings_public()}, enriched


@app.get("/api/bootstrap", dependencies=[Depends(require_auth)])
def get_bootstrap(full: bool = False) -> Dict[str, Any]:
    """Single-roundtrip initial payload with parallel intraday & market index fetching."""
    raw_holdings = list_holdings()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_est = pool.submit(_enrich_holdings_intraday, raw_holdings)
        f_idx = pool.submit(fetch_market_indices, False)
        summary = compute_portfolio_summary()
        enriched = f_est.result()
        try:
            indices = f_idx.result()
        except Exception:
            indices = None

    est_items = [h for h in enriched if h.get("est_day_pnl") is not None]
    if est_items:
        est_total = sum(
            float(h["day_pnl"] or 0) if h.get("price_is_today") else float(h["est_day_pnl"] or 0)
            for h in enriched
            if h.get("shares", 0) > 0
        )
        summary["est_day_profit"] = round(est_total, 2)
        summary["has_intraday_est"] = True
        summary["est_updated_at"] = est_items[0].get("est_updated_at")
    else:
        summary["est_day_profit"] = summary.get("day_profit", 0.0)
        summary["has_intraday_est"] = False
        summary["est_updated_at"] = None

    settings = get_all_settings_public()
    budget = float(settings.get("monthly_budget") or 2000.0)

    payload: Dict[str, Any] = {
        "frontend_version": _frontend_version(),
        "dashboard": {"summary": summary, "settings": settings},
        "accounts": list_accounts(),
        "holdings": enriched,
        "watchlist": list_watchlist(),
        "dca_plans": list_dca_plans(),
        "drafts": list_drafts("pending"),
        "ai_status": get_ai_job_status(),
        "indices": indices,
        "rebalance_sim": simulate_incremental_rebalance(budget),
    }
    if full:
        payload["transactions"] = list_transactions(100)
        payload["allocations"] = list_allocation_targets()
        payload["knowledge"] = list_knowledge_cards()
        payload["logs"] = list_learning_logs()
        payload["backups"] = list_db_backups()
        payload["ai_messages"] = list_ai_messages(60)
    return payload


@app.put("/api/settings", dependencies=[Depends(require_auth)])
def put_settings(req: SettingsUpdateReq) -> Dict[str, Any]:
    if req.monthly_budget is not None:
        set_setting("monthly_budget", str(max(0.0, req.monthly_budget)))
    if req.risk_max_equity_pct is not None:
        set_setting("risk_max_equity_pct", str(min(100.0, max(0.0, req.risk_max_equity_pct))))
    if req.single_sector_max_pct is not None:
        set_setting("single_sector_max_pct", str(min(100.0, max(1.0, req.single_sector_max_pct))))
    if req.track_cash is not None:
        set_setting("track_cash", "1" if req.track_cash else "0")
    if req.investor_goal is not None:
        set_setting("investor_goal", req.investor_goal.strip())
    if req.ai_provider is not None and req.ai_provider in ("gemini", "openai"):
        set_setting("ai_provider", req.ai_provider)
    if req.ai_api_key is not None and req.ai_api_key.strip():
        set_setting("ai_api_key", req.ai_api_key.strip())
    if req.ai_model is not None and req.ai_model.strip():
        set_setting("ai_model", req.ai_model.strip())
    if req.ai_base_url is not None:
        set_setting("ai_base_url", req.ai_base_url.strip())
    if req.ai_proxy_url is not None:
        set_setting("ai_proxy_url", req.ai_proxy_url.strip())
    if req.ai_write_mode is not None and req.ai_write_mode in ("safe", "auto"):
        set_setting("ai_write_mode", req.ai_write_mode)
    if req.ai_thinking_mode is not None and req.ai_thinking_mode in ("fast", "deep"):
        set_setting("ai_thinking_mode", req.ai_thinking_mode)
    if req.pinned_sector_curves is not None:
        cleaned_pins: List[str] = []
        for sym in req.pinned_sector_curves:
            s = str(sym or "").strip()
            if s and len(s) <= 16 and s not in cleaned_pins:
                cleaned_pins.append(s)
            if len(cleaned_pins) >= 6:
                break
        set_setting("pinned_sector_curves", json.dumps(cleaned_pins, ensure_ascii=False))
    if any(x is not None for x in (req.ai_provider, req.ai_api_key, req.ai_model, req.ai_base_url, req.ai_proxy_url)):
        active_slot = get_setting("ai_active_slot", "slot1")
        if active_slot not in ("slot1", "slot2"):
            active_slot = "slot1"
        save_ai_profile(
            active_slot,
            {
                "provider": req.ai_provider,
                "api_key": req.ai_api_key,
                "model": req.ai_model,
                "base_url": req.ai_base_url,
                "proxy_url": req.ai_proxy_url,
            },
            activate=True,
        )
    return get_all_settings_public()


@app.post("/api/settings/rotate-readonly-key", dependencies=[Depends(require_auth)])
def api_rotate_readonly_key() -> Dict[str, Any]:
    rotate_readonly_api_key()
    return get_all_settings_public()


@app.get("/api/readonly/daily-brief", dependencies=[Depends(require_readonly_auth)])
def api_readonly_daily_brief(days: int = 10):
    """Compact, structured, read-only daily portfolio & market brief for external assistants (e.g. Muse)."""
    days = max(1, min(30, int(days or 10)))
    raw_holdings = [h for h in list_holdings() if float(h.get("shares") or 0) > 0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_est = pool.submit(_enrich_holdings_intraday, raw_holdings)
        f_idx = pool.submit(fetch_market_indices, False)
        summary = compute_portfolio_summary()
        enriched = f_est.result()
        try:
            indices = f_idx.result() or {}
        except Exception:
            indices = {}

    total_assets = float(summary.get("total_assets") or 0.0)
    confirmed_count = 0
    estimate_count = 0
    pending_count = 0
    est_updated_at = None
    display_day_total = 0.0
    holding_items: List[Dict[str, Any]] = []

    for h in enriched:
        is_confirmed = bool(h.get("price_is_today"))
        has_est = (not is_confirmed) and (h.get("est_day_pnl") is not None)
        if is_confirmed:
            nav_type = "confirmed"
            confirmed_count += 1
            d_pnl = round(float(h.get("day_pnl") or 0.0), 2)
            d_pct = round(float(h.get("day_pct") or 0.0), 2)
            p_src = "官方净值/实时价"
            p_upd = str(h.get("price_updated_at") or "")
            display_day_total += d_pnl
        elif has_est:
            nav_type = "estimate"
            estimate_count += 1
            d_pnl = round(float(h.get("est_day_pnl") or 0.0), 2)
            d_pct = round(float(h.get("est_day_pct") or 0.0), 2)
            p_src = str(h.get("est_source") or "盘中估值")
            p_upd = str(h.get("est_updated_at") or "")
            if not est_updated_at and p_upd:
                est_updated_at = p_upd
            display_day_total += d_pnl
        else:
            nav_type = "pending"
            pending_count += 1
            d_pnl = 0.0
            d_pct = 0.0
            p_src = "待晚间公布净值"
            p_upd = str(h.get("price_updated_at") or "")

        mv = round(float(h.get("market_value") or 0.0), 2)
        cost_val = round(float(h.get("cost_value") or (float(h.get("shares") or 0) * float(h.get("avg_cost") or 0))), 2)
        weight_pct = round((mv / total_assets * 100.0), 2) if total_assets > 0 else 0.0
        holding_items.append(
            {
                "code": str(h.get("code") or ""),
                "name": str(h.get("name") or ""),
                "category": str(h.get("category") or ""),
                "category_label": str(h.get("category_label") or ""),
                "sector": str(h.get("sector") or ""),
                "sub_tags": str(h.get("sub_tags") or ""),
                "unit_label": str(h.get("unit_label") or "份"),
                "shares": round(float(h.get("shares") or 0.0), 4),
                "avg_cost": round(float(h.get("avg_cost") or 0.0), 4),
                "cost_value": cost_val,
                "current_price": round(float(h.get("current_price") or 0.0), 4),
                "market_value": mv,
                "weight_pct": weight_pct,
                "unrealized_pnl": round(float(h.get("unrealized_pnl") or 0.0), 2),
                "unrealized_pnl_pct": round(float(h.get("unrealized_pnl_pct") or 0.0), 2),
                "nav_type": nav_type,
                "day_pnl": d_pnl,
                "day_pct": d_pct,
                "est_price": h.get("est_price"),
                "price_source": p_src,
                "price_updated_at": p_upd,
                "holding_days": h.get("holding_days"),
                "free_7d_shares": h.get("free_7d_shares"),
                "locked_7d_shares": h.get("locked_7d_shares"),
                "next_free_7d_date": h.get("next_free_7d_date"),
            }
        )

    display_day_total = round(display_day_total, 2)
    overall_nav_type = "estimate" if estimate_count > 0 else ("confirmed" if confirmed_count > 0 else "pending")
    brief_window = "intraday_estimate" if estimate_count > 0 else "post_close_confirmed"
    today_cn = _today_cn_str()

    # Recent daily profits sequence (newest first)
    snaps = summary.get("snapshots") or []
    recent_daily: List[Dict[str, Any]] = []
    for snap in snaps[-days:]:
        d_str = str(snap.get("snap_date") or "")[:10]
        is_today_est = d_str == today_cn and overall_nav_type == "estimate"
        dp = display_day_total if is_today_est else round(float(snap.get("daily_pnl") or snap.get("day_profit") or 0.0), 2)
        dp_pct = (
            round((dp / total_assets * 100.0), 2) if (is_today_est and total_assets > 0)
            else round(float(snap.get("daily_pct") or 0.0), 2)
        )
        recent_daily.append(
            {
                "date": d_str,
                "pnl": dp,
                "pct": dp_pct,
                "nav_type": "estimate" if is_today_est else "confirmed",
                "total_profit": round(float(snap.get("total_profit") or 0.0), 2),
                "unit_nav": round(float(snap.get("unit_nav") or 1.0), 4),
            }
        )
    if today_cn and (not recent_daily or recent_daily[-1]["date"] != today_cn) and total_assets > 0:
        recent_daily.append(
            {
                "date": today_cn,
                "pnl": display_day_total,
                "pct": round((display_day_total / total_assets * 100.0), 2),
                "nav_type": overall_nav_type,
                "total_profit": round(float(summary.get("total_profit") or 0.0), 2),
                "unit_nav": recent_daily[-1]["unit_nav"] if recent_daily else 1.0,
            }
        )
    recent_daily.reverse()

    # Resolve pinned sectors + 1m change (fast, cached, graceful fallback)
    pinned_syms = get_pinned_sector_curves()
    sector_lookup: Dict[str, Dict[str, Any]] = {}
    for sec in indices.get("sectors") or []:
        sector_lookup[str(sec.get("symbol") or "")] = sec
        for sub in sec.get("sub_sectors") or []:
            sector_lookup.setdefault(str(sub.get("symbol") or ""), sub)

    pinned_sectors: List[Dict[str, Any]] = []
    if pinned_syms:
        def _fetch_1m_pct(sym: str) -> Optional[float]:
            try:
                t = fetch_asset_trend(sym, "1m")
                return round(float(t.get("change_pct")), 2) if t.get("points") else None
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(4, len(pinned_syms))) as pool:
            f_map = {sym: pool.submit(_fetch_1m_pct, sym) for sym in pinned_syms}
            for sym in pinned_syms:
                it = sector_lookup.get(sym)
                if not it:
                    continue
                pinned_sectors.append(
                    {
                        "symbol": sym,
                        "name": str(it.get("name") or sym),
                        "etf_name": str(it.get("etf_name") or ""),
                        "change_pct": round(float(it.get("change_pct") or 0.0), 2),
                        "change_1m_pct": f_map[sym].result(),
                        "updated_at": str(it.get("updated_at") or ""),
                    }
                )

    watchlist_hits = [
        {
            "name": w.get("name"),
            "code": w.get("code"),
            "sector": w.get("sector"),
            "current_price": w.get("current_price"),
            "target_entry_price": w.get("target_entry_price"),
        }
        for w in list_watchlist()
        if w.get("hit_target") and w.get("status") != "entered"
    ]

    brief = {
        "schema_version": "1.0",
        "generated_at": str(summary.get("as_of") or ""),
        "trade_date": today_cn,
        "brief_window": brief_window,
        "overview": {
            "track_cash": bool(summary.get("track_cash", False)),
            "total_assets": summary.get("total_assets"),
            "total_holdings_value": summary.get("total_holdings_value"),
            "total_cash": summary.get("total_cash"),
            "net_principal": summary.get("net_principal"),
            "total_profit": summary.get("total_profit"),
            "total_return_pct": summary.get("total_return_pct"),
            "holdings_count": summary.get("holdings_count"),
            "equity_ratio_pct": summary.get("equity_ratio"),
            "risk_max_equity_pct": summary.get("risk_max_equity_pct"),
            "single_sector_max_pct": summary.get("single_sector_max_pct"),
            "max_drawdown_pct": summary.get("max_drawdown_pct"),
            "xirr_pct": summary.get("xirr_pct"),
            "holding_span_days": summary.get("holding_span_days"),
            "day_pnl": {
                "display_pnl": display_day_total,
                "nav_type": overall_nav_type,
                "confirmed_pnl": round(float(summary.get("day_profit") or 0.0), 2),
                "confirmed_count": confirmed_count,
                "estimate_count": estimate_count,
                "pending_count": pending_count,
                "est_updated_at": est_updated_at,
            },
        },
        "holdings": holding_items,
        "allocations": [
            {
                "category": a["category"],
                "label": a["label"],
                "value": a["value"],
                "actual_pct": a["actual_pct"],
                "target_pct": a["target_pct"],
                "max_pct": a["max_pct"],
            }
            for a in (summary.get("allocations") or [])
        ],
        "sector_exposure": summary.get("sector_exposure") or [],
        "recent_daily_profits": recent_daily,
        "market": {
            "fetched_at": str(indices.get("fetched_at") or ""),
            "a_share_turnover": indices.get("a_share_turnover"),
            "metals": [
                {
                    "symbol": m.get("symbol"),
                    "name": m.get("name"),
                    "price": m.get("price"),
                    "unit": m.get("unit"),
                    "change_pct": m.get("change_pct"),
                }
                for m in (indices.get("gold") or [])
            ],
            "commodities": [
                {
                    "symbol": c.get("symbol"),
                    "name": c.get("name"),
                    "price": c.get("price"),
                    "unit": c.get("unit"),
                    "change_pct": c.get("change_pct"),
                }
                for c in (indices.get("commodities") or [])
            ],
            "cn_indices": [
                {
                    "symbol": x.get("symbol"),
                    "name": x.get("name"),
                    "price": x.get("price"),
                    "change_pct": x.get("change_pct"),
                }
                for x in (indices.get("cn") or [])[:6]
            ],
            "pinned_sectors": pinned_sectors,
        },
        "reminders": {
            "alerts": summary.get("alerts") or [],
            "due_dca_plans": [
                {
                    "holding_name": p.get("holding_name"),
                    "amount": p.get("amount"),
                    "frequency": p.get("frequency"),
                    "day_of_period": p.get("day_of_period"),
                }
                for p in (summary.get("due_dca_plans") or [])
            ],
            "watchlist_hits": watchlist_hits,
            "pending_drafts_count": summary.get("pending_drafts_count", 0),
        },
    }
    return JSONResponse(brief, headers=NO_CACHE)


class AiProfileSaveReq(BaseModel):
    label: Optional[str] = None
    provider: str = "openai"
    model: str = ""
    base_url: str = ""
    api_key: Optional[str] = None
    proxy_url: str = ""
    ai_write_mode: Optional[str] = None
    activate: bool = True


class AiProfileSwitchReq(BaseModel):
    slot: str


@app.post("/api/ai/profiles/switch", dependencies=[Depends(require_auth)])
def api_switch_ai_profile(req: AiProfileSwitchReq) -> Dict[str, Any]:
    try:
        return switch_ai_profile(req.slot)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/ai/profiles/{slot}", dependencies=[Depends(require_auth)])
def api_save_ai_profile(slot: str, req: AiProfileSaveReq) -> Dict[str, Any]:
    try:
        if req.ai_write_mode in ("safe", "auto"):
            set_setting("ai_write_mode", req.ai_write_mode)
        return save_ai_profile(slot, req.model_dump(), activate=req.activate)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- Built-in AI Assistant (Gemini + OpenAI compatible) ----------
@app.get("/api/ai/messages", dependencies=[Depends(require_auth)])
def api_get_ai_messages() -> List[Dict[str, Any]]:
    return list_ai_messages(limit=40)


@app.delete("/api/ai/messages", dependencies=[Depends(require_auth)])
def api_clear_ai_messages() -> Dict[str, Any]:
    clear_ai_messages()
    return {"ok": True}


@app.get("/api/ai/status", dependencies=[Depends(require_auth)])
def api_ai_status() -> Dict[str, Any]:
    return get_ai_job_status()


@app.post("/api/ai/chat", dependencies=[Depends(require_auth)])
def api_ai_chat(req: AiChatReq) -> Dict[str, Any]:
    try:
        return start_ai_chat_job(req.message, req.image_base64, req.image_mime)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/ai/test", dependencies=[Depends(require_auth)])
def api_ai_test() -> Dict[str, Any]:
    try:
        return test_ai_connection()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/ai/usage/reset", dependencies=[Depends(require_auth)])
def api_ai_usage_reset() -> Dict[str, Any]:
    return reset_ai_usage_stats()


@app.get("/api/rebalance/simulate", dependencies=[Depends(require_auth)])
def api_rebalance_simulate(new_cash: float = 2000.0) -> Dict[str, Any]:
    return simulate_incremental_rebalance(new_cash)


# ---------- Accounts & Holdings ----------
@app.get("/api/accounts", dependencies=[Depends(require_auth)])
def api_list_accounts() -> List[Dict[str, Any]]:
    return list_accounts()


@app.post("/api/accounts", dependencies=[Depends(require_auth)])
def api_create_account(req: AccountReq) -> Dict[str, Any]:
    try:
        acc = create_account(req.name, req.account_type, req.cash_balance, req.note)
        record_today_snapshot()
        return acc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/accounts/{account_id}", dependencies=[Depends(require_auth)])
def api_update_account(account_id: int, req: AccountReq) -> Dict[str, Any]:
    try:
        acc = update_account(account_id, req.name, req.account_type, req.cash_balance, req.note)
        record_today_snapshot()
        return acc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/holdings", dependencies=[Depends(require_auth)])
def api_list_holdings() -> List[Dict[str, Any]]:
    return _enrich_holdings_intraday(list_holdings())


@app.post("/api/holdings", dependencies=[Depends(require_auth)])
def api_create_holding(req: HoldingReq) -> Dict[str, Any]:
    try:
        official_name = _resolve_official_name(req.code, req.name, req.market)
        return create_or_get_holding(
            code=req.code,
            name=official_name,
            category=req.category,
            sector=req.sector,
            sub_tags=req.sub_tags,
            market=req.market,
            account_id=req.account_id,
            unit_label=req.unit_label,
            current_price=req.current_price,
            thesis=req.thesis,
            stop_profit_pct=req.stop_profit_pct,
            stop_loss_pct=req.stop_loss_pct,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/holdings/{holding_id}", dependencies=[Depends(require_auth)])
def api_patch_holding(holding_id: int, req: HoldingPatchReq) -> Dict[str, Any]:
    try:
        updated = update_holding_meta(
            holding_id=holding_id,
            name=req.name,
            category=req.category,
            sector=req.sector,
            sub_tags=req.sub_tags,
            market=req.market,
            unit_label=req.unit_label,
            shares=req.shares,
            avg_cost=req.avg_cost,
            current_price=req.current_price,
            thesis=req.thesis,
            stop_profit_pct=req.stop_profit_pct,
            stop_loss_pct=req.stop_loss_pct,
        )
        record_today_snapshot()
        return updated
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/holdings/{holding_id}", dependencies=[Depends(require_auth)])
def api_delete_holding(holding_id: int, force: bool = False) -> Dict[str, Any]:
    try:
        delete_holding(holding_id, force=force)
        record_today_snapshot()
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/accounts/{account_id}", dependencies=[Depends(require_auth)])
def api_delete_account(account_id: int) -> Dict[str, Any]:
    try:
        delete_account(account_id)
        record_today_snapshot()
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- Transactions ----------
@app.get("/api/transactions", dependencies=[Depends(require_auth)])
def api_list_transactions(limit: int = 100) -> List[Dict[str, Any]]:
    return list_transactions(limit=limit)


@app.post("/api/transactions", dependencies=[Depends(require_auth)])
def api_create_transaction(req: TransactionReq) -> Dict[str, Any]:
    try:
        holding_id = req.holding_id
        if req.action == "buy" and not holding_id and req.holding_code:
            h = create_or_get_holding(
                code=req.holding_code,
                name=req.holding_name or req.holding_code,
                category=req.holding_category,
                sector=req.holding_sector,
                market=req.holding_market,
                account_id=req.account_id,
                unit_label=req.holding_unit_label,
                current_price=req.price,
                thesis=req.holding_thesis,
            )
            holding_id = h["id"]
        tx = record_transaction(
            trade_date=req.trade_date,
            account_id=req.account_id,
            action=req.action,
            amount=req.amount,
            holding_id=holding_id,
            shares=req.shares,
            price=req.price,
            fee=req.fee,
            as_new_principal=req.as_new_principal,
            reason=req.reason,
            emotion=req.emotion,
            lesson=req.lesson,
        )
        record_today_snapshot()
        return tx
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/transactions/{tx_id}/lesson", dependencies=[Depends(require_auth)])
def api_patch_lesson(tx_id: int, req: LessonPatchReq) -> Dict[str, Any]:
    try:
        return update_transaction_lesson(tx_id, req.lesson, req.reason, req.emotion)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/transactions/{tx_id}", dependencies=[Depends(require_auth)])
def api_patch_transaction(tx_id: int, req: TransactionPatchReq) -> Dict[str, Any]:
    try:
        tx = edit_transaction(
            tx_id,
            trade_date=req.trade_date,
            amount=req.amount,
            shares=req.shares,
            price=req.price,
            fee=req.fee,
            as_new_principal=req.as_new_principal,
            reason=req.reason,
            emotion=req.emotion,
            lesson=req.lesson,
        )
        record_today_snapshot()
        return tx
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/transactions/{tx_id}", dependencies=[Depends(require_auth)])
def api_delete_transaction(tx_id: int, rollback: bool = True) -> Dict[str, Any]:
    try:
        removed = delete_transaction(tx_id, rollback_position=rollback)
        record_today_snapshot()
        return {"ok": True, "deleted": removed}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/dca-plans/{plan_id}", dependencies=[Depends(require_auth)])
def api_patch_dca(plan_id: int, req: DcaPatchReq) -> Dict[str, Any]:
    try:
        return update_dca_plan(plan_id, req.frequency, req.day_of_period, req.amount, req.active, req.note)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/drafts/{draft_id}", dependencies=[Depends(require_auth)])
def api_patch_draft(draft_id: int, req: DraftApproveReq) -> Dict[str, Any]:
    try:
        return update_draft(draft_id, req.model_dump(exclude_none=True))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/knowledge/{card_id}", dependencies=[Depends(require_auth)])
def api_delete_knowledge(card_id: int) -> Dict[str, Any]:
    delete_knowledge_card(card_id)
    return {"ok": True}


@app.get("/api/backups", dependencies=[Depends(require_auth)])
def api_list_backups() -> List[Dict[str, Any]]:
    return list_db_backups()


@app.post("/api/backups", dependencies=[Depends(require_auth)])
def api_create_backup(tag: str = "manual") -> Dict[str, Any]:
    return create_db_backup(tag)


@app.get("/api/backups/download", dependencies=[Depends(require_auth)])
def api_download_backup(file: str = ""):
    backup_dir = BASE_DIR / "data" / "backups"
    if file:
        safe_name = Path(file).name
        if not re.match(r"^wealth_[0-9A-Za-z_-]+\.db$", safe_name):
            raise HTTPException(status_code=400, detail="无效的备份文件名")
        target = backup_dir / safe_name
        if not target.exists():
            raise HTTPException(status_code=404, detail="备份文件不存在")
    else:
        bk = create_db_backup("download")
        target = Path(bk["path"])
        # Retain at most 20 recent backups to prevent unbounded disk growth
        all_bks = sorted(backup_dir.glob("wealth_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old_p in all_bks[20:]:
            try:
                old_p.unlink()
            except Exception:
                pass
    return FileResponse(
        path=str(target),
        media_type="application/octet-stream",
        filename=target.name,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/backups/{backup_file}/restore", dependencies=[Depends(require_auth)])
def api_restore_backup(backup_file: str) -> Dict[str, Any]:
    try:
        return restore_db_backup(backup_file)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- DCA Plans ----------
@app.get("/api/dca-plans", dependencies=[Depends(require_auth)])
def api_list_dca() -> List[Dict[str, Any]]:
    return list_dca_plans()


@app.post("/api/dca-plans", dependencies=[Depends(require_auth)])
def api_create_dca(req: DcaPlanReq) -> Dict[str, Any]:
    try:
        return create_dca_plan(req.holding_id, req.account_id, req.frequency, req.day_of_period, req.amount, req.note)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/dca-plans/{plan_id}/toggle", dependencies=[Depends(require_auth)])
def api_toggle_dca(plan_id: int, active: bool = True) -> Dict[str, Any]:
    try:
        return toggle_dca_plan(plan_id, active)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/dca-plans/{plan_id}", dependencies=[Depends(require_auth)])
def api_delete_dca(plan_id: int) -> Dict[str, Any]:
    delete_dca_plan(plan_id)
    return {"ok": True}


@app.post("/api/dca-plans/{plan_id}/execute", dependencies=[Depends(require_auth)])
def api_execute_dca(plan_id: int, req: DcaExecuteReq) -> Dict[str, Any]:
    try:
        tx = execute_dca_plan(plan_id, req.amount, req.price, req.as_new_principal)
        record_today_snapshot()
        return tx
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- Watchlist & Sector Research ----------
@app.get("/api/watchlist", dependencies=[Depends(require_auth)])
def api_list_watchlist() -> List[Dict[str, Any]]:
    return list_watchlist()


def _resolve_official_name(code: str, fallback_name: str, market: str = "auto") -> str:
    """For 6-digit fund/ETF codes, force lookup of official name to prevent code-name mismatch."""
    c_digits = "".join(ch for ch in (code or "") if ch.isdigit())
    cleaned_fallback = clean_asset_name(fallback_name, code)
    if len(c_digits) != 6 or market == "manual":
        return cleaned_fallback
    try:
        q = lookup_quote(c_digits, market or "auto")
        if q and q.get("name"):
            return clean_asset_name(str(q["name"]), c_digits)
    except Exception:
        pass
    return cleaned_fallback


@app.post("/api/watchlist", dependencies=[Depends(require_auth)])
def api_create_watchlist(req: WatchlistCreateReq) -> Dict[str, Any]:
    data = req.model_dump()
    if data.get("code"):
        data["name"] = _resolve_official_name(data["code"], data["name"], data.get("market") or "auto")
    return create_watchlist_item(data)


@app.patch("/api/watchlist/{item_id}", dependencies=[Depends(require_auth)])
def api_patch_watchlist(item_id: int, req: WatchlistPatchReq) -> Dict[str, Any]:
    try:
        return update_watchlist_item(item_id, req.model_dump(exclude_none=True))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/watchlist/{item_id}", dependencies=[Depends(require_auth)])
def api_delete_watchlist(item_id: int) -> Dict[str, Any]:
    delete_watchlist_item(item_id)
    return {"ok": True}


@app.post("/api/watchlist/{item_id}/analyze-1y", dependencies=[Depends(require_auth)])
def api_watchlist_analyze_1y(item_id: int) -> Dict[str, Any]:
    items = [w for w in list_watchlist() if w["id"] == item_id]
    if not items:
        raise HTTPException(status_code=404, detail="观察池条目不存在")
    item = items[0]
    if not item["code"]:
        raise HTTPException(status_code=400, detail="请先给该板块绑定一个 6 位代表性 ETF/基金代码")
    stats = fetch_1y_risk_stats(item["code"], item["market"])
    if not stats:
        raise HTTPException(status_code=502, detail="暂未拉取到近 1 年历史行情，请稍后重试或检查代码")
    updated = update_watchlist_item(
        item_id,
        {
            "current_price": stats["current_price"],
            "year_return_pct": stats["year_return_pct"],
            "year_max_drawdown_pct": stats["year_max_drawdown_pct"],
            "year_percentile": stats["year_percentile"],
            "volatility_level": stats["volatility_level"],
            "stats_updated_at": stats["stats_updated_at"],
            "step_risk_checked": 1,
        },
    )
    return {"item": updated, "stats": stats}


@app.post("/api/watchlist/{item_id}/promote", dependencies=[Depends(require_auth)])
def api_watchlist_promote(item_id: int, req: WatchlistPromoteReq) -> Dict[str, Any]:
    items = [w for w in list_watchlist() if w["id"] == item_id]
    if not items:
        raise HTTPException(status_code=404, detail="观察池条目不存在")
    w = items[0]
    code_digits = "".join(ch for ch in str(w.get("code") or "") if ch.isdigit())
    if not req.skip_risk_check:
        if len(code_digits) == 6 and not w.get("step_risk_checked"):
            raise HTTPException(status_code=400, detail="请先在观察池点击「近1年历史回撤体检」完成排雷后再建仓")
        if not req.checklist_confirmed:
            raise HTTPException(status_code=400, detail="请先确认进场前风控 3 条试水纪律")
    code = w["code"] or f"SEC_{item_id}"
    h = create_or_get_holding(
        code=code,
        name=w["name"],
        category=w["category"],
        sector=w["sector"],
        market=w["market"],
        account_id=req.account_id,
        current_price=req.price,
        thesis=w["plain_intro"] or req.reason,
    )
    tx = record_transaction(
        trade_date=date.today().isoformat(),
        account_id=req.account_id,
        action="buy",
        amount=req.amount,
        holding_id=h["id"],
        price=req.price,
        as_new_principal=req.as_new_principal,
        reason=(req.reason or "").strip(),
        emotion="",
    )
    update_watchlist_item(item_id, {"status": "entered", "step_checklist_done": 1})
    record_today_snapshot()
    return {"holding": h, "transaction": tx}


@app.get("/api/watchlist/sector-prompt", dependencies=[Depends(require_auth)])
def api_sector_research_prompt(sector: str) -> Dict[str, Any]:
    sec = sector.strip() or "未知板块"
    summary = compute_portfolio_summary()
    holdings = list_holdings()
    held_lines = ", ".join(
        f"{h['name']}({h.get('code') or ''}, {h.get('sector') or ''}, ¥{round(float(h.get('market_value') or 0), 0):.0f})"
        for h in holdings
    ) or "暂无持仓"
    prompt = (
        f"我不熟悉【{sec}】这个投资板块，请不要直接喊我买，而是基于当前宏观环境、估值位置与产业链逻辑，为我做一份客观、深度且新手友好的《板块研学卡》：\n"
        f"【我的当前仓库概况】总资产 ¥{summary.get('total_assets', 0):.2f}，权益占比 {summary.get('equity_ratio', 0):.1f}%（当前持仓：{held_lines}）。\n\n"
        f"请重点分析：\n"
        f"1. 用大白话解释【{sec}】在产业链里的位置和核心赚钱逻辑；\n"
        f"2. 它属于强周期、成长景气、稳健红利还是避险防守？当前估值/景气度处于什么位置？平时应盯哪 2~3 个硬指标；\n"
        f"3. 历史上这个板块最容易让人亏钱的主要风险、大坑和最大回撤来源；\n"
        f"4. 给出 1 个最具代表性的低费率指数基金或场外联接代码（6位纯基金/ETF代码，不买个股，仅作观察练手），并判断与我现有持仓是否重叠；\n\n"
        f"5. 【重要】请在回复最后额外输出一段标准 ```json ... ``` 代码块，方便我一键导入 WealthPilot 系统：\n"
        "```json\n"
        "{\n"
        '  "watchlist": [\n'
        "    {\n"
        f'      "sector": "{sec}",\n'
        '      "name": "代表基金或ETF名称",\n'
        '      "code": "6位代码",\n'
        '      "market": "cn_fund",\n'
        '      "cycle_type": "强周期|成长景气|稳健红利|避险防守",\n'
        '      "plain_intro": "2~3句大白话产业链与赚钱逻辑",\n'
        '      "key_indicators": "2~3个核心跟踪硬指标",\n'
        '      "main_risks": "主要回撤风险与常见踩坑点",\n'
        '      "suggested_max_pct": 10\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```"
    )
    return {"sector": sec, "prompt": prompt}


# ---------- AI Transaction Drafts ----------
@app.get("/api/drafts", dependencies=[Depends(require_auth)])
def api_list_drafts(status: Optional[str] = "pending") -> List[Dict[str, Any]]:
    return list_drafts(status=status)


@app.post("/api/drafts", dependencies=[Depends(require_auth)])
def api_create_drafts(payload: Union[DraftItemReq, List[DraftItemReq]]) -> Dict[str, Any]:
    items = payload if isinstance(payload, list) else [payload]
    created = [create_draft(i.model_dump()) for i in items]
    return {"created_count": len(created), "drafts": created}


@app.post("/api/drafts/{draft_id}/approve", dependencies=[Depends(require_auth)])
def api_approve_draft(draft_id: int, req: Optional[DraftApproveReq] = None) -> Dict[str, Any]:
    try:
        overrides = req.model_dump(exclude_none=True) if req else None
        tx = approve_draft(draft_id, overrides)
        record_today_snapshot()
        return {"ok": True, "transaction": tx}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/drafts/{draft_id}/reject", dependencies=[Depends(require_auth)])
def api_reject_draft(draft_id: int) -> Dict[str, Any]:
    reject_draft(draft_id)
    return {"ok": True}


# ---------- Knowledge Academy ----------
@app.get("/api/knowledge", dependencies=[Depends(require_auth)])
def api_list_knowledge(level: Optional[str] = None) -> Dict[str, Any]:
    return list_knowledge_cards(level=level)


@app.post("/api/knowledge", dependencies=[Depends(require_auth)])
def api_create_knowledge(req: KnowledgeCreateReq) -> Dict[str, Any]:
    try:
        return create_knowledge_card(req.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/knowledge/{card_id}", dependencies=[Depends(require_auth)])
def api_patch_knowledge(card_id: int, req: KnowledgePatchReq) -> Dict[str, Any]:
    try:
        return update_knowledge_card(card_id, req.status, req.user_note)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- Allocations, Logs, Market, AI Export, Demo ----------
@app.get("/api/allocations", dependencies=[Depends(require_auth)])
def api_get_allocations() -> List[Dict[str, Any]]:
    return list_allocation_targets()


@app.put("/api/allocations", dependencies=[Depends(require_auth)])
def api_put_allocations(req: AllocationSaveReq) -> List[Dict[str, Any]]:
    return save_allocation_targets([i.model_dump() for i in req.items])


@app.get("/api/learning-logs", dependencies=[Depends(require_auth)])
def api_get_logs() -> List[Dict[str, Any]]:
    return list_learning_logs()


@app.post("/api/learning-logs", dependencies=[Depends(require_auth)])
def api_post_log(req: LearningLogReq) -> Dict[str, Any]:
    return create_learning_log(req.log_date, req.title, req.content, req.tags, req.stage)


@app.get("/api/market/lookup", dependencies=[Depends(require_auth)])
def api_lookup_quote(code: str, market: str = "auto") -> Dict[str, Any]:
    quote = lookup_quote(code, market)
    if not quote:
        raise HTTPException(status_code=404, detail="未查到该代码的实时行情，请检查代码或切换为手动模式")
    return quote


@app.get("/api/market/indices", dependencies=[Depends(require_auth)])
def api_market_indices(force: bool = False) -> Dict[str, Any]:
    return fetch_market_indices(force=force)


@app.get("/api/market/trend", dependencies=[Depends(require_auth)])
def api_market_trend(symbol: str, range: str = "1m") -> Dict[str, Any]:
    try:
        return fetch_asset_trend(symbol=symbol, range_key=range)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/market/sync", dependencies=[Depends(require_auth)])
def api_sync_market() -> Dict[str, Any]:
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_sync = pool.submit(sync_all_prices)
        f_idx = pool.submit(fetch_market_indices, True)
        res = f_sync.result()
        indices = f_idx.result()
    snap = record_today_snapshot()
    dashboard, holdings = _build_dashboard_and_holdings()
    return {
        "frontend_version": _frontend_version(),
        "sync": res,
        "snapshot": snap,
        "indices": indices,
        "dashboard": dashboard,
        "holdings": holdings,
        "watchlist": list_watchlist(),
    }


class ExternalJsonImportReq(BaseModel):
    raw_text: str = Field(..., min_length=2)
    auto_analyze_1y: bool = True


def _extract_json_payload(raw_text: str) -> Any:
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("请输入外部 AI 返回的 JSON 或包含 JSON 代码块的完整回复")
    try:
        return json.loads(text)
    except Exception:
        pass
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    for block in fenced:
        b = block.strip()
        if not b:
            continue
        try:
            return json.loads(b)
        except Exception:
            continue
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                pass
    raise ValueError("未识别到合法 JSON，请确认粘贴了外部 AI 回复中的 ```json ... ``` 代码块或纯 JSON 内容")


@app.get("/api/ai/external-prompt", dependencies=[Depends(require_auth)])
def api_external_ai_prompt(
    mode: str = "",
    topic: str = "",
    budget: Optional[float] = None,
) -> Dict[str, Any]:
    holdings = _enrich_holdings_intraday([h for h in list_holdings() if h["shares"] > 0])
    return build_external_ai_prompt(mode=mode, topic=topic, budget=budget, holdings_override=holdings)


@app.post("/api/ai/import-json", dependencies=[Depends(require_auth)])
def api_ai_import_json(req: ExternalJsonImportReq) -> Dict[str, Any]:
    try:
        payload = _extract_json_payload(req.raw_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Normalize flexible external AI JSON shapes into {watchlist, knowledge_cards, learning_log, drafts}
    watchlist_items: List[Dict[str, Any]] = []
    knowledge_items: List[Dict[str, Any]] = []
    learning_logs: List[Dict[str, Any]] = []
    draft_items: List[Dict[str, Any]] = []

    def _collect_item(obj: Any) -> None:
        if not isinstance(obj, dict):
            return
        if any(k in obj for k in ("watchlist", "knowledge_cards", "knowledge_card", "learning_log", "log", "drafts")):
            wl = obj.get("watchlist")
            if isinstance(wl, list):
                watchlist_items.extend([x for x in wl if isinstance(x, dict)])
            elif isinstance(wl, dict):
                watchlist_items.append(wl)
            kc = obj.get("knowledge_cards") or obj.get("knowledge_card")
            if isinstance(kc, list):
                knowledge_items.extend([x for x in kc if isinstance(x, dict)])
            elif isinstance(kc, dict):
                knowledge_items.append(kc)
            ll = obj.get("learning_log") or obj.get("log")
            if isinstance(ll, list):
                learning_logs.extend([x for x in ll if isinstance(x, dict)])
            elif isinstance(ll, dict):
                learning_logs.append(ll)
            dr = obj.get("drafts")
            if isinstance(dr, list):
                draft_items.extend([x for x in dr if isinstance(x, dict)])
            return
        # Direct single-type object fallback
        if obj.get("sector") and (obj.get("name") or obj.get("plain_intro")):
            watchlist_items.append(obj)
        elif obj.get("title") and obj.get("summary"):
            knowledge_items.append(obj)
        elif obj.get("title") and obj.get("content"):
            learning_logs.append(obj)

    if isinstance(payload, list):
        for entry in payload:
            _collect_item(entry)
    elif isinstance(payload, dict):
        _collect_item(payload)
    else:
        raise HTTPException(status_code=400, detail="JSON 顶层必须是对象 {...} 或数组 [...]")

    if not (watchlist_items or knowledge_items or learning_logs or draft_items):
        raise HTTPException(
            status_code=400,
            detail="JSON 格式有效，但未找到可导入字段（支持 watchlist / knowledge_cards / learning_log / drafts）",
        )

    create_db_backup(tag="external_ai_import")

    existing_wl = list_watchlist()
    imported_wl: List[Dict[str, Any]] = []
    for raw in watchlist_items:
        sector = str(raw.get("sector") or "").strip()
        name = str(raw.get("name") or sector).strip()
        code = str(raw.get("code") or "").strip().upper()
        if not sector or not name:
            continue
        market = str(raw.get("market") or "cn_fund").strip() or "cn_fund"
        if code:
            name = _resolve_official_name(code, name, market)
        match = next(
            (
                w
                for w in existing_wl
                if (code and str(w.get("code") or "").upper() == code)
                or (w.get("sector") == sector and w.get("name") == name)
            ),
            None,
        )
        fields = {
            "sector": sector,
            "code": code,
            "name": name,
            "category": str(raw.get("category") or "sector_theme"),
            "market": market,
            "cycle_type": str(raw.get("cycle_type") or "成长景气"),
            "plain_intro": str(raw.get("plain_intro") or "").strip(),
            "key_indicators": str(raw.get("key_indicators") or "").strip(),
            "main_risks": str(raw.get("main_risks") or "").strip(),
            "suggested_max_pct": float(raw.get("suggested_max_pct") or 10.0),
            "step_card_done": 1 if str(raw.get("plain_intro") or "").strip() else 0,
        }
        if match:
            saved = update_watchlist_item(match["id"], fields)
            action = "updated"
        else:
            saved = create_watchlist_item(fields)
            existing_wl.append(saved)
            action = "created"

        if req.auto_analyze_1y and code and code.isdigit() and len(code) == 6:
            stats = fetch_1y_risk_stats(code, market)
            if stats:
                saved = update_watchlist_item(
                    saved["id"],
                    {
                        "current_price": stats["current_price"],
                        "year_return_pct": stats["year_return_pct"],
                        "year_max_drawdown_pct": stats["year_max_drawdown_pct"],
                        "year_percentile": stats["year_percentile"],
                        "volatility_level": stats["volatility_level"],
                        "stats_updated_at": stats["stats_updated_at"],
                        "step_risk_checked": 1,
                    },
                )
        imported_wl.append({"id": saved["id"], "name": saved["name"], "sector": saved["sector"], "code": saved.get("code"), "action": action})

    imported_kc: List[Dict[str, Any]] = []
    for raw in knowledge_items:
        title = str(raw.get("title") or "").strip()
        summary_txt = str(raw.get("summary") or "").strip()
        if not title or not summary_txt:
            continue
        card = create_knowledge_card(
            {
                "level": str(raw.get("level") or "L2").strip() or "L2",
                "topic": str(raw.get("topic") or "外部AI研判").strip(),
                "title": title,
                "summary": summary_txt,
                "actionable_tip": str(raw.get("actionable_tip") or "").strip(),
                "quiz_question": str(raw.get("quiz_question") or "").strip(),
                "source": "external_ai",
            }
        )
        imported_kc.append({"id": card["id"], "title": card["title"], "level": card["level"]})

    imported_logs: List[Dict[str, Any]] = []
    stage_name = str(compute_portfolio_summary().get("stage", {}).get("name") or "启蒙试水期")
    for raw in learning_logs:
        title = str(raw.get("title") or "").strip()
        content = str(raw.get("content") or "").strip()
        if not title or not content:
            continue
        log = create_learning_log(
            str(raw.get("log_date") or date.today().isoformat()),
            title,
            content,
            str(raw.get("tags") or "外部AI,深度研判"),
            str(raw.get("stage") or stage_name),
        )
        imported_logs.append({"id": log["id"], "title": log["title"]})

    imported_drafts: List[Dict[str, Any]] = []
    for raw in draft_items:
        holding_name = str(raw.get("holding_name") or raw.get("asset_name") or raw.get("name") or "").strip()
        holding_code = str(raw.get("holding_code") or raw.get("asset_code") or raw.get("code") or "").strip().upper()
        amount = float(raw.get("amount") or 0)
        if (not holding_name and not holding_code) or amount <= 0:
            continue
        d = create_draft(
            {
                "account_name": str(raw.get("account_name") or "天天基金"),
                "holding_code": holding_code,
                "holding_name": holding_name or holding_code,
                "action": str(raw.get("action") or raw.get("tx_type") or "buy").strip().lower(),
                "trade_date": str(raw.get("trade_date") or raw.get("tx_date") or date.today().isoformat()),
                "amount": amount,
                "shares": float(raw.get("shares") or 0),
                "price": float(raw.get("price") or 0),
                "fee": float(raw.get("fee") or 0),
                "category": str(raw.get("category") or "sector_theme"),
                "sector": str(raw.get("sector") or ""),
                "market": str(raw.get("market") or "cn_fund"),
                "unit_label": str(raw.get("unit_label") or "份"),
                "as_new_principal": bool(raw.get("as_new_principal", True)),
                "reason": str(raw.get("reason") or "").strip(),
                "emotion": "",
                "raw_note": str(raw.get("raw_note") or raw.get("note") or "外部AI建议草稿").strip(),
                "source": "external_ai",
            }
        )
        imported_drafts.append(
            {
                "id": d["id"],
                "holding_name": d["holding_name"],
                "asset_name": d["holding_name"],
                "amount": d["amount"],
            }
        )

    parts = []
    if imported_wl:
        parts.append(f"研学观察池 {len(imported_wl)} 条")
    if imported_kc:
        parts.append(f"技巧卡 {len(imported_kc)} 张")
    if imported_logs:
        parts.append(f"成长日记 {len(imported_logs)} 篇")
    if imported_drafts:
        parts.append(f"待核对草稿 {len(imported_drafts)} 笔")

    return {
        "ok": True,
        "summary_text": "已安全导入：" + ("、".join(parts) if parts else "0 条"),
        "imported": {
            "watchlist": imported_wl,
            "knowledge_cards": imported_kc,
            "learning_logs": imported_logs,
            "drafts": imported_drafts,
        },
    }


@app.post("/api/ai/export", dependencies=[Depends(require_auth)])
def api_ai_export() -> Dict[str, Any]:
    record_today_snapshot()
    return export_ai_analysis_bundle()


@app.post("/api/demo/load", dependencies=[Depends(require_auth)])
def api_load_demo() -> Dict[str, Any]:
    load_demo_data()
    export_ai_analysis_bundle()
    return {"ok": True, "message": "已加载演示理财成长仓库"}


@app.post("/api/demo/clear", dependencies=[Depends(require_auth)])
def api_clear_demo() -> Dict[str, Any]:
    clear_all_portfolio_data()
    return {"ok": True, "message": "已清空仓库数据"}


# ---------- Static Web Hosting ----------
NO_CACHE = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "CDN-Cache-Control": "no-store",
}


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(FRONTEND_DIR / "manifest.json", media_type="application/manifest+json", headers=NO_CACHE)


@app.get("/sw.js")
def serve_sw():
    return FileResponse(FRONTEND_DIR / "sw.js", media_type="application/javascript", headers=NO_CACHE)


@app.get("/icon.svg")
def serve_icon():
    return FileResponse(FRONTEND_DIR / "icon.svg", media_type="image/svg+xml")


@app.get("/styles.css")
def serve_css():
    return FileResponse(FRONTEND_DIR / "styles.css", media_type="text/css", headers=NO_CACHE)


@app.get("/app.js")
def serve_js():
    return FileResponse(FRONTEND_DIR / "app.js", media_type="application/javascript", headers=NO_CACHE)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _frontend_version() -> str:
    app_mtime = int((FRONTEND_DIR / "app.js").stat().st_mtime) if (FRONTEND_DIR / "app.js").exists() else 0
    css_mtime = int((FRONTEND_DIR / "styles.css").stat().st_mtime) if (FRONTEND_DIR / "styles.css").exists() else 0
    return f"{app_mtime}_{css_mtime}"


@app.get("/{full_path:path}")
def serve_spa(full_path: str, request: Request):
    if full_path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        ver = _frontend_version()
        html = index_file.read_text(encoding="utf-8")
        html = html.replace("./styles.css", f"./styles.css?v={ver}").replace("./app.js", f"./app.js?v={ver}")
        if "</head>" in html:
            html = html.replace("</head>", f'<meta name="wp-fe-ver" content="{ver}" />\n</head>', 1)
        return HTMLResponse(html, headers=NO_CACHE)
    return JSONResponse({"message": "WealthPilot API is running"})
