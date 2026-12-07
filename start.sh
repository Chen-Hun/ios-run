#!/usr/bin/env bash
# iOSRealRun Modern 启动脚本（macOS / Linux）
# 首次运行会自动创建 .venv 并安装依赖。不需要 root。
# 运行中按 Ctrl+C 停止会自动恢复真实定位。

set -euo pipefail
cd "$(dirname "$0")"

PY=".venv/bin/python"

if [ ! -x "$PY" ]; then
    echo "[1/3] 创建虚拟环境 .venv ..."
    python3 -m venv .venv
fi

if ! "$PY" -c "import pymobiledevice3" >/dev/null 2>&1; then
    echo "[2/3] 安装依赖（首次会稍慢）..."
    "$PY" -m pip install --upgrade pip
    "$PY" -m pip install -r requirements.txt
fi

if [ ! -f config.yaml ]; then
    cp config.example.yaml config.yaml
    echo "[3/3] 已根据 config.example.yaml 生成 config.yaml，请按需修改。"
fi

echo
exec "$PY" -m iosrealrun "$@"
