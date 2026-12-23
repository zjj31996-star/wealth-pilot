import json
import threading
import time
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .analytics import (
    compute_portfolio_summary,
    export_ai_analysis_bundle,
    record_today_snapshot,
    simulate_incremental_rebalance,
)
from .db import (
    append_ai_message,
    clean_asset_name,
    create_ai_job,
    create_db_backup,
    create_draft,
    create_knowledge_card,
    create_or_get_holding,
    create_watchlist_item,
    finish_ai_job,
    get_ai_jobs_status,
    get_or_create_account_by_name,
    get_setting,
    list_accounts,
    list_ai_messages,
    list_dca_plans,
    list_drafts,
    list_holdings,
    list_knowledge_cards,
    list_transactions,
    list_watchlist,
    record_ai_usage,
    record_transaction,
    update_holding_meta,
    update_watchlist_item,
)
from .market import estimate_cn_funds_intraday_batch, fetch_1y_risk_stats, lookup_quote, search_financial_news, sync_all_prices

SYSTEM_PROMPT = """你是 WealthPilot（个人理财成长仓库）的内置 AI 理财教练与数据管家。
用户的核心目标：不买个股，聚焦国内四大类资产（现金与稳健固收 cash_fixed、宽基与稳健指数 broad_index、行业与主题基金 sector_theme、黄金避险 gold），一边学习理财知识与技巧，一边按纪律逐步加大投入。

操作准则：
1. 涉及用户持仓、账户、收益、板块占比、观察池时，必须先调用 `get_portfolio_overview` 读取真实数据，绝不凭空编造数字。**盘中口径铁律**：当 `summary.has_intraday_est` 为 true 时，`summary.day_profit` 仅统计了当日已出官方价/实时金价的标的，未包含尚未出净值的场外基金；汇报今日涨跌时必须优先引用全组合盘中预估 `summary.est_day_profit`（及 `est_day_profit_pct`）与单只基金的 `est_day_pct`/`est_day_pnl`，严禁把仅含黄金的 `day_profit` 误当成全组合今日全部盈亏！
2. 当用户发来支付宝/天天基金/券商/招行交易或持仓截图，或口头让你记一笔账时：
   - 稳妥模式下优先调用 `create_transaction_drafts` 写入「待核对草稿箱」，让用户核对小数点后一键确认入账；
   - 如果用户明确说“直接帮我入账”或“直接改好持仓份额/金价”，则调用 `edit_holding` 或 `record_official_transaction`（系统会自动先做数据库快照备份）；
   - **记账数据校对与纯净原则**：导入已有持仓时，`amount` 必须填**投入本金成本（份额 × 成本单价）**而不是当前市值；`category="sector_theme"` 必须填对应具体细分行业（如 `PCB/算力电子`、`能源`、`医药健康`），创业板/科创50/科创100 等双创宽基必须归入 `成长宽基(双创)`，大盘蓝筹才归入 `大盘宽基`；若截图未显示6位基金代码，必须先用 `lookup_fund_quote` 核对代码对应的官方名称；**严禁在 `thesis` 或 `reason` 备注中写入动态的“当前市值”或“AI导入”等系统元数据**（除非用户主动说明理由，否则留空）；当日 15:00 前新申购尚未确认份额的场外基金，请用最新净值反算预估份额并注明待 T+1 校准。
3. 授人以渔：用户不了解某个新板块（如能源、PCB、有色等）时，不要直接喊单买基金，而是调用 `add_sector_watchlist` 为其建立《板块研学卡》（讲清产业链、周期属性、2~3个观察硬指标、主要风险，并自动触发近1年最大回撤与分位排雷）。
4. 当用户想要学习新知识/技巧，或你在体检中发现用户存在明显短板（如追高心态、集中度偏高）时，可调用 `push_knowledge_card` 往「技巧成长学院」推送一张 3 分钟实战技巧卡。
5. 回复简洁、结构清晰、有温度，使用中文，标注关键风险提示（不构成收益承诺）。"""

