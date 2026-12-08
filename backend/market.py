import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .db import get_conn

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Referer": "https://fund.eastmoney.com/",
}


def _guess_cn_etf_symbol(code: str) -> str:
    c = code.strip().lower()
    if c.startswith(("sh", "sz", "bj")):
        return c
    if c.startswith(("5", "6", "9")):
        return f"sh{c}"
    if c.startswith(("0", "1", "2", "3")):
        return f"sz{c}"
    return f"sh{c}"


def fetch_cn_fund_quote(code: str, client: httpx.Client) -> Optional[Dict[str, Any]]:
    """Fetch China mutual fund quote: try Tiantian estimate first, fallback to Eastmoney pingzhongdata official NAV."""
    clean = re.sub(r"\D", "", code)
    if len(clean) != 6:
        return None
    # 1. Try Tiantian real-time estimate endpoint
    url = f"http://fundgz.1234567.com.cn/js/{clean}.js"
    try:
        resp = client.get(url, headers=HEADERS, timeout=6.0)
        if resp.status_code == 200:
            match = re.search(r"jsonpgz\((.*)\);?", resp.text.strip())
            if match:
                data = json.loads(match.group(1))
                prev_nav = float(data.get("dwjz") or 0)
                est_nav = float(data.get("gsz") or prev_nav)
                if est_nav > 0 or prev_nav > 0:
                    return {
                        "code": clean,
                        "name": data.get("name", ""),
                        "current_price": est_nav if est_nav > 0 else prev_nav,
                        "prev_price": prev_nav if prev_nav > 0 else est_nav,
                        "updated_at": data.get("gztime") or data.get("jzrq") or datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "source": "天天基金估值",
                    }
    except Exception:
        pass

    # 2. Rock-solid fallback: Eastmoney official pingzhongdata (works for bond & equity funds)
    url_official = f"https://fund.eastmoney.com/pingzhongdata/{clean}.js"
    try:
        resp = client.get(url_official, headers=HEADERS, timeout=10.0)
        if resp.status_code != 200:
            return None
        text = resp.text
        name_m = re.search(r'var\s+fS_name\s*=\s*"([^"]+)"', text)
        trend_m = re.search(r"var\s+Data_netWorthTrend\s*=\s*(\[.*?\]);", text, re.S)
        if not trend_m:
            return None
        arr = json.loads(trend_m.group(1))
        if not arr:
            return None
        latest = arr[-1]
        prev = arr[-2] if len(arr) >= 2 else latest
        cur_nav = float(latest.get("y") or 0)
        prev_nav = float(prev.get("y") or cur_nav)
        if cur_nav <= 0:
            return None
        ts_ms = latest.get("x")
        dt_str = datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d") if ts_ms else datetime.now().strftime("%Y-%m-%d")
        return {
            "code": clean,
            "name": name_m.group(1).strip() if name_m else clean,
            "current_price": cur_nav,
            "prev_price": prev_nav if prev_nav > 0 else cur_nav,
            "updated_at": dt_str,
            "source": "东方财富官方净值",
        }
    except Exception:
        return None


def fetch_cn_etf_quote(code: str, client: httpx.Client) -> Optional[Dict[str, Any]]:
    """Fetch China exchange-traded ETF quote from Tencent Finance."""
    symbol = _guess_cn_etf_symbol(code)
    url = f"https://qt.gtimg.cn/q={symbol}"
    try:
        resp = client.get(url, headers=HEADERS, timeout=8.0)
        if resp.status_code != 200:
            return None
        text = resp.content.decode("gbk", errors="ignore")
        match = re.search(r'="([^"]+)"', text)
        if not match:
            return None
        parts = match.group(1).split("~")
        if len(parts) < 5:
            return None
        name = parts[1].strip()
        cur_price = float(parts[3] or 0)
        prev_close = float(parts[4] or cur_price)
        if cur_price <= 0 and prev_close > 0:
            cur_price = prev_close
        if cur_price <= 0:
            return None
        return {
            "code": code.strip().upper(),
            "name": name,
            "current_price": cur_price,
            "prev_price": prev_close if prev_close > 0 else cur_price,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "source": "腾讯ETF行情",
        }
    except Exception:
        return None


def lookup_quote(code: str, market: str = "auto") -> Optional[Dict[str, Any]]:
    with httpx.Client(follow_redirects=True) as client:
        if market == "cn_fund":
            return fetch_cn_fund_quote(code, client)
        if market in ("cn_etf", "cn_stock"):
            return fetch_cn_etf_quote(code, client)
        # Auto detect: 51/56/58/15/16 are commonly ETFs/LOFs; try ETF first then open-end fund
        clean = re.sub(r"\D", "", code)
        if clean.startswith(("51", "56", "58", "15", "16")):
            q = fetch_cn_etf_quote(code, client)
            if q:
                q["detected_market"] = "cn_etf"
                return q
        q = fetch_cn_fund_quote(code, client)
        if q:
            q["detected_market"] = "cn_fund"
            return q
        q = fetch_cn_etf_quote(code, client)
        if q:
            q["detected_market"] = "cn_etf"
            return q
        return None


