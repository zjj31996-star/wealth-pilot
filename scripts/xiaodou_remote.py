#!/usr/bin/env python3
"""
WealthPilot · 小豆 AI 远程安全编辑工具（纯标准库，零额外依赖）
================================================================
当 WealthPilot 部署在 24 小时在线的 VPS（https://v.yuchenhub.xyz/wealth-app）时，
小豆云电脑无需本地运行数据库，直接通过本脚本 + X-API-Key 远程读写、校准持仓、
推草稿箱、推新技巧卡、跑排雷体检、自动快照备份与回滚。

配置方式（保存在小豆本地 ~/.wealth_remote.json，权限 600）：
  {"base_url": "https://v.yuchenhub.xyz/wealth-app", "api_key": "wp_xxx"}
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

CFG_PATH = Path.home() / ".wealth_remote.json"


def _load_cfg() -> dict:
    base = os.getenv("WEALTH_REMOTE_URL", "").strip()
    key = os.getenv("WEALTH_API_KEY", "").strip()
    if CFG_PATH.exists():
        try:
            d = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            base = base or d.get("base_url", "")
            key = key or d.get("api_key", "")
        except Exception:
            pass
    if not base or not key:
        raise SystemExit(
            f"请先配置连接信息：python3 scripts/xiaodou_remote.py init --url https://v.yuchenhub.xyz/wealth-app --api-key <你的API_KEY>"
        )
    return {"base_url": base.rstrip("/"), "api_key": key}


def _req(method: str, path: str, body: Optional[Any] = None) -> Any:
    cfg = _load_cfg()
    url = cfg["base_url"] + path
    headers = {"X-API-Key": cfg["api_key"], "User-Agent": "WealthPilot-XiaodouRemote/1.3"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_text = e.read().decode("utf-8", errors="ignore")
        raise SystemExit(f"HTTP {e.code} {url}: {err_text}")
    except Exception as e:
        raise SystemExit(f"请求失败 {url}: {e}")


def _load_json_arg(raw: str) -> Any:
    p = Path(raw)
    if p.exists() and p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(raw)


def _out(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="WealthPilot 小豆远程 HTTPS 数据编辑工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="保存 VPS 地址与 X-API-Key 到 ~/.wealth_remote.json (600)")
    p_init.add_argument("--url", required=True)
    p_init.add_argument("--api-key", required=True)

    sub.add_parser("inspect", help="获取全部总览、账户、持仓、观察池、定投、草稿与近期流水")
    sub.add_parser("report", help="在 VPS 导出并返回最新 Markdown 体检报告")
    sub.add_parser("sync", help="触发 VPS 刷新全部国内 ETF/基金行情并存今日快照")

    p_h = sub.add_parser("holding-edit", help="直接校准/修改某只持仓（份额、均价、现价、板块、逻辑）")
    p_h.add_argument("--id", type=int, required=True)
    p_h.add_argument("--json", required=True, help='例如 \'{"shares":5.5,"current_price":635}\'')

    p_hd = sub.add_parser("holding-delete", help="删除持仓标的")
    p_hd.add_argument("--id", type=int, required=True)

    p_tx = sub.add_parser("tx-add", help="直接写入一笔正式交易")
    p_tx.add_argument("--json", required=True)

    p_txe = sub.add_parser("tx-edit", help="修改已有交易（日期/金额/理由/复盘）")
    p_txe.add_argument("--id", type=int, required=True)
    p_txe.add_argument("--json", required=True)

    p_txd = sub.add_parser("tx-delete", help="删除错账并自动回滚持仓/现金")
    p_txd.add_argument("--id", type=int, required=True)

    p_dr = sub.add_parser("draft-add", help="推送一条或批量 JSON 到「待核对草稿箱」")
    p_dr.add_argument("--json", required=True)

    p_k = sub.add_parser("knowledge-add", help="推送新理财技巧卡到手机成长学院")
    p_k.add_argument("--json", required=True)

    p_w = sub.add_parser("watchlist-add", help="推送新板块研学卡到观察池")
    p_w.add_argument("--json", required=True)

    p_w1 = sub.add_parser("watchlist-1y", help="对观察池某条目触发近 1 年最大回撤与分位排雷")
    p_w1.add_argument("--id", type=int, required=True)

    p_bk = sub.add_parser("backup-create", help="写操作前在 VPS 创建一次安全快照备份")
    p_bk.add_argument("--tag", default="xiaodou_remote")

    sub.add_parser("backup-list", help="查看 VPS 上的备份列表")

    p_bkr = sub.add_parser("backup-restore", help="回滚 VPS 数据库到指定快照")
    p_bkr.add_argument("--file", required=True)

    args = parser.parse_args()

    if args.cmd == "init":
        CFG_PATH.write_text(
            json.dumps({"base_url": args.url.rstrip("/"), "api_key": args.api_key.strip()}, indent=2),
            encoding="utf-8",
        )
        try:
            os.chmod(CFG_PATH, 0o600)
        except Exception:
            pass
        _out({"ok": True, "saved_to": str(CFG_PATH), "health": _req("GET", "/api/health")})
    elif args.cmd == "inspect":
        _out({
            "dashboard": _req("GET", "/api/dashboard"),
            "accounts": _req("GET", "/api/accounts"),
            "holdings": _req("GET", "/api/holdings"),
            "watchlist": _req("GET", "/api/watchlist"),
            "dca_plans": _req("GET", "/api/dca-plans"),
            "pending_drafts": _req("GET", "/api/drafts?status=pending"),
            "recent_transactions": _req("GET", "/api/transactions?limit=25"),
        })
    elif args.cmd == "report":
        res = _req("POST", "/api/ai/export")
        print(res["markdown"])
    elif args.cmd == "sync":
        _out(_req("POST", "/api/market/sync"))
    elif args.cmd == "holding-edit":
        _req("POST", "/api/backups?tag=remote_hold_edit")
        _out(_req("PATCH", f"/api/holdings/{args.id}", _load_json_arg(args.json)))
    elif args.cmd == "holding-delete":
        _req("POST", "/api/backups?tag=remote_hold_del")
        _out(_req("DELETE", f"/api/holdings/{args.id}"))
    elif args.cmd == "tx-add":
        _req("POST", "/api/backups?tag=remote_tx_add")
        _out(_req("POST", "/api/transactions", _load_json_arg(args.json)))
    elif args.cmd == "tx-edit":
        _req("POST", "/api/backups?tag=remote_tx_edit")
        _out(_req("PATCH", f"/api/transactions/{args.id}", _load_json_arg(args.json)))
    elif args.cmd == "tx-delete":
        _req("POST", "/api/backups?tag=remote_tx_del")
        _out(_req("DELETE", f"/api/transactions/{args.id}?rollback=true"))
    elif args.cmd == "draft-add":
        _out(_req("POST", "/api/drafts", _load_json_arg(args.json)))
    elif args.cmd == "knowledge-add":
        body = _load_json_arg(args.json)
        if isinstance(body, list):
            _out([_req("POST", "/api/knowledge", x) for x in body])
        else:
            _out(_req("POST", "/api/knowledge", body))
    elif args.cmd == "watchlist-add":
        body = _load_json_arg(args.json)
        if isinstance(body, list):
            _out([_req("POST", "/api/watchlist", x) for x in body])
        else:
            _out(_req("POST", "/api/watchlist", body))
    elif args.cmd == "watchlist-1y":
        _out(_req("POST", f"/api/watchlist/{args.id}/analyze-1y"))
    elif args.cmd == "backup-create":
        _out(_req("POST", f"/api/backups?tag={urllib.parse.quote(args.tag)}"))
    elif args.cmd == "backup-list":
        _out(_req("GET", "/api/backups"))
    elif args.cmd == "backup-restore":
        _out(_req("POST", f"/api/backups/{urllib.parse.quote(args.file)}/restore"))


if __name__ == "__main__":
    main()
