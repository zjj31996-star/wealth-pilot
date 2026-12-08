#!/usr/bin/env python3
"""
小豆 AI 专用导入工具（直接写入小豆云电脑本地 SQLite，无需记复杂 HTTP 命令）：

用法示例：
  1) 把小豆解析出来的账单/截图交易 JSON 推入「待核对草稿箱」：
     python scripts/xiaodou_import.py --drafts parsed_bills.json

  2) 把小豆定制的「新理财知识与技巧卡」推入手机 App 成长学院：
     python scripts/xiaodou_import.py --knowledge new_skill.json

  3) 把小豆调研好的「板块研学卡」推入手机 App 观察池：
     python scripts/xiaodou_import.py --sector pcb_research.json
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db import (
    create_draft,
    create_knowledge_card,
    create_watchlist_item,
    init_db,
)


def _load_json(file_path: str):
    return json.loads(Path(file_path).read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="WealthPilot 小豆 AI 数据导入助手")
    parser.add_argument("--drafts", help="JSON 文件路径（单条对象或数组），写入待核对草稿箱")
    parser.add_argument("--knowledge", help="JSON 文件路径（单条对象或数组），推送新技巧卡到成长学院")
    parser.add_argument("--sector", help="JSON 文件路径（单条对象或数组），导入板块研学卡到观察池")
    args = parser.parse_args()

    init_db()

    if args.drafts:
        data = _load_json(args.drafts)
        items = data if isinstance(data, list) else [data]
        for item in items:
            row = create_draft(item)
            print(f"[草稿箱] 已写入 #{row['id']}: {row['trade_date']} {row['action']} {row['holding_name']} ¥{row['amount']}")

    if args.knowledge:
        data = _load_json(args.knowledge)
        items = data if isinstance(data, list) else [data]
        for item in items:
            item.setdefault("source", "xiaodou_ai")
            row = create_knowledge_card(item)
            print(f"[成长学院] 已推送新技巧卡 #{row['id']}: [{row['level']}] {row['title']}")

    if args.sector:
        data = _load_json(args.sector)
        items = data if isinstance(data, list) else [data]
        for item in items:
            row = create_watchlist_item(item)
            print(f"[板块研学池] 已导入 #{row['id']}: #{row['sector']} - {row['name']} ({row['code']})")

    if not (args.drafts or args.knowledge or args.sector):
        parser.print_help()


if __name__ == "__main__":
    main()
