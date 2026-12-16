#!/usr/bin/env python3
"""
WealthPilot · 小豆 AI 专属全能数据编辑 CLI
================================================
设计目标：让小豆云电脑里的 AI 助理无需手写危险 SQL，即可安全、原子化地查看、
新增、校准、修改、删除理财仓库中的全部数据；每次写操作自动刷新净值快照与
AI 报告，且支持一键快照备份与回滚。

详细使用说明见项目根目录：XIAODOU_GUIDE.md
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.ai_agent import test_ai_connection
from backend.analytics import (
    compute_portfolio_summary,
    build_external_ai_prompt,
    export_ai_analysis_bundle,
    record_today_snapshot,
    simulate_incremental_rebalance,
)
from backend.db import (
    approve_draft,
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
    get_or_create_account_by_name,
    init_db,
    list_accounts,
    list_allocation_targets,
    list_db_backups,
    list_dca_plans,
    list_drafts,
    list_holdings,
    list_knowledge_cards,
    list_learning_logs,
    list_transactions,
    list_watchlist,
    record_transaction,
    reject_draft,
    restore_db_backup,
    save_allocation_targets,
    set_setting,
    update_account,
    update_dca_plan,
    update_draft,
    update_holding_meta,
    update_knowledge_card,
    update_watchlist_item,
)
from backend.market import fetch_1y_risk_stats, sync_all_prices


def _out(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _load_json_arg(raw: str) -> Any:
    p = Path(raw)
    if p.exists() and p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(raw)


def _after_write(backup_tag: str = "", skip_refresh: bool = False) -> None:
    if not skip_refresh:
        record_today_snapshot()
        export_ai_analysis_bundle()


def _pre_backup(tag: str, enabled: bool) -> None:
    if enabled:
        create_db_backup(tag)


def main() -> None:
    init_db()
    parser = argparse.ArgumentParser(description="WealthPilot 小豆 AI 全能数据编辑工具")
    parser.add_argument("--no-backup", action="store_true", help="跳过写操作前的自动安全备份")
    sub = parser.add_subparsers(dest="domain", required=True)

    # 1. inspect
    p_ins = sub.add_parser("inspect", help="查看当前仓库全部结构化数据与 ID")
    p_ins.add_argument("--section", choices=["all", "summary", "accounts", "holdings", "transactions", "watchlist", "dca", "drafts", "knowledge", "settings"], default="all")

    # 2. account
    p_acc = sub.add_parser("account", help="资金账户增删改")
    acc_sub = p_acc.add_subparsers(dest="cmd", required=True)
    acc_sub.add_parser("list")
    a_add = acc_sub.add_parser("add")
    a_add.add_argument("--name", required=True)
    a_add.add_argument("--type", default="cash_fixed")
    a_add.add_argument("--cash", type=float, default=0.0)
    a_add.add_argument("--note", default="")
    a_edit = acc_sub.add_parser("edit")
    a_edit.add_argument("--id", type=int, required=True)
    a_edit.add_argument("--name")
    a_edit.add_argument("--type")
    a_edit.add_argument("--cash", type=float)
    a_edit.add_argument("--note")
    a_del = acc_sub.add_parser("delete")
    a_del.add_argument("--id", type=int, required=True)

    # 3. holding
    p_h = sub.add_parser("holding", help="持仓标的增删改与直接校准")
    h_sub = p_h.add_subparsers(dest="cmd", required=True)
    h_sub.add_parser("list")
    h_add = h_sub.add_parser("add")
    h_add.add_argument("--code", required=True)
    h_add.add_argument("--name", required=True)
    h_add.add_argument("--account", required=True, help="账户ID或账户名称")
    h_add.add_argument("--category", default="broad_index", choices=["cash_fixed", "broad_index", "sector_theme", "gold"])
    h_add.add_argument("--sector", default="成长宽基(双创)")
    h_add.add_argument("--sub-tags", default="")
    h_add.add_argument("--market", default="cn_fund", choices=["cn_fund", "cn_etf", "manual"])
    h_add.add_argument("--unit", default="份", choices=["份", "克"])
    h_add.add_argument("--shares", type=float, default=0.0)
    h_add.add_argument("--avg-cost", type=float, default=0.0)
    h_add.add_argument("--price", type=float, default=0.0)
    h_add.add_argument("--thesis", default="")
    h_add.add_argument("--stop-profit", type=float)
    h_add.add_argument("--stop-loss", type=float)

    h_edit = h_sub.add_parser("edit", help="修改或校准指定持仓（份额、成本、现价、板块、逻辑、止盈止损）")
    h_edit.add_argument("--id", type=int, required=True)
    h_edit.add_argument("--name")
    h_edit.add_argument("--category", choices=["cash_fixed", "broad_index", "sector_theme", "gold"])
    h_edit.add_argument("--sector")
    h_edit.add_argument("--sub-tags")
    h_edit.add_argument("--market", choices=["cn_fund", "cn_etf", "manual"])
    h_edit.add_argument("--unit", choices=["份", "克"])
    h_edit.add_argument("--shares", type=float)
    h_edit.add_argument("--avg-cost", type=float)
    h_edit.add_argument("--price", type=float)
    h_edit.add_argument("--thesis")
    h_edit.add_argument("--stop-profit", type=float)
    h_edit.add_argument("--stop-loss", type=float)

    h_del = h_sub.add_parser("delete")
    h_del.add_argument("--id", type=int, required=True)

    # 4. tx
    p_tx = sub.add_parser("tx", help="正式交易流水增删改")
    tx_sub = p_tx.add_subparsers(dest="cmd", required=True)
    tx_l = tx_sub.add_parser("list")
    tx_l.add_argument("--limit", type=int, default=30)
    tx_add = tx_sub.add_parser("add")
    tx_add.add_argument("--date", default=date.today().isoformat())
    tx_add.add_argument("--account", required=True, help="账户ID或账户名称")
    tx_add.add_argument("--action", required=True, choices=["buy", "sell", "deposit", "withdraw", "dividend", "interest"])
    tx_add.add_argument("--amount", type=float, required=True)
    tx_add.add_argument("--holding-id", type=int)
    tx_add.add_argument("--shares", type=float, default=0.0)
    tx_add.add_argument("--price", type=float, default=0.0)
    tx_add.add_argument("--fee", type=float, default=0.0)
    tx_add.add_argument("--from-cash", action="store_true", help="从账户闲置现金扣款，不计为新增本金")
    tx_add.add_argument("--reason", default="")
    tx_add.add_argument("--emotion", default="calm", choices=["calm", "dca", "fomo", "panic", "greedy"])
    tx_add.add_argument("--lesson", default="")

    tx_edit = tx_sub.add_parser("edit")
    tx_edit.add_argument("--id", type=int, required=True)
    tx_edit.add_argument("--date")
    tx_edit.add_argument("--amount", type=float)
    tx_edit.add_argument("--shares", type=float)
    tx_edit.add_argument("--price", type=float)
    tx_edit.add_argument("--fee", type=float)
    tx_edit.add_argument("--reason")
    tx_edit.add_argument("--emotion", choices=["calm", "dca", "fomo", "panic", "greedy"])
    tx_edit.add_argument("--lesson")

    tx_del = tx_sub.add_parser("delete")
    tx_del.add_argument("--id", type=int, required=True)
    tx_del.add_argument("--no-rollback", action="store_true", help="仅删流水，不回滚账户现金与持仓份额")

    # 5. draft (AI safe staging box)
    p_dr = sub.add_parser("draft", help="AI 识图/账单待核对草稿箱")
    dr_sub = p_dr.add_subparsers(dest="cmd", required=True)
    dr_sub.add_parser("list")
    dr_add = dr_sub.add_parser("add", help="支持传 JSON 字符串或 JSON 文件路径（单条或数组）")
    dr_add.add_argument("--json", required=True)
    dr_edit = dr_sub.add_parser("edit")
    dr_edit.add_argument("--id", type=int, required=True)
    dr_edit.add_argument("--json", required=True)
    dr_app = dr_sub.add_parser("approve")
    dr_app.add_argument("--id", type=int, required=True)
    dr_rej = dr_sub.add_parser("reject")
    dr_rej.add_argument("--id", type=int, required=True)

    # 6. dca
    p_dca = sub.add_parser("dca", help="定投计划管理")
    dca_sub = p_dca.add_subparsers(dest="cmd", required=True)
    dca_sub.add_parser("list")
    dca_add = dca_sub.add_parser("add")
    dca_add.add_argument("--holding-id", type=int, required=True)
    dca_add.add_argument("--account-id", type=int, required=True)
    dca_add.add_argument("--frequency", default="monthly", choices=["monthly", "weekly"])
    dca_add.add_argument("--day", type=int, default=10)
    dca_add.add_argument("--amount", type=float, required=True)
    dca_add.add_argument("--note", default="")
    dca_edit = dca_sub.add_parser("edit")
    dca_edit.add_argument("--id", type=int, required=True)
    dca_edit.add_argument("--frequency", choices=["monthly", "weekly"])
    dca_edit.add_argument("--day", type=int)
    dca_edit.add_argument("--amount", type=float)
    dca_edit.add_argument("--active", choices=["0", "1"])
    dca_edit.add_argument("--note")
    dca_exec = dca_sub.add_parser("execute")
    dca_exec.add_argument("--id", type=int, required=True)
    dca_exec.add_argument("--amount", type=float)
    dca_exec.add_argument("--price", type=float)
    dca_del = dca_sub.add_parser("delete")
    dca_del.add_argument("--id", type=int, required=True)

    # 7. watchlist
    p_wl = sub.add_parser("watchlist", help="板块研学与模拟观察池")
    wl_sub = p_wl.add_subparsers(dest="cmd", required=True)
    wl_sub.add_parser("list")
    wl_add = wl_sub.add_parser("add")
    wl_add.add_argument("--json", required=True, help="JSON 字符串或文件路径")
    wl_edit = wl_sub.add_parser("edit")
    wl_edit.add_argument("--id", type=int, required=True)
    wl_edit.add_argument("--json", required=True)
    wl_1y = wl_sub.add_parser("analyze-1y")
    wl_1y.add_argument("--id", type=int, required=True)
    wl_del = wl_sub.add_parser("delete")
    wl_del.add_argument("--id", type=int, required=True)

    # 8. knowledge
    p_k = sub.add_parser("knowledge", help="成长学院知识技巧卡管理")
    k_sub = p_k.add_subparsers(dest="cmd", required=True)
    k_sub.add_parser("list")
    k_add = k_sub.add_parser("add")
    k_add.add_argument("--json", required=True)
    k_edit = k_sub.add_parser("edit")
    k_edit.add_argument("--id", type=int, required=True)
    k_edit.add_argument("--status", choices=["unread", "learning", "mastered"])
    k_edit.add_argument("--note")
    k_del = k_sub.add_parser("delete")
    k_del.add_argument("--id", type=int, required=True)

    # 9. config & allocations
    p_cfg = sub.add_parser("config", help="投资纪律、月预算与四大类目标配比")
    cfg_sub = p_cfg.add_subparsers(dest="cmd", required=True)
    cfg_sub.add_parser("get")
    cfg_set = cfg_sub.add_parser("set")
    cfg_set.add_argument("--monthly-budget", type=float)
    cfg_set.add_argument("--max-equity-pct", type=float)
    cfg_set.add_argument("--max-sector-pct", type=float)
    cfg_set.add_argument("--goal")
    cfg_set.add_argument("--ai-provider", choices=["gemini", "openai"])
    cfg_set.add_argument("--ai-model")
    cfg_set.add_argument("--ai-base-url")
    cfg_set.add_argument("--ai-api-key")
    cfg_set.add_argument("--ai-proxy-url")
    cfg_set.add_argument("--ai-write-mode", choices=["safe", "auto"])
    cfg_sub.add_parser("ai-test", help="测试当前 AI 模型连通并返回上游实际模型名")
    cfg_alloc = cfg_sub.add_parser("set-allocations")
    cfg_alloc.add_argument("--json", required=True, help='[{"category":"cash_fixed","target_pct":40,"max_pct":70}, ...]')

    # 10. sync / report / log / backup
    sub.add_parser("sync", help="刷新全部国内行情并更新快照与 AI 报告")
    p_ep = sub.add_parser("export-prompt", help="按场景导出外部联网 AI 纯事实提示词包（月度/突发/季度/自由）")
    p_ep.add_argument("--mode", choices=["monthly", "event", "quarterly", "custom"], default="monthly")
    p_ep.add_argument("--budget", type=float, default=None, help="月度体检计划新增预算金额")
    p_ep.add_argument("--topic", default="", help="突发事件描述或补充提问")
    p_ep.add_argument("--out", default="", help="可选：输出到指定 Markdown 文件路径")
    p_reb = sub.add_parser("rebalance", help="测算新资金增量再平衡方案")
    p_reb.add_argument("--new-cash", type=float, required=True)

    p_log = sub.add_parser("log", help="写入一条学习复盘日记")
    p_log.add_argument("--title", required=True)
    p_log.add_argument("--content", required=True)
    p_log.add_argument("--tags", default="")
    p_log.add_argument("--stage", default="成长复盘")

    p_bk = sub.add_parser("backup", help="数据库快照备份与一键回滚")
    bk_sub = p_bk.add_subparsers(dest="cmd", required=True)
    bk_sub.add_parser("list")
    bk_c = bk_sub.add_parser("create")
    bk_c.add_argument("--tag", default="xiaodou")
    bk_r = bk_sub.add_parser("restore")
    bk_r.add_argument("--file", required=True)

    args = parser.parse_args()
    do_bk = not args.no_backup

    # Dispatch
    if args.domain == "inspect":
        sec = args.section
        if sec == "summary":
            _out(compute_portfolio_summary())
        elif sec == "accounts":
            _out(list_accounts())
        elif sec == "holdings":
            _out(list_holdings())
        elif sec == "transactions":
            _out(list_transactions(50))
        elif sec == "watchlist":
            _out(list_watchlist())
        elif sec == "dca":
            _out(list_dca_plans())
        elif sec == "drafts":
            _out(list_drafts("pending"))
        elif sec == "knowledge":
            _out(list_knowledge_cards())
        elif sec == "settings":
            _out({"settings": get_all_settings_public(), "allocations": list_allocation_targets()})
        else:
            _out({
                "summary": compute_portfolio_summary(),
                "accounts": list_accounts(),
                "holdings": list_holdings(),
                "watchlist": list_watchlist(),
                "dca_plans": list_dca_plans(),
                "pending_drafts": list_drafts("pending"),
                "recent_transactions": list_transactions(20),
                "settings": get_all_settings_public(),
            })

    elif args.domain == "account":
        if args.cmd == "list":
            _out(list_accounts())
        elif args.cmd == "add":
            _pre_backup("acc_add", do_bk)
            res = create_account(args.name, args.type, args.cash, args.note)
            _after_write()
            _out(res)
        elif args.cmd == "edit":
            _pre_backup("acc_edit", do_bk)
            accs = [a for a in list_accounts() if a["id"] == args.id]
            if not accs:
                raise SystemExit(f"账户 ID={args.id} 不存在")
            cur = accs[0]
            res = update_account(
                args.id,
                args.name if args.name is not None else cur["name"],
                args.type if args.type is not None else cur["account_type"],
                args.cash if args.cash is not None else cur["cash_balance"],
                args.note if args.note is not None else cur["note"],
            )
            _after_write()
            _out(res)
        elif args.cmd == "delete":
            _pre_backup("acc_del", do_bk)
            delete_account(args.id)
            _after_write()
            _out({"ok": True, "deleted_account_id": args.id})

    elif args.domain == "holding":
        if args.cmd == "list":
            _out(list_holdings())
        elif args.cmd == "add":
            _pre_backup("hold_add", do_bk)
            acc_id = int(args.account) if args.account.isdigit() else get_or_create_account_by_name(args.account)
            h = create_or_get_holding(
                code=args.code,
                name=args.name,
                category=args.category,
                sector=args.sector,
                sub_tags=args.sub_tags,
                market=args.market,
                account_id=acc_id,
                unit_label=args.unit,
                current_price=args.price,
                thesis=args.thesis,
                stop_profit_pct=args.stop_profit,
                stop_loss_pct=args.stop_loss,
            )
            if args.shares > 0 or args.avg_cost > 0:
                h = update_holding_meta(h["id"], shares=args.shares, avg_cost=args.avg_cost, current_price=args.price or args.avg_cost)
            _after_write()
            _out(h)
        elif args.cmd == "edit":
            _pre_backup("hold_edit", do_bk)
            res = update_holding_meta(
                holding_id=args.id,
                name=args.name,
                category=args.category,
                sector=args.sector,
                sub_tags=args.sub_tags,
                market=args.market,
                unit_label=args.unit,
                shares=args.shares,
                avg_cost=args.avg_cost,
                current_price=args.price,
                thesis=args.thesis,
                stop_profit_pct=args.stop_profit,
                stop_loss_pct=args.stop_loss,
            )
            _after_write()
            _out(res)
        elif args.cmd == "delete":
            _pre_backup("hold_del", do_bk)
            delete_holding(args.id)
            _after_write()
            _out({"ok": True, "deleted_holding_id": args.id})

    elif args.domain == "tx":
        if args.cmd == "list":
            _out(list_transactions(args.limit))
        elif args.cmd == "add":
            _pre_backup("tx_add", do_bk)
            acc_id = int(args.account) if args.account.isdigit() else get_or_create_account_by_name(args.account)
            res = record_transaction(
                trade_date=args.date,
                account_id=acc_id,
                action=args.action,
                amount=args.amount,
                holding_id=args.holding_id,
                shares=args.shares,
                price=args.price,
                fee=args.fee,
                as_new_principal=not args.from_cash,
                reason=args.reason,
                emotion=args.emotion,
                lesson=args.lesson,
            )
            _after_write()
            _out(res)
        elif args.cmd == "edit":
            _pre_backup("tx_edit", do_bk)
            res = edit_transaction(
                args.id,
                trade_date=args.date,
                amount=args.amount,
                shares=args.shares,
                price=args.price,
                fee=args.fee,
                reason=args.reason,
                emotion=args.emotion,
                lesson=args.lesson,
            )
            _after_write()
            _out(res)
        elif args.cmd == "delete":
            _pre_backup("tx_del", do_bk)
            res = delete_transaction(args.id, rollback_position=not args.no_rollback)
            _after_write()
            _out({"ok": True, "deleted": res, "rolled_back": not args.no_rollback})

    elif args.domain == "draft":
        if args.cmd == "list":
            _out(list_drafts("pending"))
        elif args.cmd == "add":
            data = _load_json_arg(args.json)
            items = data if isinstance(data, list) else [data]
            created = [create_draft(i) for i in items]
            _out({"created_count": len(created), "drafts": created})
        elif args.cmd == "edit":
            res = update_draft(args.id, _load_json_arg(args.json))
            _out(res)
        elif args.cmd == "approve":
            _pre_backup("draft_app", do_bk)
            res = approve_draft(args.id)
            _after_write()
            _out(res)
        elif args.cmd == "reject":
            reject_draft(args.id)
            _out({"ok": True, "rejected_id": args.id})

    elif args.domain == "dca":
        if args.cmd == "list":
            _out(list_dca_plans())
        elif args.cmd == "add":
            res = create_dca_plan(args.holding_id, args.account_id, args.frequency, args.day, args.amount, args.note)
            _out(res)
        elif args.cmd == "edit":
            act = None if args.active is None else (args.active == "1")
            res = update_dca_plan(args.id, args.frequency, args.day, args.amount, act, args.note)
            _out(res)
        elif args.cmd == "execute":
            _pre_backup("dca_exec", do_bk)
            res = execute_dca_plan(args.id, args.amount, args.price)
            _after_write()
            _out(res)
        elif args.cmd == "delete":
            delete_dca_plan(args.id)
            _out({"ok": True, "deleted_plan_id": args.id})

    elif args.domain == "watchlist":
        if args.cmd == "list":
            _out(list_watchlist())
        elif args.cmd == "add":
            data = _load_json_arg(args.json)
            items = data if isinstance(data, list) else [data]
            created = [create_watchlist_item(i) for i in items]
            _after_write()
            _out(created)
        elif args.cmd == "edit":
            res = update_watchlist_item(args.id, _load_json_arg(args.json))
            _after_write()
            _out(res)
        elif args.cmd == "analyze-1y":
            w_list = [w for w in list_watchlist() if w["id"] == args.id]
            if not w_list:
                raise SystemExit("观察池条目不存在")
            stats = fetch_1y_risk_stats(w_list[0]["code"], w_list[0]["market"])
            if not stats:
                raise SystemExit("未拉取到近1年历史行情")
            res = update_watchlist_item(args.id, {**stats, "step_risk_checked": 1})
            _after_write()
            _out({"item": res, "stats": stats})
        elif args.cmd == "delete":
            delete_watchlist_item(args.id)
            _after_write()
            _out({"ok": True, "deleted_watchlist_id": args.id})

    elif args.domain == "knowledge":
        if args.cmd == "list":
            _out(list_knowledge_cards())
        elif args.cmd == "add":
            data = _load_json_arg(args.json)
            items = data if isinstance(data, list) else [data]
            created = []
            for i in items:
                i.setdefault("source", "xiaodou_ai")
                created.append(create_knowledge_card(i))
            _out(created)
        elif args.cmd == "edit":
            _out(update_knowledge_card(args.id, args.status, args.note))
        elif args.cmd == "delete":
            delete_knowledge_card(args.id)
            _out({"ok": True, "deleted_card_id": args.id})

    elif args.domain == "config":
        if args.cmd == "get":
            _out({"settings": get_all_settings_public(), "allocations": list_allocation_targets()})
        elif args.cmd == "set":
            if args.monthly_budget is not None:
                set_setting("monthly_budget", str(args.monthly_budget))
            if args.max_equity_pct is not None:
                set_setting("risk_max_equity_pct", str(args.max_equity_pct))
            if args.max_sector_pct is not None:
                set_setting("single_sector_max_pct", str(args.max_sector_pct))
            if args.goal is not None:
                set_setting("investor_goal", args.goal)
            if args.ai_provider is not None:
                set_setting("ai_provider", args.ai_provider)
            if args.ai_model is not None:
                set_setting("ai_model", args.ai_model.strip())
            if args.ai_base_url is not None:
                set_setting("ai_base_url", args.ai_base_url.strip())
            if args.ai_api_key is not None and args.ai_api_key.strip():
                set_setting("ai_api_key", args.ai_api_key.strip())
            if args.ai_proxy_url is not None:
                set_setting("ai_proxy_url", args.ai_proxy_url.strip())
            if args.ai_write_mode is not None:
                set_setting("ai_write_mode", args.ai_write_mode)
            _after_write()
            _out(get_all_settings_public())
        elif args.cmd == "ai-test":
            _out(test_ai_connection())
        elif args.cmd == "set-allocations":
            _pre_backup("alloc_set", do_bk)
            res = save_allocation_targets(_load_json_arg(args.json))
            _after_write()
            _out(res)

    elif args.domain == "export-prompt":
        bundle = build_external_ai_prompt(mode=args.mode, topic=args.topic, budget=args.budget)
        if args.out:
            Path(args.out).write_text(bundle["prompt"], encoding="utf-8")
            _out({"ok": True, "mode": bundle["mode"], "mode_label": bundle["mode_label"], "out": args.out})
        else:
            print(bundle["prompt"])

    elif args.domain == "sync":
        s = sync_all_prices()
        snap = record_today_snapshot()
        exp = export_ai_analysis_bundle()
        _out({"sync": s, "snapshot": snap, "report": exp["markdown_path"]})

    elif args.domain == "rebalance":
        _out(simulate_incremental_rebalance(args.new_cash))

    elif args.domain == "log":
        res = create_learning_log(date.today().isoformat(), args.title, args.content, args.tags, args.stage)
        _after_write()
        _out(res)

    elif args.domain == "backup":
        if args.cmd == "list":
            _out(list_db_backups())
        elif args.cmd == "create":
            _out(create_db_backup(args.tag))
        elif args.cmd == "restore":
            _out(restore_db_backup(args.file))


if __name__ == "__main__":
    main()
