import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from .db import (
    DATA_DIR,
    EQUITY_CATEGORIES,
    _today_cn_str,
    ensure_data_dir,
    get_all_settings_public,
    get_conn,
    list_accounts,
    list_allocation_targets,
    list_dca_plans,
    list_drafts,
    list_holdings,
    list_knowledge_cards,
    list_learning_logs,
    list_transactions,
    list_watchlist,
)

EMOTION_LABELS = {
    "calm": "冷静按计划",
    "dca": "机械定投",
    "fomo": "怕踏空追高",
    "panic": "恐慌割肉",
    "greedy": "贪婪加码",
}


def _compute_xirr(cashflows: List[Tuple[date, float]], min_days: int = 90) -> Optional[float]:
    if len(cashflows) < 2:
        return None
    if not (any(cf > 0 for _, cf in cashflows) and any(cf < 0 for _, cf in cashflows)):
        return None
    t0 = min(d for d, _ in cashflows)
    if max((d - t0).days for d, _ in cashflows) < min_days:
        return None

    def npv(rate: float) -> float:
        return sum(cf / ((1.0 + rate) ** ((d - t0).days / 365.0)) for d, cf in cashflows)

    low, high = -0.95, 10.0
    f_low, f_high = npv(low), npv(high)
    if f_low * f_high > 0:
        return None
    for _ in range(80):
        mid = (low + high) / 2.0
        f_mid = npv(mid)
        if abs(f_mid) < 1e-6:
            return round(mid * 100.0, 2)
        if f_low * f_mid <= 0:
            high, f_high = mid, f_mid
        else:
            low, f_low = mid, f_mid
    return round(((low + high) / 2.0) * 100.0, 2)


def _determine_stage(net_principal: float) -> Dict[str, Any]:
    if net_principal < 10_000:
        return {
            "level": 1,
            "name": "第1阶段 · 启蒙试水期",
            "range": "< 1万元",
            "recommended_equity_max": 35,
            "tip": "先学完 L1/L2 技巧卡，用固收+宽基熟悉基金波动，行业板块优先在模拟池练手。",
            "next_milestone": 10_000,
        }
    if net_principal < 50_000:
        return {
            "level": 2,
            "name": "第2阶段 · 稳步定投期",
            "range": "1万 ~ 5万元",
            "recommended_equity_max": 50,
            "tip": "坚持宽基月度定投 + 增量再平衡，逐步用 L3 四步法研究 1~2 个细分板块小额试水。",
            "next_milestone": 50_000,
        }
    if net_principal < 200_000:
        return {
            "level": 3,
            "name": "第3阶段 · 均衡配置期",
            "range": "5万 ~ 20万元",
            "recommended_equity_max": 60,
            "tip": "严守大类配比与单一行业板块上限，落实止盈纪律与定期小豆 AI 持仓体检。",
            "next_milestone": 200_000,
        }
    return {
        "level": 4,
        "name": "第4阶段 · 进阶成熟期",
        "range": "20万元以上",
        "recommended_equity_max": 70,
        "tip": "专注风险调整后收益、低相关性组合与长期复利纪律。",
        "next_milestone": None,
    }


