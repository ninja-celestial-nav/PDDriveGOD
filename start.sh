#!/usr/bin/env bash
# PB Drive AI 一鍵啟動（macOS / Linux）
#   ./start.sh         開發模式：後端 :8000 + 前端 :5173（熱更新）
#   ./start.sh prod    單一埠模式：先 build 前端，再由後端在 :8000 提供整個網站
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
MODE="${1:-dev}"

# ---- Python ----
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  done
fi
[ -z "$PY" ] && { echo "❌ 找不到 Python 3.10+，請先安裝：https://www.python.org/downloads/"; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' \
  || { echo "❌ 需要 Python 3.10 以上（目前：$("$PY" --version)）"; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "❌ 找不到 Node.js / npm，請先安裝 Node 18+：https://nodejs.org/"; exit 1; }

VENV="$ROOT/backend/.venv"
if [ ! -d "$VENV" ]; then
  echo "🐍 建立 Python 虛擬環境…"
  "$PY" -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
STAMP="$VENV/.req-installed"
if [ ! -f "$STAMP" ] || [ "$ROOT/backend/requirements.txt" -nt "$STAMP" ]; then
  echo "📦 安裝後端依賴（首次安裝 PyTorch 需要數分鐘）…"
  python -m pip install --upgrade pip >/dev/null
  python -m pip install -r "$ROOT/backend/requirements.txt"
  touch "$STAMP"
fi

if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "📦 安裝前端依賴…"
  (cd "$ROOT/frontend" && npm install)
fi

open_url() {
  sleep 3
  if command -v open >/dev/null 2>&1; then open "$1"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$1" >/dev/null 2>&1
  fi
}

PIDS=()
cleanup() { echo; echo "🛑 關閉服務…"; for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM

if [ "$MODE" = "prod" ]; then
  echo "🏗️  建置前端…"
  (cd "$ROOT/frontend" && npm run build)
  echo "🚀 啟動：http://127.0.0.1:8000"
  open_url "http://127.0.0.1:8000" &
  (cd "$ROOT/backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000)
else
  echo "🚀 啟動後端 http://127.0.0.1:8000"
  (cd "$ROOT/backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
  PIDS+=($!)
  echo "🚀 啟動前端 http://127.0.0.1:5173"
  (cd "$ROOT/frontend" && npm run dev -- --host 127.0.0.1 --port 5173) &
  PIDS+=($!)
  open_url "http://127.0.0.1:5173" &
  echo "✅ 已啟動，按 Ctrl+C 結束"
  wait
fi