def _compute_1y_risk_metrics(prices: List[float]) -> Optional[Dict[str, Any]]:
    valid = [float(p) for p in prices if p and p > 0]
    if len(valid) < 20:
        return None
    first = valid[0]
    last = valid[-1]
    min_p = min(valid)
    max_p = max(valid)
    ret_pct = (last - first) / first * 100.0
    percentile = ((last - min_p) / (max_p - min_p) * 100.0) if max_p > min_p else 50.0

    peak = valid[0]
    max_dd = 0.0
    for p in valid:
        if p > peak:
            peak = p
        dd = (peak - p) / peak * 100.0
        if dd > max_dd:
            max_dd = dd

    if max_dd < 8.0:
        vol_level = "低波动"
    elif max_dd < 18.0:
        vol_level = "中波动"
    else:
        vol_level = "高波动"

    return {
        "current_price": round(last, 4),
        "year_return_pct": round(ret_pct, 2),
        "year_max_drawdown_pct": round(max_dd, 2),
        "year_percentile": round(percentile, 1),
        "volatility_level": vol_level,
        "sample_days": len(valid),
        "stats_updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def fetch_1y_risk_stats(code: str, market: str = "auto") -> Optional[Dict[str, Any]]:
    """Fetch ~1 year historical NAV/close prices to compute objective risk metrics."""
    clean = re.sub(r"\D", "", code)
    if len(clean) != 6:
        return None

    with httpx.Client(follow_redirects=True) as client:
        # Try ETF K-line via Tencent
        if market in ("cn_etf", "cn_stock") or (market == "auto" and clean.startswith(("51", "56", "58", "15", "16"))):
            sym = _guess_cn_etf_symbol(clean)
            url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,250,qfq"
            try:
                resp = client.get(url, headers=HEADERS, timeout=10.0)
                if resp.status_code == 200:
                    payload = resp.json()
                    node = payload.get("data", {}).get(sym, {})
                    rows = node.get("qfqday") or node.get("day") or []
                    closes = [float(r[2]) for r in rows if len(r) >= 3]
                    metrics = _compute_1y_risk_metrics(closes)
                    if metrics:
                        metrics["source"] = "腾讯1年K线"
                        return metrics
            except Exception:
                pass

        # Fallback / primary for open-end mutual funds: Eastmoney pingzhongdata
        url_fund = f"https://fund.eastmoney.com/pingzhongdata/{clean}.js"
        try:
            resp = client.get(url_fund, headers=HEADERS, timeout=12.0)
            if resp.status_code == 200:
                m = re.search(r"var\s+Data_netWorthTrend\s*=\s*(\[.*?\]);", resp.text, re.S)
                if m:
                    arr = json.loads(m.group(1))
                    recent = arr[-250:]
                    navs = [float(item["y"]) for item in recent if item.get("y")]
                    metrics = _compute_1y_risk_metrics(navs)
                    if metrics:
                        metrics["source"] = "天天基金1年净值"
                        return metrics
        except Exception:
            pass
    return None


def sync_all_prices() -> Dict[str, Any]:
    """Refresh quotes for all holdings and watchlist items."""
    updated_holdings: List[Dict[str, Any]] = []
    failed_holdings: List[Dict[str, Any]] = []
    updated_watchlist = 0
    skipped_manual = 0

    with get_conn() as conn:
        h_rows = conn.execute("SELECT id, code, name, market FROM holdings").fetchall()
        w_rows = conn.execute("SELECT id, code, name, market FROM watchlist WHERE code != ''").fetchall()

    with httpx.Client(follow_redirects=True) as client:
        h_quotes: List[Tuple[int, Dict[str, Any]]] = []
        for r in h_rows:
            if r["market"] == "manual":
                skipped_manual += 1
                continue
            q = fetch_cn_fund_quote(r["code"], client) if r["market"] == "cn_fund" else fetch_cn_etf_quote(r["code"], client)
            if q:
                h_quotes.append((r["id"], q))
            else:
                failed_holdings.append({"id": r["id"], "code": r["code"], "name": r["name"]})

        w_quotes: List[Tuple[int, Dict[str, Any]]] = []
        for r in w_rows:
            if r["market"] == "manual":
                continue
            q = fetch_cn_fund_quote(r["code"], client) if r["market"] == "cn_fund" else fetch_cn_etf_quote(r["code"], client)
            if q:
                w_quotes.append((r["id"], q))

    with get_conn() as conn:
        for hid, q in h_quotes:
            conn.execute(
                """
                UPDATE holdings
                SET current_price=?, prev_price=?, price_updated_at=?, updated_at=datetime('now', 'localtime')
                WHERE id=?
                """,
                (q["current_price"], q["prev_price"], q["updated_at"], hid),
            )
            updated_holdings.append({"id": hid, "code": q["code"], "name": q["name"], "current_price": q["current_price"]})

        for wid, q in w_quotes:
            conn.execute(
                """
                UPDATE watchlist
                SET current_price=?, updated_at=datetime('now', 'localtime')
                WHERE id=?
                """,
                (q["current_price"], wid),
            )
            updated_watchlist += 1

    return {
        "updated_count": len(updated_holdings),
        "failed_count": len(failed_holdings),
        "watchlist_updated": updated_watchlist,
        "skipped_manual": skipped_manual,
        "updated": updated_holdings,
        "failed": failed_holdings,
        "synced_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