TOOL_SCHEMAS = [
    {
        "name": "get_portfolio_overview",
        "description": "获取用户当前完整的真实理财仓库数据：总资产、本金、XIRR、四大类配置、细分板块敞口、全部账户、持仓明细(含ID)、观察池、定投计划、待核对草稿、近期交易与学习进度。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "create_transaction_drafts",
        "description": "将识别自截图或用户口述的1笔或多笔交易写入「待核对草稿箱」，供用户在界面确认后入账。",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "description": "待入草稿箱的交易列表",
                    "items": {
                        "type": "object",
                        "properties": {
                            "trade_date": {"type": "string", "description": "YYYY-MM-DD，默认今天"},
                            "account_name": {"type": "string", "description": "账户名，如 支付宝/天天基金、东方财富、招商银行"},
                            "holding_code": {"type": "string", "description": "6位基金/ETF代码或自定义如 GOLD_ACC"},
                            "holding_name": {"type": "string", "description": "基金/标的名称"},
                            "category": {"type": "string", "enum": ["cash_fixed", "broad_index", "sector_theme", "gold"]},
                            "sector": {"type": "string", "description": "细分板块，如 现金固收、宽基大盘、红利低波、能源、PCB/算力电子、黄金贵金属"},
                            "market": {"type": "string", "enum": ["cn_fund", "cn_etf", "manual"]},
                            "unit_label": {"type": "string", "enum": ["份", "克"]},
                            "action": {"type": "string", "enum": ["buy", "sell", "deposit", "withdraw", "dividend", "interest"]},
                            "amount": {"type": "number", "description": "总金额（元）"},
                            "shares": {"type": "number", "description": "份额或克数，可为0由单价反算"},
                            "price": {"type": "number", "description": "成交单价/净值/元每克"},
                            "fee": {"type": "number", "description": "手续费"},
                            "reason": {"type": "string", "description": "买入/操作理由"},
                            "emotion": {"type": "string", "enum": ["calm", "dca", "fomo", "panic", "greedy"]},
                        },
                        "required": ["holding_name", "action", "amount"],
                    },
                }
            },
            "required": ["items"],
        },
    },
    {
        "name": "edit_holding",
        "description": "直接校准或修改仓库中某只已有持仓标的的份额/克数、成本均价、现价、细分板块、建仓逻辑或止盈止损线（执行前自动创建数据库备份）。",
        "parameters": {
            "type": "object",
            "properties": {
                "holding_id": {"type": "integer", "description": "持仓ID（需先调用 get_portfolio_overview 确认）"},
                "shares": {"type": "number"},
                "avg_cost": {"type": "number"},
                "current_price": {"type": "number"},
                "sector": {"type": "string"},
                "sub_tags": {"type": "string", "description": "二级属性标签，如 偏半导体、主动混合（可空）"},
                "thesis": {"type": "string"},
                "stop_profit_pct": {"type": "number"},
                "stop_loss_pct": {"type": "number"},
            },
            "required": ["holding_id"],
        },
    },
    {
        "name": "record_official_transaction",
        "description": "直接记一笔正式交易到账本（仅在用户明确要求直接入账、或设为全自动模式时调用，执行前自动创建备份）。",
        "parameters": {
            "type": "object",
            "properties": {
                "trade_date": {"type": "string"},
                "account_name": {"type": "string"},
                "action": {"type": "string", "enum": ["buy", "sell", "deposit", "withdraw", "dividend", "interest"]},
                "amount": {"type": "number"},
                "holding_code": {"type": "string"},
                "holding_name": {"type": "string"},
                "category": {"type": "string", "enum": ["cash_fixed", "broad_index", "sector_theme", "gold"]},
                "sector": {"type": "string"},
                "market": {"type": "string", "enum": ["cn_fund", "cn_etf", "manual"]},
                "unit_label": {"type": "string", "enum": ["份", "克"]},
                "price": {"type": "number"},
                "shares": {"type": "number"},
                "fee": {"type": "number"},
                "as_new_principal": {"type": "boolean"},
                "reason": {"type": "string"},
                "emotion": {"type": "string", "enum": ["calm", "dca", "fomo", "panic", "greedy"]},
            },
            "required": ["account_name", "action", "amount"],
        },
    },
    {
        "name": "add_sector_watchlist",
        "description": "为陌生或关注的行业板块创建《板块研学卡》放入观察池；若提供6位代表ETF/基金代码则自动拉取近1年最大回撤和价格分位做排雷体检。",
        "parameters": {
            "type": "object",
            "properties": {
                "sector": {"type": "string", "description": "细分板块名，如 能源、PCB/算力电子、有色资源"},
                "code": {"type": "string", "description": "6位代表性ETF或场外基金代码（可选）"},
                "name": {"type": "string", "description": "观察标的名称"},
                "market": {"type": "string", "enum": ["cn_etf", "cn_fund"]},
                "cycle_type": {"type": "string", "description": "如 强周期+高股息 / 高弹性成长景气 / 稳健防守"},
                "plain_intro": {"type": "string", "description": "一句话人话讲清产业链和赚钱逻辑"},
                "key_indicators": {"type": "string", "description": "2~3个核心观察硬指标"},
                "main_risks": {"type": "string", "description": "主要风险与历史大坑"},
                "suggested_max_pct": {"type": "number", "description": "建议单板块仓位上限(%)"},
                "target_entry_price": {"type": "number", "description": "参考心理目标位（可选）"},
            },
            "required": ["sector", "name", "plain_intro", "key_indicators", "main_risks"],
        },
    },
    {
        "name": "push_knowledge_card",
        "description": "向用户的「技巧成长学院」推送一张新的 3 分钟实战理财知识与技巧卡（授人以渔，不盲目推基）。",
        "parameters": {
            "type": "object",
            "properties": {
                "level": {"type": "string", "enum": ["L1", "L2", "L3", "L4"]},
                "topic": {"type": "string", "description": "技巧主题，如 周期板块技巧 / 止盈纪律 / 估值分位"},
                "title": {"type": "string"},
                "summary": {"type": "string", "description": "核心原理（人话版）"},
                "actionable_tip": {"type": "string", "description": "怎么用到自己仓位里的实操动作"},
                "quiz_question": {"type": "string", "description": "1道场景自测思考题"},
            },
            "required": ["level", "topic", "title", "summary", "actionable_tip", "quiz_question"],
        },
    },
    {
        "name": "simulate_rebalance",
        "description": "测算投入一笔新资金时，如何在不卖出旧仓的前提下按四大类目标比例平滑补仓。",
        "parameters": {
            "type": "object",
            "properties": {
                "new_cash": {"type": "number", "description": "准备新投入的金额（元）"},
            },
            "required": ["new_cash"],
        },
    },
    {
        "name": "lookup_fund_quote",
        "description": "根据6位基金或ETF代码查询官方名称、最新净值/现价与更新日期，用于入账或建草稿前核对代码是否正确。",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "6位基金或ETF代码"},
                "market": {"type": "string", "enum": ["auto", "cn_fund", "cn_etf"]},
            },
            "required": ["code"],
        },
    },
    {
        "name": "sync_market_prices",
        "description": "立刻刷新仓库中全部国内 ETF 与场外基金的最新行情/净值并更新今日快照。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "web_search",
        "description": "联网搜索最新的财经新闻、行业研报摘要、宏观政策、基金/黄金市场动态（东方财富资讯研报+Bing财经新闻）。当用户询问市场涨跌原因、最新政策、行业景气度或需要最新研报依据时调用。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "简洁中文搜索关键词，如 '半导体 行业研报'、'上海金 走势 美联储'、'科创50 估值'"},
                "limit": {"type": "integer", "description": "返回条数，默认5，最多8"},
            },
            "required": ["query"],
        },
    },
]