def simulate_incremental_rebalance(new_cash: float) -> Dict[str, Any]:
    """Allocate ONLY new cash across the 4 buckets to move closest to target weights without selling."""
    new_cash = max(0.0, float(new_cash))
    summary = compute_portfolio_summary()
    future_total = summary["total_assets"] + new_cash

    deficits = []
    for a in summary["allocations"]:
        desired_val = future_total * (a["target_pct"] / 100.0)
        gap = max(0.0, desired_val - a["value"])
        deficits.append({"category": a["category"], "label": a["label"], "color": a["color"], "current_val": a["value"], "target_pct": a["target_pct"], "gap": gap})

    total_gap = sum(d["gap"] for d in deficits)
    plan = []
    for d in deficits:
        if new_cash <= 0:
            add_amt = 0.0
        elif total_gap > 0:
            add_amt = round(new_cash * (d["gap"] / total_gap), 2)
        else:
            add_amt = round(new_cash * (d["target_pct"] / 100.0), 2)
        after_val = round(d["current_val"] + add_amt, 2)
        after_pct = round((after_val / future_total * 100.0), 2) if future_total > 0 else 0.0
        plan.append(
            {
                "category": d["category"],
                "label": d["label"],
                "color": d["color"],
                "current_value": d["current_val"],
                "suggested_add": add_amt,
                "after_value": after_val,
                "after_pct": after_pct,
                "target_pct": d["target_pct"],
            }
        )

    return {
        "new_cash": round(new_cash, 2),
        "current_total": summary["total_assets"],
        "future_total": round(future_total, 2),
        "plan": plan,
        "overweight_sectors": [
            s for s in summary["sector_exposure"] if s["pct"] > summary["single_sector_max_pct"] and s["sector"] not in ("现金固收", "宽基大盘")
        ],
    }


