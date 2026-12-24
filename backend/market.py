import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx

from .db import get_conn

try:
    CN_TZ: Any = ZoneInfo("Asia/Shanghai")
except Exception:
    CN_TZ = timezone(timedelta(hours=8))


def _now_cn() -> datetime:
    return datetime.now(CN_TZ)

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


def fetch_cn_fund_quotes_batch(codes: List[str], client: httpx.Client) -> Dict[str, Dict[str, Any]]:
    """Batch-fetch latest official mutual fund NAVs from Eastmoney mobile API + Sina (no CDN static file lag)."""
    clean_codes = []
    for c in codes:
        cc = re.sub(r"\D", "", c or "")
        if len(cc) == 6 and cc not in clean_codes:
            clean_codes.append(cc)
    if not clean_codes:
        return {}

    mob_map: Dict[str, Dict[str, Any]] = {}
    sina_map: Dict[str, Dict[str, Any]] = {}

    # 1. Eastmoney mobile FundMNFInfo (gives official dividend-adjusted NAVCHGRT)
    try:
        ts_bust = int(time.time() * 1000)
        mob_url = (
            "https://fundmobapi.eastmoney.com/FundMNewApi/FundMNFInfo"
            f"?pageIndex=1&pageSize={max(20, len(clean_codes) + 5)}"
            "&plat=Android&appType=ttjj&product=EFund&Version=1&deviceid=1"
            f"&Fcodes={','.join(clean_codes)}&_={ts_bust}"
        )
        r_mob = client.get(mob_url, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=8.0)
        if r_mob.status_code == 200:
            for item in (r_mob.json() or {}).get("Datas") or []:
                fc = str(item.get("FCODE") or "").strip()
                nav = float(item.get("NAV") or 0)
                pdate = str(item.get("PDATE") or "").strip()
                if len(fc) == 6 and nav > 0 and pdate:
                    chg_raw = item.get("NAVCHGRT")
                    chg_pct: Optional[float] = None
                    try:
                        if chg_raw not in (None, "", "--"):
                            chg_pct = round(float(chg_raw), 2)
                    except (TypeError, ValueError):
                        chg_pct = None
                    mob_map[fc] = {
                        "code": fc,
                        "name": str(item.get("SHORTNAME") or fc).strip(),
                        "current_price": nav,
                        "updated_at": pdate,
                        "official_day_pct": chg_pct,
                        "source": "东财官方实时库",
                    }
    except Exception:
        pass

    # 2. Sina batch f_* (gives exact 4-decimal prev_nav & cross-verifies date)
    try:
        sina_url = "https://hq.sinajs.cn/list=" + ",".join(f"f_{c}" for c in clean_codes)
        r_sina = client.get(sina_url, headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"}, timeout=8.0)
        if r_sina.status_code == 200:
            for line in r_sina.text.strip().splitlines():
                m = re.match(r'var\s+hq_str_f_(\d{6})="([^"]*)"', line.strip())
                if not m:
                    continue
                fc, body = m.group(1), m.group(2)
                parts = body.split(",")
                if len(parts) < 5:
                    continue
                cur_nav = float(parts[1] or 0)
                prev_nav = float(parts[3] or cur_nav)
                jzrq = parts[4].strip()
                if cur_nav > 0 and jzrq:
                    sina_map[fc] = {
                        "code": fc,
                        "name": parts[0].strip() or fc,
                        "current_price": cur_nav,
                        "prev_price": prev_nav if prev_nav > 0 else cur_nav,
                        "updated_at": jzrq,
                        "source": "新浪基金净值",
                    }
    except Exception:
        pass

    results: Dict[str, Dict[str, Any]] = {}
    for fc in clean_codes:
        m_it = mob_map.get(fc)
        s_it = sina_map.get(fc)
        if m_it and (not s_it or m_it["updated_at"] >= s_it["updated_at"]):
            cur = m_it["current_price"]
            chg_pct = m_it.get("official_day_pct")
            eff_prev = round(cur / (1.0 + chg_pct / 100.0), 6) if (chg_pct is not None and chg_pct > -99.0) else cur
            # Use Sina's exact 4-decimal prev_nav when dates match and there is no dividend gap
            if s_it and s_it["updated_at"] == m_it["updated_at"] and s_it["prev_price"] > 0:
                raw_prev = s_it["prev_price"]
                if chg_pct is None or abs(((cur - raw_prev) / raw_prev * 100.0) - chg_pct) <= 0.15:
                    eff_prev = raw_prev
            results[fc] = {
                "code": fc,
                "name": m_it["name"],
                "current_price": cur,
                "prev_price": eff_prev,
                "official_day_pct": chg_pct,
                "updated_at": m_it["updated_at"],
                "source": m_it["source"],
            }
        elif s_it:
            cur = s_it["current_price"]
            prev = s_it["prev_price"]
            pct = round((cur - prev) / prev * 100.0, 2) if prev > 0 else 0.0
            results[fc] = {
                **s_it,
                "official_day_pct": pct,
            }
    return results


def fetch_cn_fund_quote(code: str, client: httpx.Client) -> Optional[Dict[str, Any]]:
    """Fetch China mutual fund quote: fast mobile/Sina API first, cache-busted pingzhongdata fallback."""
    clean = re.sub(r"\D", "", code)
    if len(clean) != 6:
        return None

    batch = fetch_cn_fund_quotes_batch([clean], client)
    if clean in batch:
        return batch[clean]

    # Fallback: Eastmoney official pingzhongdata with cache-busting query param
    url_official = f"https://fund.eastmoney.com/pingzhongdata/{clean}.js?_={int(time.time())}"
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
        eq_ret = latest.get("equityReturn")
        chg_pct: Optional[float] = None
        try:
            if eq_ret is not None:
                chg_pct = round(float(eq_ret), 2)
        except (TypeError, ValueError):
            chg_pct = None
        eff_prev = prev_nav if prev_nav > 0 else cur_nav
        if chg_pct is not None and eff_prev > 0 and abs(((cur_nav - eff_prev) / eff_prev * 100.0) - chg_pct) > 0.15:
            eff_prev = round(cur_nav / (1.0 + chg_pct / 100.0), 6)
        ts_ms = latest.get("x")
        dt_str = datetime.fromtimestamp(ts_ms / 1000.0, tz=CN_TZ).strftime("%Y-%m-%d") if ts_ms else _now_cn().strftime("%Y-%m-%d")
        return {
            "code": clean,
            "name": name_m.group(1).strip() if name_m else clean,
            "current_price": cur_nav,
            "prev_price": eff_prev,
            "official_day_pct": chg_pct,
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
            "updated_at": _now_cn().strftime("%Y-%m-%d %H:%M"),
            "source": "腾讯ETF行情",
        }
    except Exception:
        return None


def fetch_cn_gold_quote(client: httpx.Client) -> Optional[Dict[str, Any]]:
    """Fetch live domestic SGE Au99.99 gold price in RMB/gram with real exchange trade date."""
    # 1. Primary: Sina SGE Au99.99 (includes exact SGE trading date in parts[12], preventing weekend false day_pnl)
    try:
        resp = client.get(
            "https://hq.sinajs.cn/list=gds_AU9999",
            headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"},
            timeout=8.0,
        )
        if resp.status_code == 200:
            m = re.search(r'="([^"]+)"', resp.text)
            if m:
                parts = m.group(1).split(",")
                cur_price = float(parts[0] or 0) if len(parts) > 0 else 0.0
                prev_price = float(parts[7] or 0) if len(parts) > 7 and parts[7] else cur_price
                if cur_price > 0:
                    dt_txt = ""
                    if len(parts) >= 13 and parts[12] and parts[6]:
                        dt_txt = f"{parts[12].strip()} {parts[6].strip()[:5]}"
                    p_clean = prev_price if prev_price > 0 else cur_price
                    pct = round((cur_price - p_clean) / p_clean * 100.0, 2) if p_clean > 0 else 0.0
                    return {
                        "code": "AU9999",
                        "name": "黄金Au99.99",
                        "current_price": round(cur_price, 2),
                        "prev_price": round(p_clean, 2),
                        "official_day_pct": pct,
                        "updated_at": dt_txt or _now_cn().strftime("%Y-%m-%d %H:%M"),
                        "source": "上海金交所Au99.99(新浪)",
                    }
    except Exception:
        pass

    # 2. Fallback: Eastmoney SGE Au99.99 (with f86 trade timestamp so weekend refreshes don't stamp weekend date)
    try:
        resp = client.get(
            "https://push2.eastmoney.com/api/qt/stock/get?secid=118.AU9999&fields=f43,f58,f60,f86",
            headers={**HEADERS, "Referer": "https://quote.eastmoney.com/"},
            timeout=8.0,
        )
        if resp.status_code == 200:
            data = (resp.json() or {}).get("data") or {}
            raw_cur = float(data.get("f43") or 0)
            raw_prev = float(data.get("f60") or 0)
            if raw_cur > 0:
                cur_price = round(raw_cur / 100.0, 2)
                prev_price = round(raw_prev / 100.0, 2) if raw_prev > 0 else cur_price
                f86 = int(data.get("f86") or 0)
                upd_str = (
                    datetime.fromtimestamp(f86, tz=CN_TZ).strftime("%Y-%m-%d %H:%M")
                    if f86 > 1_000_000_000
                    else _now_cn().strftime("%Y-%m-%d %H:%M")
                )
                pct = round((cur_price - prev_price) / prev_price * 100.0, 2) if prev_price > 0 else 0.0
                return {
                    "code": "AU9999",
                    "name": str(data.get("f58") or "黄金9999"),
                    "current_price": cur_price,
                    "prev_price": prev_price,
                    "official_day_pct": pct,
                    "updated_at": upd_str,
                    "source": "上海金交所Au99.99(东财)",
                }
    except Exception:
        pass
    return None


def _is_auto_gold_item(code: str, market: str, category: str = "", unit_label: str = "") -> bool:
    if market == "cn_gold":
        return True
    if market == "manual":
        c = (code or "").strip().upper()
        return category == "gold" or unit_label == "克" or c.startswith("GOLD") or c in ("AU9999", "AUTD")
    return False


def lookup_quote(code: str, market: str = "auto") -> Optional[Dict[str, Any]]:
    with httpx.Client(follow_redirects=True) as client:
        if market == "cn_gold" or code.strip().upper() in ("GOLD_ACC", "AU9999", "AUTD"):
            return fetch_cn_gold_quote(client)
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
        "stats_updated_at": _now_cn().strftime("%Y-%m-%d %H:%M"),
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
    """Refresh quotes for all holdings and watchlist items in parallel, then commit in one SQLite transaction."""
    updated_holdings: List[Dict[str, Any]] = []
    failed_holdings: List[Dict[str, Any]] = []
    updated_watchlist = 0
    skipped_manual = 0

    with get_conn() as conn:
        h_rows = conn.execute("SELECT id, code, name, market, category, unit_label FROM holdings").fetchall()
        w_rows = conn.execute("SELECT id, code, name, market, category FROM watchlist WHERE code != ''").fetchall()

    all_rows = list(h_rows) + list(w_rows)
    need_gold = any(
        _is_auto_gold_item(r["code"], r["market"], r["category"], r["unit_label"] if "unit_label" in r.keys() else "")
        for r in all_rows
    )
    all_fund_codes = list({
        re.sub(r"\D", "", r["code"] or "")
        for r in all_rows
        if r["market"] == "cn_fund" and not _is_auto_gold_item(r["code"], r["market"], r["category"])
    } - {""})
    all_etf_codes = list({
        r["code"]
        for r in all_rows
        if r["market"] not in ("cn_fund", "manual") and not _is_auto_gold_item(r["code"], r["market"], r["category"], r["unit_label"] if "unit_label" in r.keys() else "")
    })

    def _task_gold() -> Optional[Dict[str, Any]]:
        if not need_gold:
            return None
        with httpx.Client(follow_redirects=True) as c:
            return fetch_cn_gold_quote(c)

    def _task_funds() -> Dict[str, Dict[str, Any]]:
        if not all_fund_codes:
            return {}
        with httpx.Client(follow_redirects=True) as c:
            batch = fetch_cn_fund_quotes_batch(all_fund_codes, c)
            # Fetch any missed fund individually in parallel
            missed = [code for code in all_fund_codes if code not in batch]
            for code in missed:
                q = fetch_cn_fund_quote(code, c)
                if q:
                    batch[code] = q
            return batch

    def _task_etf(code: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        with httpx.Client(follow_redirects=True) as c:
            return code, fetch_cn_etf_quote(code, c)

    etf_map: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        f_gold = pool.submit(_task_gold)
        f_funds = pool.submit(_task_funds)
        f_etfs = [pool.submit(_task_etf, code) for code in all_etf_codes]
        gold_quote = f_gold.result()
        fund_batch = f_funds.result()
        for fe in f_etfs:
            c_key, q_val = fe.result()
            if q_val:
                etf_map[c_key] = q_val

    h_quotes: List[Tuple[int, Dict[str, Any]]] = []
    for r in h_rows:
        if _is_auto_gold_item(r["code"], r["market"], r["category"], r["unit_label"]):
            if gold_quote:
                h_quotes.append((r["id"], {**gold_quote, "code": r["code"], "name": r["name"]}))
            else:
                failed_holdings.append({"id": r["id"], "code": r["code"], "name": r["name"]})
            continue
        if r["market"] == "manual":
            skipped_manual += 1
            continue
        if r["market"] == "cn_fund":
            q = fund_batch.get(re.sub(r"\D", "", r["code"] or ""))
        else:
            q = etf_map.get(r["code"])
        if q:
            h_quotes.append((r["id"], q))
        else:
            failed_holdings.append({"id": r["id"], "code": r["code"], "name": r["name"]})

    w_quotes: List[Tuple[int, Dict[str, Any]]] = []
    for r in w_rows:
        if _is_auto_gold_item(r["code"], r["market"], r["category"]):
            if gold_quote:
                w_quotes.append((r["id"], gold_quote))
            continue
        if r["market"] == "manual":
            continue
        if r["market"] == "cn_fund":
            q = fund_batch.get(re.sub(r"\D", "", r["code"] or ""))
        else:
            q = etf_map.get(r["code"])
        if q:
            w_quotes.append((r["id"], q))

    now_cn_str = _now_cn().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        for hid, q in h_quotes:
            conn.execute(
                """
                UPDATE holdings
                SET current_price=?, prev_price=?, official_day_pct=?, price_updated_at=?, updated_at=?
                WHERE id=?
                """,
                (q["current_price"], q["prev_price"], q.get("official_day_pct"), q["updated_at"], now_cn_str, hid),
            )
            updated_holdings.append({"id": hid, "code": q["code"], "name": q["name"], "current_price": q["current_price"]})

        for wid, q in w_quotes:
            conn.execute(
                """
                UPDATE watchlist
                SET current_price=?, updated_at=?
                WHERE id=?
                """,
                (q["current_price"], now_cn_str, wid),
            )
            updated_watchlist += 1

    return {
        "updated_count": len(updated_holdings),
        "failed_count": len(failed_holdings),
        "watchlist_updated": updated_watchlist,
        "skipped_manual": skipped_manual,
        "updated": updated_holdings,
        "failed": failed_holdings,
        "synced_at": now_cn_str,
    }


_INDEX_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}

_CN_INDEX_SPECS = [
    ("v_sh000001", "000001", "上证指数"),
    ("v_sz399001", "399001", "深证成指"),
    ("v_sz399006", "399006", "创业板指"),
    ("v_sh000300", "000300", "沪深300"),
    ("v_sh000688", "000688", "科创50"),
    ("v_sh000698", "000698", "科创100"),
    ("v_sh000905", "000905", "中证500"),
    ("v_sh000852", "000852", "中证1000"),
    ("v_sh000922", "000922", "中证红利"),
    ("v_bj899050", "899050", "北证50"),
]
_US_INDEX_SPECS = [
    ("v_us.INX", "INX", "标普500"),
    ("v_us.IXIC", "IXIC", "纳斯达克"),
    ("v_us.NDX", "NDX", "纳斯达克100"),
    ("v_us.DJI", "DJI", "道琼斯"),
]
_SECTOR_ETF_SPECS: List[Dict[str, Any]] = [
    {
        "gtimg": "sh512480", "symbol": "512480", "name": "半导体", "etf_name": "半导体ETF",
        "sub_sectors": [
            ("sh512480", "512480", "半导体全指", "半导体ETF"),
            ("sh588200", "588200", "科创芯片", "科创芯片ETF"),
            ("sz159558", "159558", "半导体设备", "半导体设备ETF"),
        ],
    },
    {
        "gtimg": "sz159819", "symbol": "159819", "name": "AI 与算力", "etf_name": "人工智能ETF",
        "sub_sectors": [
            ("sh515880", "515880", "通信/光模块", "通信ETF"),
            ("sz159819", "159819", "AI 综合", "人工智能ETF"),
            ("sh515230", "515230", "软件/AI应用", "软件ETF"),
            ("sh562500", "562500", "机器人", "机器人ETF"),
        ],
    },
    {
        "gtimg": "sz159732", "symbol": "159732", "name": "消费电子/PCB", "etf_name": "消费电子ETF",
        "sub_sectors": [],
    },
    {
        "gtimg": "sh515790", "symbol": "515790", "name": "新能源", "etf_name": "光伏ETF",
        "sub_sectors": [
            ("sh515790", "515790", "光伏", "光伏ETF"),
            ("sz159755", "159755", "电池/储能", "电池ETF"),
        ],
    },
    {
        "gtimg": "sh512660", "symbol": "512660", "name": "国防军工", "etf_name": "军工ETF",
        "sub_sectors": [],
    },
    {
        "gtimg": "sh512010", "symbol": "512010", "name": "医药健康", "etf_name": "医药ETF",
        "sub_sectors": [
            ("sh512010", "512010", "全指医药", "医药ETF"),
            ("sz159992", "159992", "A股创新药", "创新药ETF"),
            ("sh513120", "513120", "港股创新药", "港股创新药ETF"),
            ("sz159883", "159883", "医疗器械", "医疗器械ETF"),
        ],
    },
    {
        "gtimg": "sh512000", "symbol": "512000", "name": "大金融", "etf_name": "券商ETF",
        "sub_sectors": [
            ("sh512000", "512000", "券商", "券商ETF"),
            ("sh512800", "512800", "银行", "银行ETF"),
        ],
    },
    {
        "gtimg": "sh515220", "symbol": "515220", "name": "煤炭能源", "etf_name": "煤炭ETF",
        "sub_sectors": [],
    },
    {
        "gtimg": "sh512400", "symbol": "512400", "name": "有色金属", "etf_name": "有色金属ETF",
        "sub_sectors": [],
    },
    {
        "gtimg": "sh512690", "symbol": "512690", "name": "大消费", "etf_name": "酒ETF",
        "sub_sectors": [
            ("sh512690", "512690", "白酒", "酒ETF"),
            ("sz159928", "159928", "主要消费", "消费ETF"),
        ],
    },
    {
        "gtimg": "sh518880", "symbol": "518880", "name": "黄金避险", "etf_name": "黄金ETF",
        "sub_sectors": [],
    },
    {
        "gtimg": "sh512890", "symbol": "512890", "name": "红利与跨境", "etf_name": "红利低波ETF",
        "sub_sectors": [
            ("sh512890", "512890", "红利低波", "红利低波ETF"),
            ("sh513130", "513130", "恒生科技", "恒生科技ETF"),
        ],
    },
]


def _fmt_gtimg_time(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) == 14 and s.isdigit():
        return f"{s[4:6]}-{s[6:8]} {s[8:10]}:{s[10:12]}"
    if len(s) >= 16 and "-" in s:
        return s[5:16]
    return s


def _fetch_em_industry_boards(client: httpx.Client) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Fetch top gaining and losing A-share industry boards from Eastmoney."""
    def _pull(po: int) -> List[Dict[str, Any]]:
        url = (
            f"https://push2.eastmoney.com/api/qt/clist/get"
            f"?pn=1&pz=40&po={po}&np=1&fltt=2&invt=2&fid=f3&fs=m:90+t:2+f:!50"
            f"&fields=f12,f14,f2,f3,f4"
        )
        r = client.get(url, headers={**HEADERS, "Referer": "https://quote.eastmoney.com/"}, timeout=6.0)
        if r.status_code != 200:
            return []
        diff = ((r.json() or {}).get("data") or {}).get("diff") or []
        out: List[Dict[str, Any]] = []
        for it in diff:
            name = str(it.get("f14") or "").strip()
            if not name or any(ch in name for ch in ("Ⅰ", "Ⅱ", "Ⅲ")):
                continue
            out.append({
                "symbol": str(it.get("f12") or ""),
                "name": name,
                "price": round(float(it.get("f2") or 0), 2),
                "change_pct": round(float(it.get("f3") or 0), 2),
                "change": round(float(it.get("f4") or 0), 2),
            })
            if len(out) >= 8:
                break
        return out

    try:
        return _pull(1), _pull(0)
    except Exception:
        return [], []


_METAL_SPECS = [
    ("gds_AU9999", "118.AU9999", "Au99.99", "上海金", 1.0, 2),
    ("gds_AGTD", "118.AGTD", "Ag", "白银", 1000.0, 3),
    ("gds_PT9995", "118.PT9995", "Pt99.95", "铂金", 1.0, 2),
]

_COMMODITY_SINA_SPECS = [
    ("hf_OIL", "BRENT", "布伦特原油", "美元/桶", 2),
    ("hf_CAD", "LME_CU", "伦铜", "美元/吨", 0),
]

_TREND_CACHE_TTL = 600.0
_TREND_SPARK_STALE_MAX = 3600.0
_TREND_SERIES_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

_TREND_ASSET_SPECS: Dict[str, Dict[str, Any]] = {
    "Au99.99": {
        "symbol": "Au99.99",
        "name": "上海金",
        "unit": "元/克",
        "dec": 2,
        "kind": "metal_kline",
        "secid": "118.AU9999",
        "sina_inner": "AU0",
        "divisor": 1.0,
        "source": "东方财富",
    },
    "Ag": {
        "symbol": "Ag",
        "name": "白银",
        "unit": "元/克",
        "dec": 3,
        "kind": "metal_kline",
        "secid": "118.AGTD",
        "sina_inner": "AG0",
        "divisor": 1000.0,
        "source": "东方财富",
    },
    "Pt99.95": {
        "symbol": "Pt99.95",
        "name": "铂金",
        "unit": "元/克",
        "dec": 2,
        "kind": "metal_kline",
        "secid": "118.PT9995",
        "sina_inner": "PT0",
        "divisor": 1.0,
        "source": "东方财富",
    },
    "BRENT": {
        "symbol": "BRENT",
        "name": "布伦特原油",
        "unit": "美元/桶",
        "dec": 2,
        "kind": "sina_gf",
        "sina_sym": "OIL",
        "source": "新浪财经",
    },
    "LME_CU": {
        "symbol": "LME_CU",
        "name": "伦铜",
        "unit": "美元/吨",
        "dec": 0,
        "kind": "sina_gf",
        "sina_sym": "CAD",
        "source": "新浪财经",
    },
    "159985": {
        "symbol": "159985",
        "name": "豆粕ETF",
        "unit": "元",
        "dec": 3,
        "kind": "etf_kline",
        "gtimg": "sz159985",
        "secid": "0.159985",
        "divisor": 1.0,
        "source": "腾讯财经",
    },
}

_TREND_SYMBOL_ALIASES: Dict[str, str] = {
    "AU99.99": "Au99.99",
    "AU9999": "Au99.99",
    "AG": "Ag",
    "AGTD": "Ag",
    "PT99.95": "Pt99.95",
    "PT9995": "Pt99.95",
    "BRENT": "BRENT",
    "OIL": "BRENT",
    "HF_OIL": "BRENT",
    "LME_CU": "LME_CU",
    "CAD": "LME_CU",
    "HF_CAD": "LME_CU",
    "159985": "159985",
    "SZ159985": "159985",
}


def _register_sector_trend_specs() -> None:
    """Register all 12 primary sector ETFs and their sub-sector ETFs for on-demand trend curves."""
    def _add(gtimg_code: str, sym: str, disp_name: str) -> None:
        code = (sym or "").strip()
        gt = (gtimg_code or "").strip().lower()
        if not code or not gt:
            return
        secid = f"1.{code}" if gt.startswith("sh") else f"0.{code}"
        if code not in _TREND_ASSET_SPECS:
            _TREND_ASSET_SPECS[code] = {
                "symbol": code,
                "name": disp_name,
                "unit": "元",
                "dec": 3,
                "kind": "etf_kline",
                "gtimg": gt,
                "secid": secid,
                "divisor": 1.0,
                "source": "腾讯财经",
            }
        _TREND_SYMBOL_ALIASES.setdefault(code.upper(), code)
        _TREND_SYMBOL_ALIASES.setdefault(gt.upper(), code)

    for spec in _SECTOR_ETF_SPECS:
        _add(spec["gtimg"], spec["symbol"], spec["name"])
    for spec in _SECTOR_ETF_SPECS:
        for sub_gtimg, sub_sym, sub_name, _sub_etf in spec.get("sub_sectors", []):
            _add(sub_gtimg, sub_sym, sub_name)


_register_sector_trend_specs()

_TREND_RANGE_POINTS: Dict[str, int] = {
    "1m": 22,
    "3m": 66,
    "1y": 252,
    "5y": 1260,
}

def _downsample_trend_points(points: List[Dict[str, Any]], target_max: int = 252) -> List[Dict[str, Any]]:
    """Downsample long multi-year series while strictly preserving first, last, and exact global high/low points."""
    n = len(points)
    if n <= target_max:
        return points
    global_max_idx = max(range(n), key=lambda i: float(points[i]["price"]))
    global_min_idx = min(range(n), key=lambda i: float(points[i]["price"]))
    must_keep = {0, n - 1, global_max_idx, global_min_idx}

    buckets = max(1, target_max - len(must_keep))
    step = (n - 2) / float(buckets)
    selected = set(must_keep)
    for b in range(buckets):
        idx = 1 + int(round(b * step))
        if 0 <= idx < n:
            selected.add(idx)
    return [points[i] for i in sorted(selected)]



def _resolve_trend_symbol(raw_symbol: str) -> str:
    key = (raw_symbol or "").strip()
    if key in _TREND_ASSET_SPECS:
        return key
    mapped = _TREND_SYMBOL_ALIASES.get(key.upper())
    if mapped and mapped in _TREND_ASSET_SPECS:
        return mapped
    raise ValueError(f"暂不支持该标的的历史走势: {raw_symbol}")


def _get_cached_spark(symbol: str, count: int = 20) -> List[float]:
    """Non-blocking read of recent close points from in-memory trend cache."""
    entry = _TREND_SERIES_CACHE.get(symbol)
    if not entry:
        return []
    ts, payload = entry
    if time.time() - ts > _TREND_SPARK_STALE_MAX:
        return []
    pts = payload.get("points") or []
    if len(pts) < 2:
        return []
    return [float(p["price"]) for p in pts[-count:]]


def _pull_em_daily_kline(
    client: httpx.Client,
    secid: str,
    divisor: float,
    dec: int,
    limit: int = 260,
) -> List[Dict[str, Any]]:
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        f"?secid={secid}&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55"
        f"&klt=101&fqt=1&end=20500101&lmt={limit}"
    )
    resp = client.get(url, headers={**HEADERS, "Referer": "https://quote.eastmoney.com/"}, timeout=4.0)
    if resp.status_code != 200:
        return []
    klines = (((resp.json() or {}).get("data") or {}).get("klines")) or []
    out: List[Dict[str, Any]] = []
    for row in klines:
        parts = str(row).split(",")
        if len(parts) < 3:
            continue
        dt = parts[0].strip()
        try:
            close_v = float(parts[2]) / divisor
        except Exception:
            continue
        if dt and close_v > 0:
            out.append({"date": dt, "price": round(close_v, dec)})
    return out



def _pull_sina_inner_futures_kline(
    client: httpx.Client,
    inner_sym: str,
    divisor: float,
    dec: int,
    canon_sym: str,
    limit: int = 260,
) -> List[Dict[str, Any]]:
    url = (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_k=/"
        f"InnerFuturesNewService.getDailyKLine?symbol={inner_sym}"
    )
    resp = None
    for _ in range(2):
        try:
            r = client.get(url, headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"}, timeout=10.0)
            if r.status_code == 200 and "[" in r.text:
                resp = r
                break
        except Exception:
            continue
    if resp is None:
        return []
    txt = resp.text
    s_idx = txt.find("[")
    e_idx = txt.rfind("]")
    if s_idx == -1 or e_idx == -1 or e_idx <= s_idx:
        return []
    arr = json.loads(txt[s_idx : e_idx + 1])
    if not isinstance(arr, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in arr[-limit:]:
        if not isinstance(item, dict):
            continue
        dt = str(item.get("d") or item.get("date") or "").strip()
        try:
            close_v = float(item.get("c") or item.get("close") or 0) / divisor
        except Exception:
            continue
        if dt and close_v > 0:
            out.append({"date": dt, "price": round(close_v, dec)})

    # Append today's live spot quote if daily kline ends on previous trading day
    cached_idx = _INDEX_CACHE.get("data") or {}
    for g in cached_idx.get("gold") or []:
        if g.get("symbol") == canon_sym and float(g.get("price") or 0) > 0:
            upd = str(g.get("updated_at") or "").strip()
            mmdd = upd[:5] if len(upd) >= 5 and upd[2] == "-" else _now_cn().strftime("%m-%d")
            full_dt = f"{_now_cn().year}-{mmdd}"
            if out and out[-1]["date"] < full_dt:
                out.append({"date": full_dt, "price": round(float(g["price"]), dec)})
            break
    return out[-limit:]


def _pull_sina_global_futures_kline(
    client: httpx.Client,
    sina_sym: str,
    dec: int,
    limit: int = 260,
) -> List[Dict[str, Any]]:
    url = (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_k=/"
        f"GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={sina_sym}"
    )
    resp = None
    for _ in range(2):
        try:
            r = client.get(url, headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"}, timeout=10.0)
            if r.status_code == 200 and "[" in r.text:
                resp = r
                break
        except Exception:
            continue
    if resp is None:
        return []
    txt = resp.text
    s_idx = txt.find("[")
    e_idx = txt.rfind("]")
    if s_idx == -1 or e_idx == -1 or e_idx <= s_idx:
        return []
    arr = json.loads(txt[s_idx : e_idx + 1])
    if not isinstance(arr, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in arr[-limit:]:
        if not isinstance(item, dict):
            continue
        dt = str(item.get("date") or "").strip()
        try:
            close_v = float(item.get("close") or 0)
        except Exception:
            continue
        if dt and close_v > 0:
            out.append({"date": dt, "price": round(close_v, dec)})
    return out


def _pull_etf_daily_kline(
    client: httpx.Client,
    gtimg_code: str,
    em_secid: str,
    dec: int,
    limit: int = 260,
) -> Tuple[List[Dict[str, Any]], str]:
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={gtimg_code},day,,,{limit},qfq"
    try:
        resp = client.get(url, headers=HEADERS, timeout=8.0)
        if resp.status_code == 200:
            node = ((resp.json() or {}).get("data") or {}).get(gtimg_code) or {}
            rows = node.get("qfqday") or node.get("day") or []
            out: List[Dict[str, Any]] = []
            for r in rows:
                if len(r) < 3:
                    continue
                dt = str(r[0]).strip()
                try:
                    close_v = float(r[2])
                except Exception:
                    continue
                if dt and close_v > 0:
                    out.append({"date": dt, "price": round(close_v, dec)})
            if out:
                return out, "腾讯财经"
    except Exception:
        pass

    pts = _pull_em_daily_kline(client, em_secid, 1.0, dec, limit=limit)
    return pts, "东方财富"



_INTRADAY_TREND_TTL = 30.0
_INTRADAY_TREND_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def _pull_em_intraday_trends(
    client: httpx.Client,
    secid: str,
    divisor: float,
    dec: int,
) -> Tuple[List[Dict[str, Any]], float]:
    url = (
        "https://push2.eastmoney.com/api/qt/stock/trends2/get"
        f"?secid={secid}&fields1=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13"
        "&fields2=f51,f52,f53,f54,f55,f56,f57,f58&ndays=1"
    )
    resp = client.get(url, headers={**HEADERS, "Referer": "https://quote.eastmoney.com/"}, timeout=6.0)
    if resp.status_code != 200 or not resp.text.strip():
        return [], 0.0
    data = (resp.json() or {}).get("data") or {}
    pre_raw = float(data.get("preClose") or 0)
    prev_close = round(pre_raw / divisor, dec) if pre_raw > 0 else 0.0
    trends = data.get("trends") or []
    out: List[Dict[str, Any]] = []
    for row in trends:
        parts = str(row).split(",")
        if len(parts) < 3:
            continue
        dt_full = parts[0].strip()  # YYYY-MM-DD HH:MM
        try:
            px = float(parts[2]) / divisor
        except Exception:
            continue
        if dt_full and px > 0:
            out.append({"date": dt_full, "price": round(px, dec)})
    return out, prev_close


def _pull_sina_inner_minline(
    client: httpx.Client,
    inner_sym: str,
    divisor: float,
    dec: int,
) -> Tuple[List[Dict[str, Any]], float]:
    url = (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_k=/"
        f"InnerFuturesNewService.getMinLine?symbol={inner_sym}"
    )
    resp = None
    for _ in range(2):
        try:
            r = client.get(url, headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"}, timeout=8.0)
            if r.status_code == 200 and "[" in r.text:
                resp = r
                break
        except Exception:
            continue
    if resp is None:
        return [], 0.0
    txt = resp.text
    s_idx, e_idx = txt.find("["), txt.rfind("]")
    if s_idx == -1 or e_idx <= s_idx:
        return [], 0.0
    arr = json.loads(txt[s_idx : e_idx + 1])
    if not isinstance(arr, list) or not arr:
        return [], 0.0
    prev_close = 0.0
    base_date = _now_cn().strftime("%Y-%m-%d")
    if isinstance(arr[0], list) and len(arr[0]) >= 7:
        try:
            prev_close = round(float(arr[0][5] or 0) / divisor, dec)
        except Exception:
            prev_close = 0.0
        if arr[0][6]:
            base_date = str(arr[0][6]).strip()
    out: List[Dict[str, Any]] = []
    for row in arr:
        if not isinstance(row, list) or len(row) < 2:
            continue
        hm = str(row[0]).strip()
        try:
            px = float(row[1]) / divisor
        except Exception:
            continue
        if hm and px > 0:
            out.append({"date": f"{base_date} {hm[:5]}", "price": round(px, dec)})
    return out, prev_close


def _pull_sina_global_minline(
    client: httpx.Client,
    sina_sym: str,
    dec: int,
) -> Tuple[List[Dict[str, Any]], float]:
    url = (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_k=/"
        f"GlobalFuturesService.getGlobalFuturesMinLine?symbol={sina_sym}"
    )
    resp = None
    for _ in range(2):
        try:
            r = client.get(url, headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"}, timeout=8.0)
            if r.status_code == 200 and "{" in r.text:
                resp = r
                break
        except Exception:
            continue
    if resp is None:
        return [], 0.0
    txt = resp.text
    s_idx, e_idx = txt.find("{"), txt.rfind("}")
    if s_idx == -1 or e_idx <= s_idx:
        return [], 0.0
    obj = json.loads(txt[s_idx : e_idx + 1])
    rows = obj.get("minLine_1d") or []
    if not isinstance(rows, list) or not rows:
        return [], 0.0
    prev_close = 0.0
    out: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, list):
            continue
        if idx == 0 and len(row) >= 10:
            try:
                prev_close = round(float(row[1] or 0), dec)
            except Exception:
                prev_close = 0.0
            dt_full = str(row[9] or "").strip()[:16] or f"{row[0]} {row[4]}"
            try:
                px = float(row[5] or 0)
            except Exception:
                continue
        elif len(row) >= 6:
            dt_full = str(row[5] or "").strip()[:16] or str(row[0] or "").strip()
            try:
                px = float(row[1] or 0)
            except Exception:
                continue
        else:
            continue
        if dt_full and px > 0:
            out.append({"date": dt_full, "price": round(px, dec)})
    return out, prev_close


def _pull_gtimg_etf_minline(
    client: httpx.Client,
    gtimg_code: str,
    dec: int,
) -> Tuple[List[Dict[str, Any]], float]:
    url = f"https://web.ifzq.gtimg.cn/appstock/app/minute/query?code={gtimg_code}"
    resp = client.get(url, headers=HEADERS, timeout=6.0)
    if resp.status_code != 200:
        return [], 0.0
    node = ((resp.json() or {}).get("data") or {}).get(gtimg_code) or {}
    d_obj = node.get("data") or {}
    raw_date = str(d_obj.get("date") or "").strip()
    fmt_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}" if len(raw_date) == 8 else _now_cn().strftime("%Y-%m-%d")
    qt_arr = ((node.get("qt") or {}).get(gtimg_code)) or []
    prev_close = 0.0
    if len(qt_arr) > 4:
        try:
            prev_close = round(float(qt_arr[4] or 0), dec)
        except Exception:
            prev_close = 0.0
    rows = d_obj.get("data") or []
    out: List[Dict[str, Any]] = []
    for line in rows:
        ps = str(line).split()
        if len(ps) < 2:
            continue
        hhmm = ps[0].strip()
        hm = f"{hhmm[:2]}:{hhmm[2:4]}" if len(hhmm) == 4 else hhmm
        try:
            px = float(ps[1])
        except Exception:
            continue
        if px > 0:
            out.append({"date": f"{fmt_date} {hm}", "price": round(px, dec)})
    return out, prev_close


def _fetch_asset_intraday_1d(canon_sym: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch 1-day real-time minute-level intraday curve with a 30s in-memory cache."""
    now_ts = time.time()
    cached = _INTRADAY_TREND_CACHE.get(canon_sym)
    if cached and (now_ts - cached[0] < _INTRADAY_TREND_TTL):
        return cached[1]

    pts: List[Dict[str, Any]] = []
    prev_close = 0.0
    used_source = spec["source"]
    dec = int(spec["dec"])
    kind = spec["kind"]

    try:
        with httpx.Client(follow_redirects=True) as client:
            if kind == "metal_kline":
                try:
                    pts, prev_close = _pull_em_intraday_trends(
                        client, spec["secid"], float(spec["divisor"]), dec
                    )
                    if pts:
                        used_source = "东方财富(上金所)"
                except Exception:
                    pts = []
                if not pts and spec.get("sina_inner"):
                    pts, prev_close = _pull_sina_inner_minline(
                        client, spec["sina_inner"], float(spec["divisor"]), dec
                    )
                    if pts:
                        used_source = "新浪财经"
            elif kind == "sina_gf":
                pts, prev_close = _pull_sina_global_minline(client, spec["sina_sym"], dec)
                if pts:
                    used_source = "新浪财经"
            elif kind == "etf_kline":
                try:
                    pts, prev_close = _pull_gtimg_etf_minline(client, spec["gtimg"], dec)
                    if pts:
                        used_source = "腾讯财经"
                except Exception:
                    pts = []
                if not pts and spec.get("secid"):
                    pts, prev_close = _pull_em_intraday_trends(client, spec["secid"], 1.0, dec)
                    if pts:
                        used_source = "东方财富"
    except Exception:
        pts = []

    if not pts and cached:
        return cached[1]

    total_pts = len(pts)
    if total_pts >= 2:
        base_p = prev_close if prev_close > 0 else float(pts[0]["price"])
        last_p = float(pts[-1]["price"])
        chg_pct = round(((last_p - base_p) / base_p * 100.0), 2) if base_p > 0 else 0.0
        high_p = round(max(float(p["price"]) for p in pts), dec)
        low_p = round(min(float(p["price"]) for p in pts), dec)
    elif total_pts == 1:
        only_p = round(float(pts[0]["price"]), dec)
        base_p = prev_close if prev_close > 0 else only_p
        chg_pct = round(((only_p - base_p) / base_p * 100.0), 2) if base_p > 0 else 0.0
        high_p, low_p = only_p, only_p
    else:
        chg_pct, high_p, low_p = 0.0, 0.0, 0.0

    # Keep SVG crisp while strictly preserving first, last, high & low points
    chart_pts = _downsample_trend_points(pts, target_max=240) if total_pts > 240 else pts

    res = {
        "symbol": canon_sym,
        "name": spec["name"],
        "unit": spec["unit"],
        "range": "1d",
        "is_intraday": True,
        "prev_close": prev_close if prev_close > 0 else None,
        "points": chart_pts,
        "total_days": total_pts,
        "change_pct": chg_pct,
        "high": high_p,
        "low": low_p,
        "source": used_source,
    }
    if pts:
        _INTRADAY_TREND_CACHE[canon_sym] = (now_ts, res)
    return res


def fetch_asset_trend(symbol: str, range_key: str = "1m") -> Dict[str, Any]:
    """Fetch 1d real-time intraday or 1m / 3m / 1y / 5y daily K-line trend for the 6 assets."""
    canon_sym = _resolve_trend_symbol(symbol)
    spec = _TREND_ASSET_SPECS[canon_sym]
    rk = (range_key or "1m").strip().lower()
    if rk == "1d":
        return _fetch_asset_intraday_1d(canon_sym, spec)
    if rk not in _TREND_RANGE_POINTS:
        rk = "1m"

    now_ts = time.time()
    cached_entry = _TREND_SERIES_CACHE.get(canon_sym)
    all_points: List[Dict[str, Any]] = []
    used_source = spec["source"]

    if cached_entry and (now_ts - cached_entry[0] < _TREND_CACHE_TTL):
        all_points = cached_entry[1].get("points") or []
        used_source = cached_entry[1].get("source") or used_source
    else:
        try:
            with httpx.Client(follow_redirects=True) as client:
                kind = spec["kind"]
                if kind == "metal_kline":
                    if spec.get("sina_inner"):
                        try:
                            all_points = _pull_sina_inner_futures_kline(
                                client,
                                spec["sina_inner"],
                                float(spec["divisor"]),
                                int(spec["dec"]),
                                canon_sym,
                                limit=1300,
                            )
                            if all_points:
                                used_source = "新浪财经"
                        except Exception:
                            all_points = []
                    if not all_points:
                        try:
                            all_points = _pull_em_daily_kline(
                                client, spec["secid"], float(spec["divisor"]), int(spec["dec"]), limit=1300
                            )
                            if all_points:
                                used_source = "东方财富"
                        except Exception:
                            all_points = []
                elif kind == "em_kline":
                    all_points = _pull_em_daily_kline(
                        client, spec["secid"], float(spec["divisor"]), int(spec["dec"]), limit=1300
                    )
                elif kind == "sina_gf":
                    all_points = _pull_sina_global_futures_kline(
                        client, spec["sina_sym"], int(spec["dec"]), limit=1300
                    )
                elif kind == "etf_kline":
                    all_points, used_source = _pull_etf_daily_kline(
                        client, spec["gtimg"], spec["secid"], int(spec["dec"]), limit=1300
                    )
        except Exception:
            all_points = []

        if all_points:
            _TREND_SERIES_CACHE[canon_sym] = (
                now_ts,
                {"points": all_points, "source": used_source},
            )
        elif cached_entry:
            # Graceful fallback to stale cache if upstream temporarily blips
            all_points = cached_entry[1].get("points") or []
            used_source = cached_entry[1].get("source") or used_source

    limit_n = _TREND_RANGE_POINTS[rk]
    sliced = all_points[-limit_n:] if all_points else []
    total_days = len(sliced)
    dec = int(spec["dec"])

    if total_days >= 2:
        first_p = float(sliced[0]["price"])
        last_p = float(sliced[-1]["price"])
        chg_pct = round(((last_p - first_p) / first_p * 100.0), 2) if first_p > 0 else 0.0
        high_p = round(max(float(p["price"]) for p in sliced), dec)
        low_p = round(min(float(p["price"]) for p in sliced), dec)
    elif total_days == 1:
        only_p = round(float(sliced[0]["price"]), dec)
        chg_pct, high_p, low_p = 0.0, only_p, only_p
    else:
        chg_pct, high_p, low_p = 0.0, 0.0, 0.0

    chart_points = _downsample_trend_points(sliced, target_max=252) if rk == "5y" else sliced

    return {
        "symbol": canon_sym,
        "name": spec["name"],
        "unit": spec["unit"],
        "range": rk,
        "points": chart_points,
        "total_days": total_days,
        "change_pct": chg_pct,
        "high": high_p,
        "low": low_p,
        "source": used_source,
    }



def _fetch_domestic_metals(client: httpx.Client) -> List[Dict[str, Any]]:
    """Fetch domestic RMB/gram quotes for Shanghai Gold, Silver, and Platinum in order."""
    by_var: Dict[str, Dict[str, Any]] = {}
    # 1. Primary: Sina single batch request for SGE Au99.99, Ag(T+D), Pt99.95
    try:
        resp = client.get(
            "https://hq.sinajs.cn/list=gds_AU9999,gds_AGTD,gds_PT9995",
            headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"},
            timeout=6.0,
        )
        if resp.status_code == 200:
            for line in resp.text.strip().splitlines():
                m_var = re.match(r"var\s+hq_str_(\w+)\s*=\"([^\"]*)\"", line.strip())
                if not m_var:
                    continue
                vname, raw = m_var.group(1), m_var.group(2)
                if not raw:
                    continue
                parts = raw.split(",")
                cur = float(parts[0] or 0) if len(parts) > 0 else 0.0
                prev = float(parts[7] or 0) if len(parts) > 7 and parts[7] else cur
                if cur > 0:
                    dt_txt = ""
                    if len(parts) >= 13 and parts[12] and parts[6]:
                        dt_txt = f"{parts[12].strip()[5:]} {parts[6].strip()[:5]}"
                    by_var[vname] = {"cur": cur, "prev": prev if prev > 0 else cur, "updated_at": dt_txt}
    except Exception:
        pass

    # 2. Per-item fallback via Eastmoney if any metal missing
    out: List[Dict[str, Any]] = []
    for sina_key, em_secid, sym, label, divisor, dec in _METAL_SPECS:
        item = by_var.get(sina_key)
        if not item:
            try:
                r = client.get(
                    f"https://push2.eastmoney.com/api/qt/stock/get?secid={em_secid}&fields=f43,f60",
                    headers={**HEADERS, "Referer": "https://quote.eastmoney.com/"},
                    timeout=6.0,
                )
                if r.status_code == 200:
                    d = (r.json() or {}).get("data") or {}
                    c_raw = float(d.get("f43") or 0) / 100.0
                    p_raw = float(d.get("f60") or 0) / 100.0
                    if c_raw > 0:
                        item = {"cur": c_raw, "prev": p_raw if p_raw > 0 else c_raw, "updated_at": ""}
            except Exception:
                pass
        if not item:
            continue
        cur_p = round(item["cur"] / divisor, dec)
        prev_p = round(item["prev"] / divisor, dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        out.append({
            "symbol": sym,
            "name": label,
            "unit": "元/克",
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": item["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })
    return out


def _fetch_commodities(client: httpx.Client, parsed_gtimg: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Fetch 3-tile commodity & inflation strip: Brent Crude, LME Copper, and Soybean Meal ETF (159985)."""
    by_var: Dict[str, Dict[str, Any]] = {}
    try:
        resp = client.get(
            "https://hq.sinajs.cn/list=" + ",".join(s[0] for s in _COMMODITY_SINA_SPECS),
            headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"},
            timeout=6.0,
        )
        if resp.status_code == 200:
            for line in resp.text.strip().splitlines():
                m_var = re.match(r'var\s+hq_str_(\w+)\s*="([^"]*)"', line.strip())
                if not m_var:
                    continue
                vname, raw = m_var.group(1), m_var.group(2)
                if not raw:
                    continue
                parts = raw.split(",")
                cur = float(parts[0] or 0) if len(parts) > 0 else 0.0
                prev = float(parts[7] or 0) if len(parts) > 7 and parts[7] else cur
                if cur > 0:
                    dt_txt = ""
                    if len(parts) >= 13 and parts[12] and parts[6]:
                        dt_txt = f"{parts[12].strip()[5:]} {parts[6].strip()[:5]}"
                    by_var[vname] = {"cur": cur, "prev": prev if prev > 0 else cur, "updated_at": dt_txt}
    except Exception:
        pass

    out: List[Dict[str, Any]] = []
    for sina_key, sym, label, unit, dec in _COMMODITY_SINA_SPECS:
        item = by_var.get(sina_key)
        if not item:
            continue
        cur_p = round(item["cur"], dec)
        prev_p = round(item["prev"], dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        out.append({
            "symbol": sym,
            "name": label,
            "unit": unit,
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": item["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })

    meal = parsed_gtimg.get("v_sz159985")
    if meal:
        out.append({
            "symbol": "159985",
            "name": "豆粕ETF",
            "unit": "元",
            "price": meal["price"],
            "change": meal["change"],
            "change_pct": meal["change_pct"],
            "updated_at": meal["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark("159985"),
        })
    return out



_EM_BOARDS_CACHE: Dict[str, Any] = {"ts": 0.0, "up": [], "down": []}
_INDEX_REFRESH_LOCK = threading.Lock()
_INDEX_REFRESHING = False


def _calc_a_share_progress(raw_time_str: str) -> Tuple[bool, float]:
    """Return (is_intraday, volume_weighted_progress_0_to_1) from gtimg YYYYMMDDHHMMSS timestamp."""
    s = (raw_time_str or "").strip()
    if len(s) >= 12 and s[:12].isdigit():
        hh = int(s[8:10])
        mm = int(s[10:12])
    else:
        now = _now_cn()
        hh, mm = now.hour, now.minute
    hm = hh * 60 + mm
    # Market closed or before open
    if hm < 9 * 60 + 30 or hm >= 14 * 60 + 58:
        return False, 1.0
    # U-shaped A-share intraday turnover curve:
    # 09:30-10:00 (30m) = 22%, 10:00-11:30 (90m) = 33%, 13:00-14:30 (90m) = 27%, 14:30-15:00 (30m) = 18%
    if hm < 10 * 60:
        prog = ((hm - (9 * 60 + 30)) / 30.0) * 0.22
    elif hm <= 11 * 60 + 30:
        prog = 0.22 + ((hm - 10 * 60) / 90.0) * 0.33
    elif hm < 13 * 60:
        prog = 0.55  # Noon break
    elif hm < 14 * 60 + 30:
        prog = 0.55 + ((hm - 13 * 60) / 90.0) * 0.27
    else:
        prog = 0.82 + ((hm - (14 * 60 + 30)) / 30.0) * 0.18
    return True, max(0.0, min(1.0, prog))


def _build_a_share_turnover(
    parsed_gtimg: Dict[str, Dict[str, Any]],
    raw_meta: Dict[str, Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Compute real-time A-share market turnover (SH + SZ + BJ) and objective regime interpretation."""
    sh_wan = float((raw_meta.get("v_sh000001") or {}).get("amt_wan") or 0.0)
    sz_wan = float((raw_meta.get("v_sz399001") or {}).get("amt_wan") or 0.0)
    bj_wan = float((raw_meta.get("v_bj899050") or {}).get("amt_wan") or 0.0)
    if sh_wan <= 0 and sz_wan <= 0:
        return None

    sh_yi = round(sh_wan / 10000.0, 2)
    sz_yi = round(sz_wan / 10000.0, 2)
    bj_yi = round(bj_wan / 10000.0, 2)
    hs_yi = round(sh_yi + sz_yi, 2)
    total_yi = round(hs_yi + bj_yi, 2)

    raw_ts = (raw_meta.get("v_sh000001") or {}).get("raw_ts") or (raw_meta.get("v_sz399001") or {}).get("raw_ts") or ""
    updated_at = (parsed_gtimg.get("v_sh000001") or {}).get("updated_at") or _now_cn().strftime("%m-%d %H:%M")
    is_intraday, progress = _calc_a_share_progress(raw_ts)
    est_total_yi: Optional[float] = None
    if is_intraday:
        if progress >= 0.04:
            est_total_yi = round(total_yi / progress, 0)
    else:
        est_total_yi = total_yi

    ref_yi = est_total_yi if (est_total_yi is not None and est_total_yi > 0) else total_yi
    ref_trillion = ref_yi / 10000.0

    if ref_trillion < 0.8:
        level_key = "ice"
        level_label = "极度地量"
        tone = "muted"
        meaning = "场外增量枯竭、交投冷清，通常出现在阶段磨底观望期。"
        action_hint = "热点难以持续，切忌追高题材；适合按既定纪律耐心定投宽基。"
    elif ref_trillion < 1.2:
        level_key = "shrink"
        level_label = "存量博弈"
        tone = "down"
        meaning = "存量资金在少数板块间快速轮动（如防守红利或单一题材）。"
        action_hint = "盘中脉冲易「一日游」，不追拉升，保持底仓与仓位纪律。"
    elif ref_trillion < 1.8:
        level_key = "healthy"
        level_label = "温和放量"
        tone = "primary"
        meaning = "流动性充裕且情绪理性，主线板块与成长宽基具备持续承接力。"
        action_hint = "最健康的市场环境，适合按计划持有或逢回调分批布局。"
    elif ref_trillion < 2.5:
        level_key = "active"
        level_label = "放量活跃"
        tone = "warn"
        meaning = "场外增量资金明显入场，赚钱效应扩散但日内振幅同步放大。"
        action_hint = "稳住核心底仓少折腾，同时留意单一高弹性赛道是否触及风控上限。"
    else:
        level_key = "overheat"
        level_label = "天量亢奋"
        tone = "up"
        meaning = "短线情绪高度拥挤、换手剧烈，历史上常伴随剧烈宽幅震荡。"
        action_hint = "严禁情绪上头盲目追高加仓，优先检查止盈纪律与仓位平衡。"

    sh_pct = float((parsed_gtimg.get("v_sh000001") or {}).get("change_pct") or 0.0)
    sz_pct = float((parsed_gtimg.get("v_sz399001") or {}).get("change_pct") or 0.0)
    avg_pct = (sh_pct + sz_pct) / 2.0

    if avg_pct >= 0.3:
        if ref_trillion >= 1.2:
            pv_signal = "放量上行 · 资金主动做多"
        elif ref_trillion < 1.0:
            pv_signal = "缩量反弹 · 谨防冲高回落"
        else:
            pv_signal = "温和反弹 · 留意量能续力"
    elif avg_pct <= -0.3:
        if ref_trillion >= 1.5:
            pv_signal = "放量下挫 · 抛压集中释放，勿急接飞刀"
        elif ref_trillion < 1.2:
            pv_signal = "缩量回调 · 抛压有限，勿恐慌割肉"
        else:
            pv_signal = "温和回调 · 正常消化浮筹"
    else:
        if ref_trillion >= 1.5:
            pv_signal = "放量震荡 · 筹码充分换手/高低切换"
        else:
            pv_signal = "缩量震荡 · 市场观望等待方向"

    return {
        "total_yi": total_yi,
        "hs_yi": hs_yi,
        "sh_yi": sh_yi,
        "sz_yi": sz_yi,
        "bj_yi": bj_yi,
        "est_total_yi": est_total_yi,
        "is_intraday": is_intraday,
        "progress_pct": round(progress * 100.0, 1),
        "level_key": level_key,
        "level_label": level_label,
        "tone": tone,
        "pv_signal": pv_signal,
        "meaning": meaning,
        "action_hint": action_hint,
        "updated_at": updated_at,
    }


def _fetch_sina_metals_and_commodities_batch(
    parsed_gtimg: Dict[str, Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Fetch Shanghai Gold/Silver/Platinum + Brent/LME Copper in ONE Sina HTTP call (~150ms)."""
    all_vars = [s[0] for s in _METAL_SPECS] + [s[0] for s in _COMMODITY_SINA_SPECS]
    by_var: Dict[str, Dict[str, Any]] = {}
    try:
        with httpx.Client(follow_redirects=True) as client:
            resp = client.get(
                "https://hq.sinajs.cn/list=" + ",".join(all_vars),
                headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"},
                timeout=5.0,
            )
            if resp.status_code == 200:
                for line in resp.text.strip().splitlines():
                    m_var = re.match(r'var\s+hq_str_(\w+)\s*="([^"]*)"', line.strip())
                    if not m_var:
                        continue
                    vname, raw = m_var.group(1), m_var.group(2)
                    if not raw:
                        continue
                    parts = raw.split(",")
                    cur = float(parts[0] or 0) if len(parts) > 0 else 0.0
                    prev = float(parts[7] or 0) if len(parts) > 7 and parts[7] else cur
                    if cur > 0:
                        dt_txt = ""
                        if len(parts) >= 13 and parts[12] and parts[6]:
                            dt_txt = f"{parts[12].strip()[5:]} {parts[6].strip()[:5]}"
                        by_var[vname] = {"cur": cur, "prev": prev if prev > 0 else cur, "updated_at": dt_txt}
    except Exception:
        pass

    gold_out: List[Dict[str, Any]] = []
    for sina_key, _em_secid, sym, label, divisor, dec in _METAL_SPECS:
        item = by_var.get(sina_key)
        if not item:
            continue
        cur_p = round(item["cur"] / divisor, dec)
        prev_p = round(item["prev"] / divisor, dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        gold_out.append({
            "symbol": sym,
            "name": label,
            "unit": "元/克",
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": item["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })

    comm_out: List[Dict[str, Any]] = []
    for sina_key, sym, label, unit, dec in _COMMODITY_SINA_SPECS:
        item = by_var.get(sina_key)
        if not item:
            continue
        cur_p = round(item["cur"], dec)
        prev_p = round(item["prev"], dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        comm_out.append({
            "symbol": sym,
            "name": label,
            "unit": unit,
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": item["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })

    meal = parsed_gtimg.get("v_sz159985")
    if meal:
        comm_out.append({
            "symbol": "159985",
            "name": "豆粕ETF",
            "unit": "元",
            "price": meal["price"],
            "change": meal["change"],
            "change_pct": meal["change_pct"],
            "updated_at": meal["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark("159985"),
        })
    return gold_out, comm_out


def _fetch_em_boards_cached() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """5-min cached Eastmoney industry board fetch with short 1.8s timeout so overseas blips never slow down page load."""
    now_ts = time.time()
    if now_ts - float(_EM_BOARDS_CACHE.get("ts") or 0.0) < 300.0:
        return _EM_BOARDS_CACHE.get("up") or [], _EM_BOARDS_CACHE.get("down") or []
    try:
        with httpx.Client(follow_redirects=True, timeout=1.8) as client:
            bu, bd = _fetch_em_industry_boards(client)
            _EM_BOARDS_CACHE["ts"] = now_ts
            if bu or bd:
                _EM_BOARDS_CACHE["up"] = bu
                _EM_BOARDS_CACHE["down"] = bd
            return _EM_BOARDS_CACHE.get("up") or [], _EM_BOARDS_CACHE.get("down") or []
    except Exception:
        _EM_BOARDS_CACHE["ts"] = now_ts  # Cool down 5 min on failure so we don't stall every load
        return _EM_BOARDS_CACHE.get("up") or [], _EM_BOARDS_CACHE.get("down") or []


def _fetch_market_indices_live() -> Dict[str, Any]:
    """Perform parallel live fetch of A-share indices/turnover, US indices, sectors, metals & commodities."""
    cn_list: List[Dict[str, Any]] = []
    us_list: List[Dict[str, Any]] = []
    sectors: List[Dict[str, Any]] = []
    parsed_gtimg: Dict[str, Dict[str, Any]] = {}
    raw_meta: Dict[str, Dict[str, Any]] = {}
    source = "腾讯财经"

    sector_gtimg_codes: List[str] = []
    seen_codes = set()
    for spec in _SECTOR_ETF_SPECS:
        for code in [spec["gtimg"]] + [sub[0] for sub in spec.get("sub_sectors", [])]:
            if code not in seen_codes:
                seen_codes.add(code)
                sector_gtimg_codes.append(code)

    all_gtimg = (
        "sh000001,sz399001,sz399006,sh000300,sh000688,sh000698,sh000905,sh000852,sh000922,bj899050,"
        "us.INX,us.IXIC,us.NDX,us.DJI,sz159985,"
        + ",".join(sector_gtimg_codes)
    )

    def _pull_gtimg() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
        p_out: Dict[str, Dict[str, Any]] = {}
        m_out: Dict[str, Dict[str, Any]] = {}
        try:
            with httpx.Client(follow_redirects=True) as client:
                resp = client.get(f"https://qt.gtimg.cn/q={all_gtimg}", headers=HEADERS, timeout=6.0)
                if resp.status_code == 200:
                    text = resp.content.decode("gbk", errors="ignore")
                    for line in text.strip().splitlines():
                        key = line.split("=", 1)[0].strip()
                        m = re.search(r'="([^"]+)"', line)
                        if not m:
                            continue
                        parts = m.group(1).split("~")
                        if len(parts) < 33:
                            continue
                        price = float(parts[3] or 0)
                        if price <= 0:
                            continue
                        chg = float(parts[31] or 0)
                        pct = float(parts[32] or 0)
                        p_out[key] = {
                            "price": round(price, 3 if price < 10 else 2),
                            "change": round(chg, 3 if price < 10 else 2),
                            "change_pct": round(pct, 2),
                            "updated_at": _fmt_gtimg_time(parts[30]),
                        }
                        if key in ("v_sh000001", "v_sz399001", "v_bj899050"):
                            amt_wan = 0.0
                            if len(parts) > 37 and parts[37]:
                                try:
                                    amt_wan = float(parts[37])
                                except Exception:
                                    amt_wan = 0.0
                            m_out[key] = {"amt_wan": amt_wan, "raw_ts": parts[30] if len(parts) > 30 else ""}
        except Exception:
            pass
        return p_out, m_out

    def _pull_sina_raw() -> Dict[str, Dict[str, Any]]:
        all_vars = [s[0] for s in _METAL_SPECS] + [s[0] for s in _COMMODITY_SINA_SPECS]
        by_var: Dict[str, Dict[str, Any]] = {}
        try:
            with httpx.Client(follow_redirects=True) as client:
                resp = client.get(
                    "https://hq.sinajs.cn/list=" + ",".join(all_vars),
                    headers={**HEADERS, "Referer": "https://finance.sina.com.cn/"},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    for line in resp.text.strip().splitlines():
                        m_var = re.match(r'var\s+hq_str_(\w+)\s*="([^"]*)"', line.strip())
                        if not m_var:
                            continue
                        vname, raw = m_var.group(1), m_var.group(2)
                        if not raw:
                            continue
                        parts = raw.split(",")
                        cur = float(parts[0] or 0) if len(parts) > 0 else 0.0
                        prev = float(parts[7] or 0) if len(parts) > 7 and parts[7] else cur
                        if cur > 0:
                            dt_txt = ""
                            if len(parts) >= 13 and parts[12] and parts[6]:
                                dt_txt = f"{parts[12].strip()[5:]} {parts[6].strip()[:5]}"
                            by_var[vname] = {"cur": cur, "prev": prev if prev > 0 else cur, "updated_at": dt_txt}
        except Exception:
            pass
        return by_var

    # Run all 3 upstream sources in parallel!
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_gtimg = pool.submit(_pull_gtimg)
        f_sina = pool.submit(_pull_sina_raw)
        f_boards = pool.submit(_fetch_em_boards_cached)
        parsed_gtimg, raw_meta = f_gtimg.result()
        sina_by_var = f_sina.result()
        boards_up, boards_down = f_boards.result()

    for key, sym, label in _CN_INDEX_SPECS:
        if key in parsed_gtimg:
            cn_list.append({"symbol": sym, "name": label, **parsed_gtimg[key]})
    for key, sym, label in _US_INDEX_SPECS:
        if key in parsed_gtimg:
            us_list.append({"symbol": sym, "name": label, **parsed_gtimg[key]})
    for spec in _SECTOR_ETF_SPECS:
        key = f"v_{spec['gtimg']}"
        if key not in parsed_gtimg:
            continue
        sub_items: List[Dict[str, Any]] = []
        for sub_gtimg, sub_sym, sub_name, sub_etf in spec.get("sub_sectors", []):
            sub_key = f"v_{sub_gtimg}"
            if sub_key in parsed_gtimg:
                sub_items.append({
                    "symbol": sub_sym,
                    "name": sub_name,
                    "etf_name": sub_etf,
                    **parsed_gtimg[sub_key],
                    "spark": _get_cached_spark(sub_sym),
                })
        sub_items.sort(key=lambda x: x["change_pct"], reverse=True)
        item = {
            "symbol": spec["symbol"],
            "name": spec["name"],
            "etf_name": spec["etf_name"],
            **parsed_gtimg[key],
            "spark": _get_cached_spark(spec["symbol"]),
            "sub_sectors": sub_items,
        }
        if sub_items:
            top_sub = sub_items[0]
            if top_sub["symbol"] != spec["symbol"] and top_sub["change_pct"] > item["change_pct"] + 0.3:
                item["lead_sub"] = {
                    "name": top_sub["name"],
                    "symbol": top_sub["symbol"],
                    "change_pct": top_sub["change_pct"],
                }
        sectors.append(item)

    # Assemble precious metals & commodities from the single Sina batch + gtimg 159985
    gold_list: List[Dict[str, Any]] = []
    for sina_key, _em_secid, sym, label, divisor, dec in _METAL_SPECS:
        it = sina_by_var.get(sina_key)
        if not it:
            continue
        cur_p = round(it["cur"] / divisor, dec)
        prev_p = round(it["prev"] / divisor, dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        gold_list.append({
            "symbol": sym,
            "name": label,
            "unit": "元/克",
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": it["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })

    commodities: List[Dict[str, Any]] = []
    for sina_key, sym, label, unit, dec in _COMMODITY_SINA_SPECS:
        it = sina_by_var.get(sina_key)
        if not it:
            continue
        cur_p = round(it["cur"], dec)
        prev_p = round(it["prev"], dec)
        chg = round(cur_p - prev_p, dec)
        pct = round(((cur_p - prev_p) / prev_p * 100.0), 2) if prev_p > 0 else 0.0
        commodities.append({
            "symbol": sym,
            "name": label,
            "unit": unit,
            "price": cur_p,
            "prev_price": prev_p,
            "change": chg,
            "change_pct": pct,
            "updated_at": it["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark(sym),
        })

    meal = parsed_gtimg.get("v_sz159985")
    if meal:
        commodities.append({
            "symbol": "159985",
            "name": "豆粕ETF",
            "unit": "元",
            "price": meal["price"],
            "change": meal["change"],
            "change_pct": meal["change_pct"],
            "updated_at": meal["updated_at"] or _now_cn().strftime("%m-%d %H:%M"),
            "spark": _get_cached_spark("159985"),
        })

    a_share_turnover = _build_a_share_turnover(parsed_gtimg, raw_meta)
    sectors.sort(key=lambda x: x["change_pct"], reverse=True)

    res = {
        "cn": cn_list,
        "us": us_list,
        "gold": gold_list,
        "commodities": commodities,
        "a_share_turnover": a_share_turnover,
        "sectors": sectors,
        "boards_up": boards_up,
        "boards_down": boards_down,
        "fetched_at": _now_cn().strftime("%m-%d %H:%M"),
        "source": source,
    }
    if cn_list or us_list:
        _INDEX_CACHE["ts"] = time.time()
        _INDEX_CACHE["data"] = res
    return res


def _bg_refresh_indices() -> None:
    global _INDEX_REFRESHING
    try:
        _fetch_market_indices_live()
    except Exception:
        pass
    finally:
        with _INDEX_REFRESH_LOCK:
            _INDEX_REFRESHING = False


def fetch_market_indices(force: bool = False) -> Dict[str, Any]:
    """Fetch A-share indices/turnover, US indices, metals, commodities & sectors with 60s TTL + stale-while-revalidate."""
    global _INDEX_REFRESHING
    now_ts = time.time()
    cached = _INDEX_CACHE.get("data")
    age = now_ts - float(_INDEX_CACHE.get("ts") or 0.0)
    if not force and cached:
        if age < 60.0:
            return cached
        # Stale-while-revalidate: return cached instantly (<1ms) if <15min old and refresh in background!
        if age < 900.0:
            with _INDEX_REFRESH_LOCK:
                if not _INDEX_REFRESHING:
                    _INDEX_REFRESHING = True
                    threading.Thread(target=_bg_refresh_indices, daemon=True).start()
            return cached
    return _fetch_market_indices_live()


def search_financial_news(query: str, limit: int = 6) -> Dict[str, Any]:
    """Search live Chinese financial news, policies, and research reports (Eastmoney + Bing News RSS)."""
    import urllib.parse
    import xml.etree.ElementTree as ET

    q = (query or "").strip()
    if not q:
        return {"query": "", "results": [], "source": "none"}

    limit = max(1, min(10, int(limit or 6)))
    results: List[Dict[str, str]] = []
    seen_titles = set()

    def _clean_txt(s: Any) -> str:
        txt = re.sub(r"<[^>]+>", "", str(s or ""))
        return re.sub(r"\s+", " ", txt).strip()

    with httpx.Client(timeout=8.0, follow_redirects=True) as client:
        # 1. Primary: Eastmoney financial news & research digests
        try:
            param_obj = {
                "uid": "",
                "keyword": q,
                "type": ["cmsArticleWebOld"],
                "client": "web",
                "clientType": "web",
                "clientVersion": "curr",
                "param": {
                    "cmsArticleWebOld": {
                        "searchScope": "default",
                        "sort": "default",
                        "pageIndex": 1,
                        "pageSize": limit,
                    }
                },
            }
            em_url = (
                "https://search-api-web.eastmoney.com/search/jsonp?cb=cb&param="
                + urllib.parse.quote(json.dumps(param_obj, ensure_ascii=False))
            )
            r = client.get(em_url, headers={**HEADERS, "Referer": "https://so.eastmoney.com/"})
            if r.status_code == 200 and r.text.strip():
                m = re.match(r"^[^(]*\((.*)\)\s*;?\s*$", r.text.strip(), flags=re.DOTALL)
                if m:
                    data = json.loads(m.group(1))
                    articles = ((data.get("result") or {}).get("cmsArticleWebOld") or [])
                    for a in articles:
                        title = _clean_txt(a.get("title"))
                        if not title or title in seen_titles:
                            continue
                        seen_titles.add(title)
                        content = _clean_txt(a.get("content"))[:220]
                        results.append(
                            {
                                "title": title,
                                "date": str(a.get("date") or "")[:16],
                                "summary": content,
                                "source": "东方财富资讯/研报",
                                "url": str(a.get("url") or ""),
                            }
                        )
        except Exception:
            pass

        # 2. Supplement/Fallback: Bing News RSS (covers global macro, Fed, gold, US indices)
        if len(results) < limit:
            try:
                bing_url = f"https://www.bing.com/news/search?q={urllib.parse.quote(q)}&format=rss"
                r = client.get(bing_url, headers={"User-Agent": HEADERS["User-Agent"]})
                if r.status_code == 200 and r.text.strip():
                    root = ET.fromstring(r.text)
                    for item in root.findall(".//item"):
                        title = _clean_txt(item.findtext("title"))
                        if not title or title in seen_titles:
                            continue
                        seen_titles.add(title)
                        desc = _clean_txt(item.findtext("description"))[:200]
                        pub = _clean_txt(item.findtext("pubDate"))[:25]
                        results.append(
                            {
                                "title": title,
                                "date": pub,
                                "summary": desc,
                                "source": "Bing财经新闻",
                                "url": _clean_txt(item.findtext("link")),
                            }
                        )
                        if len(results) >= limit:
                            break
            except Exception:
                pass

    return {
        "query": q,
        "count": len(results),
        "fetched_at": _now_cn().strftime("%Y-%m-%d %H:%M"),
        "results": results[:limit],
    }


_INDEX_PROXY_RULES = [
    ("科创板100", "sh000698", "科创100", 0.95),
    ("科创100", "sh000698", "科创100", 0.95),
    ("科创板50", "sh000688", "科创50", 0.95),
    ("科创50", "sh000688", "科创50", 0.95),
    ("创业板", "sz399006", "创业板指", 0.95),
    ("军工", "sh512660", "军工ETF", 0.95),
    ("半导体设备", "sz159558", "半导体设备ETF", 0.95),
    ("科创芯片", "sh588200", "科创芯片ETF", 0.95),
    ("半导体", "sh512480", "半导体ETF", 0.95),
    ("芯片", "sh512480", "半导体ETF", 0.95),
    ("机器人", "sh562500", "机器人ETF", 0.95),
    ("软件", "sh515230", "软件ETF", 0.95),
    ("电池", "sz159755", "电池ETF", 0.95),
    ("港股创新药", "sh513120", "港股创新药ETF", 0.95),
    ("创新药", "sz159992", "创新药ETF", 0.95),
    ("医疗器械", "sz159883", "医疗器械ETF", 0.95),
    ("券商", "sh512000", "券商ETF", 0.95),
    ("证券", "sh512000", "券商ETF", 0.95),
    ("红利低波", "sh512890", "红利低波ETF", 0.95),
    ("恒生科技", "sh513130", "恒生科技ETF", 0.95),
    ("沪深300", "sh000300", "沪深300", 0.95),
    ("中证500", "sh000905", "中证500", 0.95),
    ("中证1000", "sh000852", "中证1000", 0.95),
    ("中证红利", "sh000922", "中证红利", 0.95),
    ("红利", "sh000922", "中证红利", 0.95),
    ("上证50", "sh000016", "上证50", 0.95),
    ("北证50", "bj899050", "北证50", 0.95),
    ("煤炭", "sh515220", "煤炭ETF", 0.95),
    ("人工智能", "sz159819", "人工智能ETF", 0.95),
    ("消费电子", "sz159732", "消费电子ETF", 0.95),
    ("医药", "sh512010", "医药ETF", 0.95),
    ("光伏", "sh515790", "光伏ETF", 0.95),
    ("白酒", "sh512690", "酒ETF", 0.95),
    ("有色", "sh512400", "有色ETF", 0.95),
    ("通信", "sh515880", "通信ETF", 0.95),
    ("银行", "sh512800", "银行ETF", 0.95),
    ("黄金", "sh518880", "黄金ETF", 0.95),
]
_FUND_HOLDINGS_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_INTRADAY_EST_CACHE: Dict[str, Any] = {"ts": 0.0, "key": "", "data": {}}


def _match_proxy_rule(name: str) -> Optional[Tuple[str, str, float]]:
    nm = (name or "").upper()
    for kw, sym, label, ratio in _INDEX_PROXY_RULES:
        if kw.upper() in nm:
            return sym, label, ratio
    return None


def _get_fund_stock_profile(client: httpx.Client, code: str) -> Dict[str, Any]:
    now_ts = time.time()
    cached = _FUND_HOLDINGS_CACHE.get(code)
    if cached and (now_ts - cached[0] < 21600):
        return cached[1]
    profile: Dict[str, Any] = {"stocks": [], "ratio": 0.85}
    try:
        r = client.get(f"https://fund.eastmoney.com/pingzhongdata/{code}.js", headers=HEADERS, timeout=6.0)
        if r.status_code == 200:
            m_pos = re.search(r"stockCodesNew\s*=\s*(\[[^\]]*\])", r.text)
            if m_pos:
                raw_codes = json.loads(m_pos.group(1))
                qt_list = []
                for sc in raw_codes[:10]:
                    s = str(sc)
                    if s.startswith("1."):
                        qt_list.append("sh" + s[2:])
                    elif s.startswith("0."):
                        qt_list.append("sz" + s[2:])
                profile["stocks"] = qt_list
            m_sp = re.search(r"Data_fundSharesPositions\s*=\s*(\[.*?\]);", r.text, re.S)
            if m_sp:
                sp = json.loads(m_sp.group(1))
                if sp and isinstance(sp[-1], list) and len(sp[-1]) >= 2:
                    ratio_val = float(sp[-1][1] or 0) / 100.0
                    if 0.3 <= ratio_val <= 0.98:
                        profile["ratio"] = ratio_val
    except Exception:
        pass
    _FUND_HOLDINGS_CACHE[code] = (now_ts, profile)
    return profile


def estimate_cn_funds_intraday_batch(holdings: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Estimate intraday % change for cn_fund holdings that do not yet have today's official NAV."""
    now_cn = _now_cn()
    hhmm = now_cn.hour * 100 + now_cn.minute
    if now_cn.weekday() >= 5 or hhmm < 930:
        return {}

    candidates = [
        h
        for h in holdings
        if h.get("shares", 0) > 0
        and not h.get("price_is_today")
        and h.get("market") != "manual"
        and h.get("category") != "gold"
        and len("".join(ch for ch in str(h.get("code") or "") if ch.isdigit())) == 6
    ]
    if not candidates:
        return {}

    cache_key = ",".join(sorted(str(h["code"]) for h in candidates))
    now_ts = time.time()
    if _INTRADAY_EST_CACHE.get("key") == cache_key and (now_ts - float(_INTRADAY_EST_CACHE.get("ts") or 0.0) < 60.0):
        return dict(_INTRADAY_EST_CACHE.get("data") or {})

    plan: Dict[str, Dict[str, Any]] = {}
    all_qt_syms = set()
    with httpx.Client(timeout=8.0, follow_redirects=True) as client:
        for h in candidates:
            code = "".join(ch for ch in str(h["code"]) if ch.isdigit())
            proxy = _match_proxy_rule(h.get("name") or "")
            if proxy:
                sym, label, ratio = proxy
                plan[code] = {"mode": "proxy", "sym": sym, "label": label, "ratio": ratio}
                all_qt_syms.add(sym)
            else:
                prof = _get_fund_stock_profile(client, code)
                if prof["stocks"]:
                    plan[code] = {"mode": "stocks", "stocks": prof["stocks"], "ratio": prof["ratio"]}
                    all_qt_syms.update(prof["stocks"])

        if not all_qt_syms:
            return {}

        qt_pct: Dict[str, float] = {}
        try:
            sym_str = ",".join(sorted(all_qt_syms))
            resp = client.get(f"https://qt.gtimg.cn/q={sym_str}", headers=HEADERS, timeout=8.0)
            if resp.status_code == 200:
                for line in resp.text.splitlines():
                    m_var = re.match(r"v_(\w+)=\"([^\"]*)\"", line.strip())
                    if not m_var:
                        continue
                    sym_k, body = m_var.group(1), m_var.group(2)
                    parts = body.split("~")
                    if len(parts) > 32:
                        try:
                            qt_pct[sym_k] = float(parts[32] or 0)
                        except ValueError:
                            pass
        except Exception:
            pass

    upd_str = now_cn.strftime("%H:%M")
    out: Dict[str, Dict[str, Any]] = {}
    for code, spec in plan.items():
        if spec["mode"] == "proxy":
            raw_p = qt_pct.get(spec["sym"])
            if raw_p is None:
                continue
            est_pct = round(raw_p * spec["ratio"], 2)
            out[code] = {
                "est_day_pct": est_pct,
                "est_source": f"盘中估值·跟踪{spec['label']}",
                "est_updated_at": upd_str,
            }
        else:
            vals = [qt_pct[s] for s in spec["stocks"] if s in qt_pct]
            if not vals:
                continue
            avg_p = sum(vals) / len(vals)
            est_pct = round(avg_p * spec["ratio"], 2)
            out[code] = {
                "est_day_pct": est_pct,
                "est_source": f"盘中估值·{len(vals)}大重仓股",
                "est_updated_at": upd_str,
            }

    if out:
        _INTRADAY_EST_CACHE["ts"] = now_ts
        _INTRADAY_EST_CACHE["key"] = cache_key
        _INTRADAY_EST_CACHE["data"] = out
    return out