def _normalize_sector(category: str, sector: str) -> str:
    sec = (sector or "").strip()
    if category == "sector_theme" and sec in ("", "宽基大盘", "现金固收"):
        return "其他主题"
    if category == "gold" and not sec:
        return "黄金贵金属"
    if category == "cash_fixed" and not sec:
        return "现金固收"
    if category == "broad_index" and not sec:
        return "宽基大盘"
    return sec or "其他主题"


def _check_code_name_mismatch(code: str, holding_name: str, market: str) -> Optional[str]:
    clean = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(clean) != 6 or market == "manual":
        return None
    q = lookup_quote(clean, market or "auto")
    if not q or not q.get("name"):
        return f"代码 {clean} 未查到官方行情，请核对代码是否有误"
    official = q["name"]
    h_name = (holding_name or "").strip()
    # Check if at least 2 meaningful CJK chars overlap
    overlap = sum(1 for ch in set(h_name) if "\u4e00" <= ch <= "\u9fff" and ch in official)
    if h_name and overlap < 2:
        return f"代码 {clean} 官方名称为【{official}】，与填写的【{h_name}】不匹配，请立即核对修正"
    return None


def _thinking_mode_directive(thinking_mode: str) -> str:
    if thinking_mode == "deep":
        return (
            "\n【当前思考档位：深度思考·推理模式】\n"
            "请勿给出敷衍或模板化回答，务必按严谨逻辑层层推演：\n"
            "1. 如涉及市场动态、板块景气度、政策或研报依据，请主动调用 `web_search` 检索最新资讯，并结合 `get_portfolio_overview` 的真实持仓数据作答；\n"
            "2. 从【宏观/周期位置】→【与用户现有持仓的重叠度/集中度】→【最坏回撤与风险情景】→【可落地的分批/定投纪律】四个维度展开分析；\n"
            "3. 明确指出潜在盲区与反追高提示，给出有依据的结论。"
        )
    return (
        "\n【当前思考档位：直接回答·极速模式】\n"
        "请直接给出清晰结论与重点操作建议，语言精炼、直奔主题，减少冗长铺垫；仅在确实需要查实时数据或最新新闻时调用必要工具。"
    )