def compute_portfolio_summary() -> Dict[str, Any]:
    accounts = list_accounts()
    holdings = list_holdings()
    targets = list_allocation_targets()
    txs = list_transactions(limit=2000)
    dca_plans = list_dca_plans()
    watchlist = list_watchlist()
    pending_drafts = list_drafts(status="pending")
    knowledge = list_knowledge_cards()
    settings = get_all_settings_public()

    track_cash = bool(settings.get("track_cash", False))
    raw_cash = sum(a["cash_balance"] for a in accounts)
    total_cash = raw_cash if track_cash else 0.0
    total_holdings_mv = sum(h["market_value"] for h in holdings)
    total_assets = round(total_cash + total_holdings_mv, 2)
    day_profit = round(sum(h["day_pnl"] for h in holdings), 2)

    net_principal = 0.0
    cashflows: List[Tuple[date, float]] = []
    realized_profit_total = 0.0
    emotion_stats: Dict[str, Dict[str, Any]] = {}

    for t in txs:
        act = t["action"]
        amt = float(t["amount"])
        fee = float(t["fee"])
        try:
            d_obj = date.fromisoformat(t["trade_date"])
        except ValueError:
            d_obj = date.today()

        if act == "deposit":
            net_principal += amt
            cashflows.append((d_obj, -amt))
        elif act == "withdraw":
            net_principal -= amt
            cashflows.append((d_obj, amt))
        elif act == "buy" and int(t["as_new_principal"]) == 1:
            net_principal += amt + fee
            cashflows.append((d_obj, -(amt + fee)))

        if act in ("sell", "dividend", "interest"):
            realized_profit_total += float(t["realized_pnl"])

        if act in ("buy", "sell"):
            emo = t["emotion"] or "calm"
            bucket = emotion_stats.setdefault(
                emo,
                {
                    "emotion": emo,
                    "label": EMOTION_LABELS.get(emo, emo),
                    "count": 0,
                    "buy_amount": 0.0,
                    "sell_amount": 0.0,
                    "realized_pnl": 0.0,
                },
            )
            bucket["count"] += 1
            if act == "buy":
                bucket["buy_amount"] = round(bucket["buy_amount"] + amt, 2)
            else:
                bucket["sell_amount"] = round(bucket["sell_amount"] + amt, 2)
                bucket["realized_pnl"] = round(bucket["realized_pnl"] + float(t["realized_pnl"]), 2)

    net_principal = round(max(0.0, net_principal), 2)
    total_profit = round(total_assets - net_principal, 2)
    total_return_pct = round((total_profit / net_principal * 100.0), 2) if net_principal > 0 else 0.0
    holding_span_days = 0
    if cashflows:
        earliest_cf = min(d for d, _ in cashflows)
        holding_span_days = max(0, (date.today() - earliest_cf).days)
    if total_assets > 0:
        cashflows.append((date.today(), total_assets))
    xirr_pct = _compute_xirr(cashflows, min_days=90)

    # 4-Bucket Allocation
    cat_values: Dict[str, float] = {t["category"]: 0.0 for t in targets}
    if track_cash:
        cat_values["cash_fixed"] = cat_values.get("cash_fixed", 0.0) + total_cash
    for h in holdings:
        c = h["category"]
        cat_values[c] = cat_values.get(c, 0.0) + h["market_value"]

    allocation_breakdown = []
    equity_value = 0.0
    for t in targets:
        c = t["category"]
        val = round(cat_values.get(c, 0.0), 2)
        if not track_cash and c == "cash_fixed" and val <= 0:
            continue
        if c in EQUITY_CATEGORIES:
            equity_value += val
        actual_pct = round((val / total_assets * 100.0), 2) if total_assets > 0 else 0.0
        target_pct = float(t["target_pct"])
        max_pct = float(t["max_pct"])
        diff_pct = round(actual_pct - target_pct, 2)
        rebalance_amount = round((target_pct / 100.0) * total_assets - val, 2) if total_assets > 0 else 0.0
        allocation_breakdown.append(
            {
                "category": c,
                "label": t["label"],
                "color": t["color"],
                "value": val,
                "actual_pct": actual_pct,
                "target_pct": target_pct,
                "max_pct": max_pct,
                "diff_pct": diff_pct,
                "rebalance_amount": rebalance_amount,
            }
        )

    # Sub-sector exposure breakdown (能源, PCB/算力电子, 红利低波, 黄金, etc.)
    sector_map: Dict[str, Dict[str, Any]] = {}
    if total_cash > 0:
        sector_map["现金固收"] = {"sector": "现金固收", "value": total_cash, "count": 0}
    for h in holdings:
        if h["shares"] <= 0:
            continue
        sec = h["sector"] or "其他主题"
        node = sector_map.setdefault(sec, {"sector": sec, "value": 0.0, "count": 0})
        node["value"] += h["market_value"]
        node["count"] += 1

    single_sector_max = float(settings["single_sector_max_pct"])
    sector_exposure = []
    for sec, node in sorted(sector_map.items(), key=lambda kv: kv[1]["value"], reverse=True):
        pct = round((node["value"] / total_assets * 100.0), 2) if total_assets > 0 else 0.0
        is_theme_over = sec not in ("现金固收", "宽基大盘", "大盘宽基") and pct > single_sector_max
        sector_exposure.append(
            {
                "sector": sec,
                "value": round(node["value"], 2),
                "pct": pct,
                "holdings_count": node["count"],
                "over_limit": is_theme_over,
            }
        )

    equity_ratio = round((equity_value / total_assets * 100.0), 2) if total_assets > 0 else 0.0
    risk_limit = float(settings["risk_max_equity_pct"])
    stage = _determine_stage(net_principal)

    with get_conn() as conn:
        snaps = [dict(r) for r in conn.execute("SELECT * FROM daily_snapshots ORDER BY snap_date ASC").fetchall()]

    max_drawdown_pct = 0.0
    peak_nav = 0.0
    for s in snaps:
        nav = float(s["unit_nav"])
        if nav > peak_nav:
            peak_nav = nav
        if peak_nav > 0:
            max_drawdown_pct = max(max_drawdown_pct, (peak_nav - nav) / peak_nav * 100.0)
    max_drawdown_pct = round(max_drawdown_pct, 2)

    # Smart Alerts
    alerts: List[Dict[str, str]] = []
    if total_assets > 0 and equity_ratio > risk_limit:
        alerts.append(
            {
                "level": "warning",
                "title": "权益仓位超出阶段护栏",
                "detail": f"当前宽基+行业基金占比 {equity_ratio}%，高于设定上限 {risk_limit}%，建议下笔新钱优先补固收或黄金。",
            }
        )
    for sec_item in sector_exposure:
        if sec_item["over_limit"]:
            alerts.append(
                {
                    "level": "warning",
                    "title": f"单一细分板块【{sec_item['sector']}】偏重",
                    "detail": f"当前占比 {sec_item['pct']}%（超过单板块警戒线 {single_sector_max}%），注意防范单一赛道回调风险。",
                }
            )
    for w in watchlist:
        if w["hit_target"] and w["status"] != "entered":
            alerts.append(
                {
                    "level": "info",
                    "title": f"🎯 观察池【{w['name']}】已到目标进场价",
                    "detail": f"最新价 {w['current_price']} ≤ 目标价 {w['target_entry_price']}，可前往仓库核对闯关条件后考虑小额试水。",
                }
            )
    for h in holdings:
        if h["shares"] <= 0:
            continue
        if h["stop_profit_pct"] is not None and h["unrealized_pnl_pct"] >= float(h["stop_profit_pct"]):
            alerts.append(
                {
                    "level": "info",
                    "title": f"{h['name']} 达到目标止盈线",
                    "detail": f"当前浮盈 +{h['unrealized_pnl_pct']}%（目标线 {h['stop_profit_pct']}%），可考虑分批落袋到固收。",
                }
            )
        if h["stop_loss_pct"] is not None and h["unrealized_pnl_pct"] <= -abs(float(h["stop_loss_pct"])):
            alerts.append(
                {
                    "level": "danger",
                    "title": f"{h['name']} 触发回撤警报",
                    "detail": f"当前浮亏 {h['unrealized_pnl_pct']}%（警报线 -{abs(float(h['stop_loss_pct']))}%），请先用「基本面三问」冷静复盘。",
                }
            )

    due_dca = [p for p in dca_plans if p["is_due"]]

    return {
        "as_of": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "track_cash": track_cash,
        "total_assets": total_assets,
        "total_cash": round(total_cash, 2),
        "total_holdings_value": round(total_holdings_mv, 2),
        "net_principal": net_principal,
        "total_profit": total_profit,
        "total_return_pct": total_return_pct,
        "day_profit": day_profit,
        "realized_profit": round(realized_profit_total, 2),
        "xirr_pct": xirr_pct,
        "xirr_min_days": 90,
        "holding_span_days": holding_span_days,
        "max_drawdown_pct": max_drawdown_pct,
        "equity_ratio": equity_ratio,
        "risk_max_equity_pct": risk_limit,
        "single_sector_max_pct": single_sector_max,
        "stage": stage,
        "monthly_budget": settings["monthly_budget"],
        "investor_goal": settings["investor_goal"],
        "allocations": allocation_breakdown,
        "sector_exposure": sector_exposure,
        "emotion_stats": list(emotion_stats.values()),
        "alerts": alerts,
        "due_dca_plans": due_dca,
        "pending_drafts_count": len(pending_drafts),
        "today_lesson": knowledge["today_card"],
        "knowledge_stats": knowledge["stats"],
        "snapshots": snaps,
        "holdings_count": sum(1 for h in holdings if h["shares"] > 0),
        "watchlist_count": len(watchlist),
    }


