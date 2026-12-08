#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo ">>> 首次运行，正在创建 Python 虚拟环境并安装轻量依赖..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

PORT="${WEALTH_PORT:-8899}"
echo ">>> 启动 WealthPilot 理财成长仓库 (http://127.0.0.1:${PORT})..."
exec .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port "${PORT}"