def _execute_tool(name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Execute one local backend tool safely. Returns (result_for_llm, ui_event_badge)."""
    if name == "web_search":
        q = str(args.get("query") or "").strip()
        lim = int(args.get("limit") or 5)
        res = search_financial_news(q, limit=lim)
        cnt = res.get("count", 0)
        return (
            res,
            {"tool": name, "label": f"联网搜索「{q}」({cnt}条)", "kind": "info"},
        )

    if name == "get_portfolio_overview":
        summary = compute_portfolio_summary()
        holdings = list_holdings()
        try:
            est_map = estimate_cn_funds_intraday_batch(holdings)
        except Exception:
            est_map = {}
        for h in holdings:
            code_num = "".join(ch for ch in str(h.get("code") or "") if ch.isdigit())
            est = est_map.get(code_num)
            if est and not h.get("price_is_today"):
                est_pct = float(est["est_day_pct"])
                mv = float(h.get("market_value") or 0)
                cp = float(h.get("current_price") or 0)
                h["est_day_pct"] = est_pct
                h["est_day_pnl"] = round(mv * est_pct / 100.0, 2)
                h["est_price"] = round(cp * (1.0 + est_pct / 100.0), 4) if cp > 0 else 0.0
                h["est_source"] = est.get("est_source")
                h["est_updated_at"] = est.get("est_updated_at")
            else:
                h["est_day_pct"] = None
                h["est_day_pnl"] = None

        active_h = [h for h in holdings if float(h.get("shares") or 0) > 0]
        confirmed_cnt = sum(1 for h in active_h if h.get("price_is_today"))
        est_items = [h for h in active_h if h.get("est_day_pnl") is not None]
        total_mv = max(0.0, float(summary.get("total_assets") or 0.0))
        summary["official_day_profit"] = summary.get("day_profit", 0.0)
        summary["nav_confirmed_ratio"] = f"{confirmed_cnt}/{len(active_h)}"
        if est_items:
            est_total = sum(
                float(h.get("day_pnl") or 0) if h.get("price_is_today") else float(h.get("est_day_pnl") or 0)
                for h in active_h
            )
            summary["est_day_profit"] = round(est_total, 2)
            summary["est_day_profit_pct"] = round((est_total / total_mv * 100.0), 2) if total_mv > 0 else 0.0
            summary["has_intraday_est"] = True
            summary["est_updated_at"] = est_items[0].get("est_updated_at")
            summary["intraday_note"] = (
                f"当前仅 {confirmed_cnt}/{len(active_h)} 只持仓已出今日官方价（day_profit={summary['official_day_profit']:+.2f}元）；"
                f"其余 {len(est_items)} 只场外基金按盘中实时估值测算，全组合盘中预估今日盈亏为 {summary['est_day_profit']:+.2f}元"
                f"（{summary['est_day_profit_pct']:+.2f}%），最终以晚间官方净值为准。"
            )
        else:
            summary["est_day_profit"] = summary.get("day_profit", 0.0)
            summary["est_day_profit_pct"] = round((float(summary.get("day_profit") or 0) / total_mv * 100.0), 2) if total_mv > 0 else 0.0
            summary["has_intraday_est"] = False
            summary["intraday_note"] = f"今日官方价确认进度 {confirmed_cnt}/{len(active_h)}。"

        res = {
            "summary": summary,
            "accounts": list_accounts(),
            "holdings": holdings,
            "watchlist": list_watchlist(),
            "dca_plans": list_dca_plans(),
            "pending_drafts": list_drafts("pending"),
            "recent_transactions": list_transactions(20),
            "knowledge_stats": list_knowledge_cards()["stats"],
        }
        return res, {"tool": name, "label": "已读取实时理财仓库数据", "kind": "info"}

    if name == "create_transaction_drafts":
        items = args.get("items") or []
        created = []
        warnings = []
        for item in items:
            item.setdefault("source", "AI助手识图/解析")
            item.setdefault("trade_date", date.today().isoformat())
            cat = item.get("category") or "broad_index"
            item["sector"] = _normalize_sector(cat, item.get("sector") or "")
            warn = _check_code_name_mismatch(item.get("holding_code") or "", item.get("holding_name") or "", item.get("market") or "cn_fund")
            if warn:
                warnings.append(warn)
            created.append(create_draft(item))
        res_obj: Dict[str, Any] = {"created_count": len(created), "drafts": created}
        if warnings:
            res_obj["warnings"] = warnings
        return (
            res_obj,
            {"tool": name, "label": f"已写入 {len(created)} 笔到待核对草稿箱", "kind": "draft", "action": "go_drafts"},
        )

    if name == "edit_holding":
        create_db_backup("ai_edit_holding")
        updated = update_holding_meta(
            holding_id=int(args["holding_id"]),
            shares=args.get("shares"),
            avg_cost=args.get("avg_cost"),
            current_price=args.get("current_price"),
            sector=args.get("sector"),
            sub_tags=args.get("sub_tags"),
            thesis=args.get("thesis"),
            stop_profit_pct=args.get("stop_profit_pct"),
            stop_loss_pct=args.get("stop_loss_pct"),
        )
        record_today_snapshot()
        export_ai_analysis_bundle()
        return (
            {"ok": True, "holding": updated},
            {"tool": name, "label": f"已校准持仓：{updated['name']}（已自动备份）", "kind": "success"},
        )

    if name == "record_official_transaction":
        create_db_backup("ai_record_tx")
        acc_id = get_or_create_account_by_name(args.get("account_name") or "默认资金账户")
        holding_id = None
        if args["action"] in ("buy", "sell"):
            code = (args.get("holding_code") or args.get("holding_name") or "FUND").strip().upper()
            mkt = args.get("market") or "cn_fund"
            h_name = args.get("holding_name") or code
            mismatch = _check_code_name_mismatch(code, h_name, mkt)
            if mismatch:
                raise ValueError(mismatch)
            cat = args.get("category") or "broad_index"
            h = create_or_get_holding(
                code=code,
                name=h_name,
                category=cat,
                sector=_normalize_sector(cat, args.get("sector") or ""),
                market=mkt,
                account_id=acc_id,
                unit_label=args.get("unit_label") or "份",
                current_price=float(args.get("price") or 0),
                thesis=args.get("reason") or "",
            )
            holding_id = h["id"]
        tx = record_transaction(
            trade_date=args.get("trade_date") or date.today().isoformat(),
            account_id=acc_id,
            action=args["action"],
            amount=float(args["amount"]),
            holding_id=holding_id,
            shares=float(args.get("shares") or 0),
            price=float(args.get("price") or 0),
            fee=float(args.get("fee") or 0),
            as_new_principal=bool(args.get("as_new_principal", True)),
            reason=(args.get("reason") or "").strip(),
            emotion=args.get("emotion") or "calm",
            import_source="ai_direct",
        )
        record_today_snapshot()
        export_ai_analysis_bundle()
        return (
            {"ok": True, "transaction": tx},
            {"tool": name, "label": f"已正式入账 ¥{tx['amount']:.2f}（已自动备份）", "kind": "success"},
        )

    if name == "add_sector_watchlist":
        wl_code = (args.get("code") or "").strip().upper()
        wl_mkt = args.get("market") or "cn_etf"
        wl_name = clean_asset_name(args["name"], wl_code)
        if wl_code and wl_mkt != "manual":
            q_info = lookup_quote(wl_code, wl_mkt)
            if q_info and q_info.get("name"):
                wl_name = clean_asset_name(str(q_info["name"]), wl_code)
        item = create_watchlist_item(
            {
                "sector": args["sector"],
                "code": wl_code,
                "name": wl_name,
                "category": "sector_theme",
                "market": args.get("market") or "cn_etf",
                "cycle_type": args.get("cycle_type") or "成长景气",
                "plain_intro": args.get("plain_intro") or "",
                "key_indicators": args.get("key_indicators") or "",
                "main_risks": args.get("main_risks") or "",
                "suggested_max_pct": float(args.get("suggested_max_pct") or 10.0),
                "target_entry_price": args.get("target_entry_price"),
            }
        )
        stats = None
        if item["code"]:
            stats = fetch_1y_risk_stats(item["code"], item["market"])
            if stats:
                item = update_watchlist_item(item["id"], {**stats, "step_risk_checked": 1})
        export_ai_analysis_bundle()
        badge_txt = f"已建【{item['sector']}】研学卡" + (f" · 1年回撤-{stats['year_max_drawdown_pct']}%" if stats else "")
        return (
            {"ok": True, "watchlist_item": item, "risk_stats": stats},
            {"tool": name, "label": badge_txt, "kind": "success", "action": "go_watchlist"},
        )

    if name == "push_knowledge_card":
        card = create_knowledge_card(
            {
                "level": args.get("level") or "L2",
                "topic": args.get("topic") or "AI 定制技巧",
                "title": args["title"],
                "summary": args["summary"],
                "actionable_tip": args.get("actionable_tip") or "",
                "quiz_question": args.get("quiz_question") or "",
                "source": "xiaodou_ai",
            }
        )
        return (
            {"ok": True, "card": card},
            {"tool": name, "label": f"已推送新技巧卡：{card['title'][:18]}", "kind": "success", "action": "go_lessons"},
        )

    if name == "simulate_rebalance":
        res = simulate_incremental_rebalance(float(args["new_cash"]))
        return res, {"tool": name, "label": f"已测算 ¥{float(args['new_cash']):.0f} 增量再平衡", "kind": "info"}

    if name == "lookup_fund_quote":
        q = lookup_quote(args["code"], args.get("market") or "auto")
        if not q:
            return {"found": False, "code": args["code"]}, {"tool": name, "label": f"未查到 {args['code']} 行情", "kind": "error"}
        return {"found": True, "quote": q}, {"tool": name, "label": f"已核对 {q['code']} · {q['name']}", "kind": "info"}

    if name == "sync_market_prices":
        res = sync_all_prices()
        record_today_snapshot()
        return res, {"tool": name, "label": f"已刷新行情（持仓 {res['updated_count']} 只）", "kind": "info"}

    return {"error": f"Unknown tool: {name}"}, {"tool": name, "label": f"未知工具 {name}", "kind": "info"}


def _make_httpx_client() -> httpx.Client:
    proxy_url = get_setting("ai_proxy_url", "").strip()
    kwargs: Dict[str, Any] = {"timeout": 90.0, "follow_redirects": True}
    if proxy_url:
        kwargs["proxy"] = proxy_url
    return httpx.Client(**kwargs)


_JOB_LOCK = threading.Lock()
_ACTIVE_JOBS: Dict[str, Dict[str, Any]] = {}
_LAST_JOB_ERROR: str = ""


def _new_usage_acc(model: str) -> Dict[str, Any]:
    return {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "calls": 0,
        "model": model,
    }


def _extract_usage(data: Dict[str, Any], provider: str) -> Dict[str, int]:
    """Extract normalized token counts from OpenAI-compatible or Gemini responses."""
    if provider == "gemini":
        u = data.get("usageMetadata") or {}
        prompt_t = int(u.get("promptTokenCount") or 0)
        comp_t = int(u.get("candidatesTokenCount") or 0)
        total_t = int(u.get("totalTokenCount") or (prompt_t + comp_t))
        return {"prompt_tokens": prompt_t, "completion_tokens": comp_t, "total_tokens": total_t}
    u = data.get("usage") or {}
    prompt_t = int(u.get("prompt_tokens") or 0)
    comp_t = int(u.get("completion_tokens") or 0)
    total_t = int(u.get("total_tokens") or (prompt_t + comp_t))
    return {"prompt_tokens": prompt_t, "completion_tokens": comp_t, "total_tokens": total_t}


def _merge_usage(acc: Dict[str, Any], data: Dict[str, Any], provider: str) -> None:
    step = _extract_usage(data, provider)
    acc["prompt_tokens"] += step["prompt_tokens"]
    acc["completion_tokens"] += step["completion_tokens"]
    acc["total_tokens"] += step["total_tokens"]
    acc["calls"] += 1
    actual = str(data.get("modelVersion" if provider == "gemini" else "model") or "").strip()
    if actual:
        acc["model"] = actual


def _call_gemini_chat(
    user_text: str,
    image_base64: Optional[str],
    image_mime: str,
    history: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    api_key = get_setting("ai_api_key", "").strip()
    model = get_setting("ai_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    base_url = get_setting("ai_base_url", "https://generativelanguage.googleapis.com/v1beta").strip().rstrip("/")
    url = f"{base_url}/models/{model}:generateContent?key={api_key}"

    contents: List[Dict[str, Any]] = []
    for msg in history[-10:]:
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})

    user_parts: List[Dict[str, Any]] = []
    if user_text.strip():
        user_parts.append({"text": user_text.strip()})
    if image_base64:
        user_parts.append({"inline_data": {"mime_type": image_mime or "image/jpeg", "data": image_base64}})
    contents.append({"role": "user", "parts": user_parts})

    tool_events: List[Dict[str, Any]] = []
    usage_acc = _new_usage_acc(model)
    write_mode = get_setting("ai_write_mode", "safe")
    thinking_mode = get_setting("ai_thinking_mode", "fast")
    if thinking_mode not in ("fast", "deep"):
        thinking_mode = "fast"
    sys_text = (
        SYSTEM_PROMPT
        + f"\n当前写权限模式：{'稳妥模式（识图/记账优先进草稿箱）' if write_mode == 'safe' else '全自动模式（可直接记账，写前自动备份）'}。"
        + _thinking_mode_directive(thinking_mode)
    )
    max_rounds = 7 if thinking_mode == "deep" else 5
    temp = 0.4 if thinking_mode == "deep" else 0.3

    with _make_httpx_client() as client:
        for _ in range(max_rounds):
            payload = {
                "system_instruction": {"parts": [{"text": sys_text}]},
                "contents": contents,
                "tools": [{"function_declarations": TOOL_SCHEMAS}],
                "generationConfig": {"temperature": temp},
            }
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                detail = resp.text[:300]
                raise RuntimeError(f"Gemini API 返回 {resp.status_code}: {detail}")
            data = resp.json()
            _merge_usage(usage_acc, data, "gemini")
            candidates = data.get("candidates") or []
            if not candidates:
                raise RuntimeError("Gemini 未返回有效内容，请检查提示词或配额")
            model_content = candidates[0].get("content") or {}
            parts = model_content.get("parts") or []
            contents.append({"role": "model", "parts": parts})

            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                text_reply = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
                return text_reply or "已完成操作。", tool_events, usage_acc

            fn_resp_parts = []
            for fc in fn_calls:
                fname = fc["name"]
                fargs = fc.get("args") or {}
                try:
                    tool_res, badge = _execute_tool(fname, fargs)
                except Exception as exc:
                    tool_res = {"error": str(exc)}
                    badge = {"tool": fname, "label": f"执行失败：{exc}", "kind": "error"}
                tool_events.append(badge)
                fn_resp_parts.append(
                    {"functionResponse": {"name": fname, "response": {"result": tool_res}}}
                )
            contents.append({"role": "user", "parts": fn_resp_parts})

    return "工具调用步骤已达上限，请刷新页面确认最新数据。", tool_events, usage_acc


def _call_openai_chat(
    user_text: str,
    image_base64: Optional[str],
    image_mime: str,
    history: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    api_key = get_setting("ai_api_key", "").strip()
    model = get_setting("ai_model", "deepseek-chat").strip() or "deepseek-chat"
    base_url = get_setting("ai_base_url", "https://api.deepseek.com/v1").strip().rstrip("/")
    url = f"{base_url}/chat/completions"

    write_mode = get_setting("ai_write_mode", "safe")
    thinking_mode = get_setting("ai_thinking_mode", "fast")
    if thinking_mode not in ("fast", "deep"):
        thinking_mode = "fast"
    sys_text = (
        SYSTEM_PROMPT
        + f"\n当前写权限模式：{'稳妥模式' if write_mode == 'safe' else '全自动模式'}。"
        + _thinking_mode_directive(thinking_mode)
    )
    messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_text}]
    for msg in history[-10:]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    if image_base64:
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text or "请识别这张理财截图并提取交易记录"},
                    {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{image_base64}"}},
                ],
            }
        )
    else:
        messages.append({"role": "user", "content": user_text})

    openai_tools = [{"type": "function", "function": t} for t in TOOL_SCHEMAS]
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    tool_events: List[Dict[str, Any]] = []
    usage_acc = _new_usage_acc(model)

    max_rounds = 7 if thinking_mode == "deep" else 5
    temp = 0.4 if thinking_mode == "deep" else 0.3

    with _make_httpx_client() as client:
        for _ in range(max_rounds):
            payload: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "tools": openai_tools,
                "temperature": temp,
            }
            if "open.bigmodel.cn" in base_url.lower() and model.lower().startswith("glm-5"):
                payload["reasoning_effort"] = "high" if thinking_mode == "deep" else "low"
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                raise RuntimeError(f"AI 接口返回 {resp.status_code}: {resp.text[:300]}")
            data = resp.json()
            _merge_usage(usage_acc, data, "openai")
            msg = data["choices"][0]["message"]
            tcalls = msg.get("tool_calls") or []
            if not tcalls:
                return (msg.get("content") or "已完成操作。").strip(), tool_events, usage_acc
            messages.append(
                {
                    "role": "assistant",
                    "content": msg.get("content") or "",
                    "tool_calls": tcalls,
                }
            )
            for tc in tcalls:
                fname = tc["function"]["name"]
                try:
                    fargs = json.loads(tc["function"].get("arguments") or "{}")
                    tool_res, badge = _execute_tool(fname, fargs)
                except Exception as exc:
                    tool_res = {"error": str(exc)}
                    badge = {"tool": fname, "label": f"执行失败：{exc}", "kind": "error"}
                tool_events.append(badge)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(tool_res, ensure_ascii=False),
                    }
                )
    return "工具调用步骤已达上限，请刷新页面确认最新数据。", tool_events, usage_acc


def _run_ai_job(
    job_id: str,
    provider: str,
    user_display: str,
    clean_b64: Optional[str],
    image_mime: str,
    history: List[Dict[str, Any]],
) -> None:
    global _LAST_JOB_ERROR
    try:
        if provider == "openai":
            reply_text, tool_events, usage = _call_openai_chat(user_display, clean_b64, image_mime, history)
        else:
            reply_text, tool_events, usage = _call_gemini_chat(user_display, clean_b64, image_mime, history)

        record_ai_usage(usage, is_turn=True)
        append_ai_message(
            "assistant",
            reply_text,
            has_image=False,
            tool_events_json=json.dumps(tool_events, ensure_ascii=False),
            usage_json=json.dumps(usage, ensure_ascii=False),
        )
        finish_ai_job(job_id, status="done", error="")
        with _JOB_LOCK:
            _LAST_JOB_ERROR = ""
    except Exception as exc:
        err_msg = str(exc)
        finish_ai_job(job_id, status="failed", error=err_msg)
        with _JOB_LOCK:
            _LAST_JOB_ERROR = err_msg
        append_ai_message(
            "assistant",
            f"⚠️ 云端处理未完成：{err_msg}",
            has_image=False,
        )
    finally:
        with _JOB_LOCK:
            _ACTIVE_JOBS.pop(job_id, None)


def get_ai_job_status() -> Dict[str, Any]:
    db_st = get_ai_jobs_status()
    with _JOB_LOCK:
        in_mem = bool(_ACTIVE_JOBS)
        return {
            "processing": in_mem or db_st["processing"],
            "active_count": max(len(_ACTIVE_JOBS), db_st["active_count"]),
            "last_error": _LAST_JOB_ERROR or db_st["last_error"],
        }


def start_ai_chat_job(
    message: str,
    image_base64: Optional[str] = None,
    image_mime: str = "image/jpeg",
) -> Dict[str, Any]:
    api_key = get_setting("ai_api_key", "").strip()
    if not api_key:
        raise ValueError("尚未配置 AI API Key，请先前往「我的 → AI 模型配置」填入您的 Gemini 或其他大模型 Key")

    provider = get_setting("ai_provider", "gemini").strip()
    history = list_ai_messages(limit=12)

    user_display = message.strip() or ("已发送一张理财截图，请帮我识别处理" if image_base64 else "")
    if not user_display:
        raise ValueError("请输入消息或上传截图")

    clean_b64 = None
    if image_base64:
        clean_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64

    saved_user = append_ai_message("user", user_display, has_image=bool(clean_b64))
    job_id = f"job_{int(time.time() * 1000)}_{saved_user['id']}"
    create_ai_job(job_id, saved_user["id"])
    with _JOB_LOCK:
        _ACTIVE_JOBS[job_id] = {"started_at": time.time(), "user_msg_id": saved_user["id"]}

    t = threading.Thread(
        target=_run_ai_job,
        args=(job_id, provider, user_display, clean_b64, image_mime, history),
        daemon=True,
    )
    t.start()
    return {"status": "processing", "job_id": job_id, "message": saved_user}


def handle_ai_chat(
    message: str,
    image_base64: Optional[str] = None,
    image_mime: str = "image/jpeg",
) -> Dict[str, Any]:
    api_key = get_setting("ai_api_key", "").strip()
    if not api_key:
        raise ValueError("尚未配置 AI API Key，请先前往「我的 → AI 模型配置」填入您的 Gemini 或其他大模型 Key")

    provider = get_setting("ai_provider", "gemini").strip()
    history = list_ai_messages(limit=12)

    user_display = message.strip() or ("已发送一张理财截图，请帮我识别处理" if image_base64 else "")
    if not user_display:
        raise ValueError("请输入消息或上传截图")

    # Strip data URI prefix if present
    clean_b64 = None
    if image_base64:
        clean_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64

    append_ai_message("user", user_display, has_image=bool(clean_b64))

    if provider == "openai":
        reply_text, tool_events, usage = _call_openai_chat(user_display, clean_b64, image_mime, history)
    else:
        reply_text, tool_events, usage = _call_gemini_chat(user_display, clean_b64, image_mime, history)

    record_ai_usage(usage, is_turn=True)
    saved = append_ai_message(
        "assistant",
        reply_text,
        has_image=False,
        tool_events_json=json.dumps(tool_events, ensure_ascii=False),
        usage_json=json.dumps(usage, ensure_ascii=False),
    )
    return {"message": saved, "tool_events": tool_events, "usage": usage}


def test_ai_connection() -> Dict[str, Any]:
    api_key = get_setting("ai_api_key", "").strip()
    if not api_key:
        raise ValueError("请先填写并保存 AI API Key")
    provider = get_setting("ai_provider", "gemini").strip()
    model = get_setting("ai_model", "gemini-2.5-flash").strip()
    base_url = get_setting("ai_base_url", "").strip().rstrip("/")
    usage_acc = _new_usage_acc(model)
    with _make_httpx_client() as client:
        if provider == "openai":
            r = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": "只回复 OK"}], "max_tokens": 128},
            )
            if r.status_code != 200:
                raise RuntimeError(f"连接失败 ({r.status_code}): {r.text[:200]}")
            data = r.json()
            _merge_usage(usage_acc, data, "openai")
            record_ai_usage(usage_acc, is_turn=False)
            msg = data["choices"][0]["message"]
            txt = (msg.get("content") or msg.get("reasoning_content") or "OK").strip()
            actual_model = str(data.get("model") or "").strip()
            return {
                "ok": True,
                "provider": provider,
                "model": model,
                "actual_model": actual_model,
                "base_url": base_url,
                "reply": txt[:40],
                "usage": usage_acc,
            }
        else:
            r = client.post(
                f"{base_url}/models/{model}:generateContent?key={api_key}",
                json={"contents": [{"role": "user", "parts": [{"text": "只回复 OK"}]}]},
            )
            if r.status_code != 200:
                raise RuntimeError(f"Gemini 连接失败 ({r.status_code}): {r.text[:220]}")
            data = r.json()
            _merge_usage(usage_acc, data, "gemini")
            record_ai_usage(usage_acc, is_turn=False)
            txt = data["candidates"][0]["content"]["parts"][0].get("text", "")
            actual_model = str(data.get("modelVersion") or "").strip()
            return {
                "ok": True,
                "provider": provider,
                "model": model,
                "actual_model": actual_model,
                "base_url": base_url,
                "reply": txt.strip()[:40],
                "usage": usage_acc,
            }
