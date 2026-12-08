#!/usr/bin/env python3
"""
供小豆云电脑 cron 定时执行的脚本（建议每个交易日 15:30 和 21:30 各跑一次）：
1. 同步所有正式持仓与观察池的国内最新行情/净值
2. 刷新观察池标的的近 1 年最大回撤与价格分位排雷指标
3. 记录当日资产净值快照（用于画资产 vs 本金 / 个人净值曲线）
4. 重新生成 data/ai_portfolio_report.md 和 data/ai_portfolio_snapshot.json 供小豆 AI 读取
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.analytics import export_ai_analysis_bundle, record_today_snapshot
from backend.db import init_db, list_watchlist, update_watchlist_item
from backend.market import fetch_1y_risk_stats, sync_all_prices


def main() -> None:
    init_db()
    print("[1/4] 同步国内最新行情与净值...")
    sync_res = sync_all_prices()
    print(f"  -> 持仓更新 {sync_res['updated_count']} 只，失败 {sync_res['failed_count']} 只，观察池更新 {sync_res['watchlist_updated']} 只")

    print("[2/4] 刷新观察池近 1 年回撤与分位排雷指标...")
    wl_refreshed = 0
    for w in list_watchlist():
        if not w["code"] or w["market"] == "manual":
            continue
        stats = fetch_1y_risk_stats(w["code"], w["market"])
        if stats:
            update_watchlist_item(
                w["id"],
                {
                    "current_price": stats["current_price"],
                    "year_return_pct": stats["year_return_pct"],
                    "year_max_drawdown_pct": stats["year_max_drawdown_pct"],
                    "year_percentile": stats["year_percentile"],
                    "volatility_level": stats["volatility_level"],
                    "stats_updated_at": stats["stats_updated_at"],
                },
            )
            wl_refreshed += 1
    print(f"  -> 观察池 1 年排雷指标更新 {wl_refreshed} 条")

    print("[3/4] 记录今日资产与单位净值快照...")
    snap = record_today_snapshot()
    print(f"  -> {snap['snap_date']}: 总资产 ¥{snap['total_assets']:.2f} | 净投入 ¥{snap['net_principal']:.2f} | 单位净值 {snap['unit_nav']:.4f}")

    print("[4/4] 导出小豆 AI 仓库分析数据包...")
    bundle = export_ai_analysis_bundle()
    print(f"  -> 已生成 {bundle['markdown_path']} 和 {bundle['json_path']}")


if __name__ == "__main__":
    main()