def _principal_as_of(txs: List[Dict[str, Any]], as_of_date: str) -> float:
    net_p = 0.0
    for t in txs:
        td = str(t.get("trade_date") or "")[:10]
        if td and td > as_of_date:
            continue
        act = t["action"]
        amt = float(t["amount"])
        fee = float(t["fee"])
        if act == "deposit":
            net_p += amt
        elif act == "withdraw":
            net_p -= amt
        elif act == "buy" and int(t["as_new_principal"]) == 1:
            net_p += amt + fee
    return round(max(0.0, net_p), 2)


def record_today_snapshot() -> Dict[str, Any]:
    summary = compute_portfolio_summary()
    today_str = _today_cn_str()
    total_assets = summary["total_assets"]
    net_principal = summary["net_principal"]
    txs = list_transactions(limit=5000)
    holdings = list_holdings()
    any_today_price = any(h.get("price_is_today") for h in holdings)

    with get_conn() as conn:
        # 1. Reconcile any historical snapshots affected by backdated/edited transactions
        hist_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_snapshots WHERE snap_date < ? ORDER BY snap_date ASC",
                (today_str,),
            ).fetchall()
        ]
        prev_nav_chain = 1.0
        prev_units_chain = 0.0
        prev_p_chain = 0.0
        for row in hist_rows:
            s_date = row["snap_date"]
            true_p = _principal_as_of(txs, s_date)
            stored_p = round(float(row["net_principal"]), 2)
            adj_assets = round(float(row["total_assets"]) + (true_p - stored_p), 2)
            adj_profit = round(adj_assets - true_p, 2)
            if prev_units_chain <= 0:
                u_nav = round(adj_assets / true_p, 4) if true_p > 0 else 1.0
                n_units = round(adj_assets / u_nav, 4) if u_nav > 0 else 0.0
            else:
                d_p = true_p - prev_p_chain
                n_units = max(0.0, prev_units_chain + (d_p / (prev_nav_chain or 1.0)))
                u_nav = round(adj_assets / n_units, 4) if n_units > 0 else 1.0

            if (
                abs(true_p - stored_p) > 0.005
                or abs(u_nav - float(row["unit_nav"])) > 0.0001
                or abs(n_units - float(row["nav_units"])) > 0.001
            ):
                conn.execute(
                    """
                    UPDATE daily_snapshots
                    SET total_assets=?, net_principal=?, total_profit=?, unit_nav=?, nav_units=?
                    WHERE snap_date=?
                    """,
                    (adj_assets, true_p, adj_profit, u_nav, round(n_units, 4), s_date),
                )
            prev_nav_chain = u_nav
            prev_units_chain = n_units
            prev_p_chain = true_p

        # 2. On weekends without any live price update or new principal change, avoid creating bogus weekend day_profit rows
        try:
            is_weekend = date.fromisoformat(today_str).weekday() >= 5
        except ValueError:
            is_weekend = False
        if is_weekend and not any_today_price and hist_rows and abs(net_principal - prev_p_chain) < 0.01:
            existing_today = conn.execute("SELECT * FROM daily_snapshots WHERE snap_date = ?", (today_str,)).fetchone()
            if not existing_today:
                return dict(conn.execute("SELECT * FROM daily_snapshots ORDER BY snap_date DESC LIMIT 1").fetchone())

        if prev_units_chain <= 0:
            unit_nav = round(total_assets / net_principal, 4) if net_principal > 0 else 1.0
            nav_units = round(total_assets / unit_nav, 4) if unit_nav > 0 else 0.0
        else:
            delta_p = net_principal - prev_p_chain
            nav_units = max(0.0, prev_units_chain + (delta_p / (prev_nav_chain or 1.0)))
            unit_nav = round(total_assets / nav_units, 4) if nav_units > 0 else 1.0

        conn.execute(
            """
            INSERT OR REPLACE INTO daily_snapshots(
                snap_date, total_assets, net_principal, total_profit, day_profit, unit_nav, nav_units, equity_ratio
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                today_str,
                total_assets,
                net_principal,
                summary["total_profit"],
                summary["day_profit"],
                unit_nav,
                round(nav_units, 4),
                summary["equity_ratio"],
            ),
        )
        return dict(conn.execute("SELECT * FROM daily_snapshots WHERE snap_date = ?", (today_str,)).fetchone())


def export_ai_analysis_bundle() -> Dict[str, Any]:
    """Generate a clean, Fact-Only JSON + Markdown portfolio snapshot for external AI analysis."""
    from .market import estimate_cn_funds_intraday_batch

    ensure_data_dir()
    summary = compute_portfolio_summary()
    holdings = [h for h in list_holdings() if h["shares"] > 0]
    watchlist = list_watchlist()
    txs = list_transactions(limit=200)

    est_map = estimate_cn_funds_intraday_batch(holdings)
    confirmed_cnt = sum(1 for h in holdings if h.get("price_is_today"))
    est_cnt = 0
    for h in holdings:
        code_digits = "".join(ch for ch in str(h.get("code") or "") if ch.isdigit())
        est = est_map.get(code_digits)
        if est and not h.get("price_is_today"):
            est_cnt += 1
            h["est_day_pct"] = float(est["est_day_pct"])
            h["est_day_pnl"] = round(float(h["market_value"]) * h["est_day_pct"] / 100.0, 2)
            h["est_source"] = est["est_source"]
            h["est_updated_at"] = est["est_updated_at"]
        else:
            h["est_day_pct"] = None
            h["est_day_pnl"] = None
            h["est_source"] = None
            h["est_updated_at"] = None

    nav_status_line = f"官方已确认 {confirmed_cnt}/{len(holdings)}" + (f"（含盘中估值 {est_cnt} 只）" if est_cnt > 0 else "")
    total_label = "总资产" if summary.get("track_cash") else "当前在投总市值"
    total_assets = max(0.0, float(summary["total_assets"] or 0.0))

    bundle = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "schema": "fact_only_v2",
        "nav_status": {
            "confirmed_today": confirmed_cnt,
            "intraday_estimated": est_cnt,
            "total_holdings": len(holdings),
            "label": nav_status_line,
        },
        "summary": {
            "as_of": summary["as_of"],
            "track_cash": summary.get("track_cash", False),
            "total_assets": summary["total_assets"],
            "total_holdings_value": summary["total_holdings_value"],
            "total_cash": summary["total_cash"] if summary.get("track_cash") else None,
            "net_principal": summary["net_principal"],
            "total_profit": summary["total_profit"],
            "total_return_pct": summary["total_return_pct"],
            "day_profit_confirmed": summary["day_profit"],
            "holding_span_days": summary.get("holding_span_days", 0),
            "xirr_pct": summary["xirr_pct"],
            "max_drawdown_pct": summary["max_drawdown_pct"],
        },
        "holdings": holdings,
        "transactions": txs,
        "watchlist": watchlist,
    }

    json_path = DATA_DIR / "ai_portfolio_snapshot.json"
    md_path = DATA_DIR / "ai_portfolio_report.md"
    json_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    xirr_text = (
        f"{summary['xirr_pct']:+.2f}%"
        if summary["xirr_pct"] is not None
        else f"持有期较短，暂不年化（已持有 {summary.get('holding_span_days', 0)} 天，满 {summary.get('xirr_min_days', 90)} 天后统计）"
    )

    lines = [
        f"# 投资账户事实快照 ({bundle['generated_at']})",
        "",
        "## 1. 账户总览",
        f"- **估值状态**: {nav_status_line}",
        f"- **{total_label}**: ¥{summary['total_assets']:,.2f}"
        + (f"（含闲置现金 ¥{summary['total_cash']:,.2f}）" if summary.get("track_cash") else "（未纳入银行卡/活期现金）"),
        f"- **累计净投入本金**: ¥{summary['net_principal']:,.2f}",
        f"- **累计总盈亏**: ¥{summary['total_profit']:+,.2f}（{summary['total_return_pct']:+.2f}%）",
        f"- **历史最大回撤**: {summary['max_drawdown_pct']}% | **XIRR 年化**: {xirr_text}",
        "",
        "## 2. 当前持仓明细",
        "| 代码 | 名称 | 一级分类 | 二级属性标签 | 持有量 | 摊薄成本 | 最新净值/状态 | 市值 | 持仓盈亏 | 占比 | 持有天数 / 7天赎回状态 | 备注 |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | :--- | ---: | ---: | ---: | :--- | :--- |",
    ]
    for h in holdings:
        weight = (h["market_value"] / total_assets * 100.0) if total_assets > 0 else 0.0
        if h.get("price_is_today"):
            nav_cell = f"{h['current_price']:.4f} (官方确认 {h['price_date'][5:]})"
        elif h.get("est_day_pct") is not None:
            nav_cell = f"{h['current_price']:.4f} (昨收{h['price_date'][5:]} · 盘中估值{h['est_day_pct']:+.2f}%)"
        else:
            nav_cell = f"{h['current_price']:.4f} ({h['price_date'][5:] or '-'})"

        h_days = h.get("holding_days")
        if h["unit_label"] == "份" and h_days is not None:
            if (h.get("locked_7d_shares") or 0) > 0.01:
                hold_cell = f"{h_days}天 · 满7天 {h['free_7d_shares']:.2f}份 / 待满 {h['locked_7d_shares']:.2f}份({str(h.get('next_free_7d_date') or '')[5:]}起免)"
            else:
                hold_cell = f"{h_days}天 · 已满7天({h['shares']:.2f}份免赎回费)"
        elif h_days is not None:
            hold_cell = f"{h_days}天"
        else:
            hold_cell = "-"

        sub_tag_cell = (h.get("sub_tags") or "").strip() or "-"
        note_cell = (h.get("thesis") or "").strip()
        lines.append(
            f"| {h['code']} | {h['name']} | {h['sector']} | {sub_tag_cell} | "
            f"{h['shares']:.2f}{h['unit_label']} | {h['avg_cost']:.4f} | {nav_cell} | "
            f"¥{h['market_value']:,.2f} | ¥{h['unrealized_pnl']:+,.2f} ({h['unrealized_pnl_pct']:+.2f}%) | "
            f"{weight:.1f}% | {hold_cell} | {note_cell} |"
        )

    lines += [
        "",
        "## 3. 交易流水明细",
        "| 日期 | 方向 | 代码与名称 | 成交金额 | 确认份额 | 成交单价 | 手续费 | 备注 |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for t in txs[:50]:
        target = f"{t['holding_name']} ({t['holding_code']})" if t["holding_code"] else t["account_name"]
        user_note = (t.get("reason") or "").strip()
        lines.append(
            f"| {t['trade_date']} | {t['action'].upper()} | {target} | ¥{t['amount']:,.2f} | "
            f"{t['shares']:.2f} | {t['price']:.4f} | ¥{t['fee']:.2f} | {user_note} |"
        )

    if watchlist:
        lines += [
            "",
            "## 4. 自选观察池",
            "| 代码 | 官方名称 | 一级分类 | 近1年涨跌幅 | 近1年最大回撤 | 近1年估值分位 |",
            "| :--- | :--- | :--- | ---: | ---: | ---: |",
        ]
        for w in watchlist:
            yr = f"{w['year_return_pct']:+.1f}%" if w["year_return_pct"] is not None else "-"
            dd = f"-{w['year_max_drawdown_pct']:.1f}%" if w["year_max_drawdown_pct"] is not None else "-"
            pc = f"{w['year_percentile']:.0f}%" if w["year_percentile"] is not None else "-"
            lines.append(f"| {w['code']} | {w['name']} | {w['sector']} | {yr} | {dd} | {pc} |")

    prompt_text = (
        "以下是我最新的纯事实账户快照（不买个股，仅投资基金/固收/黄金）。\n"
        "请基于客观数据为我做深度分析：\n"
        "1. 评估当前资产结构、细分板块集中度与真实波动风险（区分大盘宽基与双创高波动宽基）；\n"
        "2. 指出当前持仓与观察池的潜在重叠或盲区；\n"
        "3. 结合当前市场环境与我的持有期，给出客观、可执行的后续观察与分批配置建议。"
    )

    md_content = "\n".join(lines)
    md_path.write_text(md_content, encoding="utf-8")

    return {
        "json_path": str(json_path),
        "markdown_path": str(md_path),
        "markdown": md_content,
        "recommended_prompt": prompt_text,
        "generated_at": bundle["generated_at"],
    }
