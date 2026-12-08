import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from .db import (
    DATA_DIR,
    EQUITY_CATEGORIES,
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


def _compute_xirr(cashflows: List[Tuple[date, float]]) -> Optional[float]:
    if len(cashflows) < 2:
        return None
    if not (any(cf > 0 for _, cf in cashflows) and any(cf < 0 for _, cf in cashflows)):
        return None
    t0 = min(d for d, _ in cashflows)
    if max((d - t0).days for d, _ in cashflows) < 7:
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

    total_cash = sum(a["cash_balance"] for a in accounts)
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
    if total_assets > 0:
        cashflows.append((date.today(), total_assets))
    xirr_pct = _compute_xirr(cashflows)

    # 4-Bucket Allocation
    cat_values: Dict[str, float] = {t["category"]: 0.0 for t in targets}
    cat_values["cash_fixed"] = cat_values.get("cash_fixed", 0.0) + total_cash
    for h in holdings:
        c = h["category"]
        cat_values[c] = cat_values.get(c, 0.0) + h["market_value"]

    allocation_breakdown = []
    equity_value = 0.0
    for t in targets:
        c = t["category"]
        val = round(cat_values.get(c, 0.0), 2)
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
        is_theme_over = sec not in ("现金固收", "宽基大盘") and pct > single_sector_max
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
        "total_assets": total_assets,
        "total_cash": round(total_cash, 2),
        "total_holdings_value": round(total_holdings_mv, 2),
        "net_principal": net_principal,
        "total_profit": total_profit,
        "total_return_pct": total_return_pct,
        "day_profit": day_profit,
        "realized_profit": round(realized_profit_total, 2),
        "xirr_pct": xirr_pct,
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


def record_today_snapshot() -> Dict[str, Any]:
    summary = compute_portfolio_summary()
    today_str = date.today().isoformat()
    total_assets = summary["total_assets"]
    net_principal = summary["net_principal"]

    with get_conn() as conn:
        prev = conn.execute(
            "SELECT * FROM daily_snapshots WHERE snap_date < ? ORDER BY snap_date DESC LIMIT 1",
            (today_str,),
        ).fetchone()
        if not prev or float(prev["nav_units"]) <= 0:
            unit_nav = round(total_assets / net_principal, 4) if net_principal > 0 else 1.0
            nav_units = round(total_assets / unit_nav, 4) if unit_nav > 0 else 0.0
        else:
            prev_nav = float(prev["unit_nav"]) or 1.0
            prev_units = float(prev["nav_units"])
            delta_p = net_principal - float(prev["net_principal"])
            nav_units = max(0.0, prev_units + (delta_p / prev_nav))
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
    """Generate structured JSON + Markdown portfolio & learning dossier for Xiaodou AI."""
    ensure_data_dir()
    summary = compute_portfolio_summary()
    holdings = [h for h in list_holdings() if h["shares"] > 0]
    watchlist = list_watchlist()
    txs = list_transactions(limit=200)
    dca_plans = list_dca_plans()
    knowledge = list_knowledge_cards()
    logs = list_learning_logs(limit=30)
    rebal = simulate_incremental_rebalance(summary["monthly_budget"])

    bundle = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "个人理财成长仓库分析数据包（供小豆 AI 持仓体检、行为复盘、下月加仓建议与定制新知识投喂使用）",
        "summary": summary,
        "holdings": holdings,
        "watchlist": watchlist,
        "dca_plans": dca_plans,
        "next_month_incremental_rebalance": rebal,
        "knowledge_progress": knowledge["stats"],
        "recent_transactions": txs,
        "learning_logs": logs,
    }

    json_path = DATA_DIR / "ai_portfolio_snapshot.json"
    md_path = DATA_DIR / "ai_portfolio_report.md"
    json_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 个人理财成长仓库体检报告 ({bundle['generated_at']})",
        "",
        "## 1. 资金阶段、学习进度与核心指标",
        f"- **投资阶段**: {summary['stage']['name']}（{summary['stage']['range']}）",
        f"- **技能学习进度**: 已掌握 {knowledge['stats']['mastered']} / {knowledge['stats']['total']} 节技巧课（{knowledge['stats']['progress_pct']}%）",
        f"- **总资产**: ¥{summary['total_assets']:,.2f}（闲置现金 ¥{summary['total_cash']:,.2f}，持仓市值 ¥{summary['total_holdings_value']:,.2f}）",
        f"- **累计净投入本金**: ¥{summary['net_principal']:,.2f}",
        f"- **累计总盈亏**: ¥{summary['total_profit']:+,.2f}（{summary['total_return_pct']:+.2f}%）",
        f"- **XIRR 真实年化**: {summary['xirr_pct'] if summary['xirr_pct'] is not None else '样本不足(需满7天)'}% | **最大回撤**: {summary['max_drawdown_pct']}%",
        f"- **权益类仓位**: {summary['equity_ratio']}%（上限 {summary['risk_max_equity_pct']}%）| **单板块上限**: {summary['single_sector_max_pct']}%",
        "",
        "## 2. 四大类配置 & 下月增量再平衡测算（新投入 ¥" + f"{summary['monthly_budget']:,.0f}）",
        "| 资产大类 | 当前市值 | 实际占比 | 目标占比 | 建议新投入分配 | 投入后占比 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    alloc_map = {a["category"]: a for a in summary["allocations"]}
    for p in rebal["plan"]:
        cur_pct = alloc_map.get(p["category"], {}).get("actual_pct", 0)
        lines.append(
            f"| {p['label']} | ¥{p['current_value']:,.2f} | {cur_pct}% | {p['target_pct']}% | ¥{p['suggested_add']:,.2f} | {p['after_pct']}% |"
        )

    lines += [
        "",
        "## 3. 细分板块敞口透视（防隐藏集中度风险）",
        "| 细分板块 | 当前金额 | 占总资产 | 基金数 | 风险状态 |",
        "| :--- | ---: | ---: | ---: | :--- |",
    ]
    for s in summary["sector_exposure"]:
        flag = "⚠️ 超单板块上限" if s["over_limit"] else "正常"
        lines.append(f"| {s['sector']} | ¥{s['value']:,.2f} | {s['pct']}% | {s['holdings_count']} | {flag} |")

    lines += [
        "",
        "## 4. 正式持仓明细（含建仓逻辑）",
        "| 代码 | 名称 | 板块 | 持有量 | 成本 | 现价 | 盈亏 | 建仓核心逻辑 |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for h in holdings:
        lines.append(
            f"| {h['code']} | {h['name']} | {h['sector']} | {h['shares']:.2f}{h['unit_label']} | {h['avg_cost']:.4f} | {h['current_price']:.4f} | ¥{h['unrealized_pnl']:+,.2f} ({h['unrealized_pnl_pct']:+.2f}%) | {h['thesis'] or '未填'} |"
        )

    if watchlist:
        lines += [
            "",
            "## 5. 板块研学与模拟观察池（待进场评估）",
            "| 板块 | 代表基金 | 周期属性 | 近1年涨跌 | 近1年最大回撤 | 近1年分位 | 模拟盈亏 | 状态 |",
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
        for w in watchlist:
            yr = f"{w['year_return_pct']:+.1f}%" if w["year_return_pct"] is not None else "-"
            dd = f"-{w['year_max_drawdown_pct']:.1f}%" if w["year_max_drawdown_pct"] is not None else "-"
            pc = f"{w['year_percentile']:.0f}%" if w["year_percentile"] is not None else "-"
            sim = f"{w['sim_pnl_pct']:+.2f}%" if w["sim_pnl_pct"] is not None else "未开启"
            lines.append(
                f"| {w['sector']} | {w['name']}({w['code']}) | {w['cycle_type']} | {yr} | {dd} | {pc} | {sim} | {w['status']} |"
            )

    lines += ["", "## 6. 交易心态行为统计"]
    for e in summary["emotion_stats"]:
        lines.append(
            f"- **{e['label']}**: {e['count']} 笔 | 买入 ¥{e['buy_amount']:,.2f} | 卖出 ¥{e['sell_amount']:,.2f} | 已实现 ¥{e['realized_pnl']:+,.2f}"
        )

    lines += ["", "## 7. 近期交易与复盘记录（最近 15 笔）"]
    for t in txs[:15]:
        emo_label = EMOTION_LABELS.get(t["emotion"], t["emotion"])
        target = f"{t['holding_name']}({t['holding_code']})" if t["holding_code"] else t["account_name"]
        lines.append(
            f"- [{t['trade_date']}] **{t['action'].upper()}** {target} ¥{t['amount']:,.2f} | 心态:{emo_label} | 理由:{t['reason'] or '无'} | 复盘:{t['lesson'] or '待补'}"
        )

    if logs:
        lines += ["", "## 8. 学习日记"]
        for lg in logs[:8]:
            lines.append(f"- **[{lg['log_date']}] {lg['title']}**：{lg['content']}")

    prompt_text = (
        "请你作为我的个人理财教练，读取我最新的仓库报告（`wealth_pilot/data/ai_portfolio_report.md` 或下方内容），帮我完成 4 件事：\n"
        "1. 【持仓体检】评估我目前四大类和细分板块的集中度风险，找出潜在软肋；\n"
        "2. 【行为复盘】根据我的心态标签和交易理由，指出我在操作中存在哪些行为偏差；\n"
        f"3. 【下月加仓方案】我下月计划新投入 ¥{summary['monthly_budget']:.0f}，结合增量再平衡测算和观察池标的近1年分位，给出稳健的分批定投/加仓建议（不盲目追高）；\n"
        "4. 【新知识技巧投喂】根据我当前最薄弱的 1 个环节，给我写 1 张 3 分钟就能读懂的实战技巧卡（含人话原理、实操动作、1道自测题），不要盲目推荐新基金代码。"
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
