#!/usr/bin/env bash
# PB Drive AI 一鍵啟動（macOS / Linux）
#   ./start.sh         開發模式：後端 :8000 + 前端 :5173（熱更新）
#   ./start.sh prod    單一埠模式：先 build 前端，再由後端在 :8000 提供整個網站
#   ./start.sh public  公開模式：同 prod，再用 Cloudflare Tunnel 產生一個公開網址（需設定存取密碼）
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

if [ "$MODE" = "public" ]; then
  # ---- 存取密碼（公開網址一定要設）----
  if [ -z "${PBD_ACCESS_PASSWORD:-}" ]; then
    PWFILE="$ROOT/backend/data/.access_password"
    if [ -f "$PWFILE" ]; then
      PBD_ACCESS_PASSWORD="$(cat "$PWFILE")"
      echo "🔑 使用上次設定的存取密碼（要更換請刪除 backend/data/.access_password）"
    else
      while [ -z "${PBD_ACCESS_PASSWORD:-}" ]; do
        read -r -s -p "🔑 設定網站存取密碼（別人用這組密碼登入）：" PBD_ACCESS_PASSWORD; echo
      done
      mkdir -p "$ROOT/backend/data" && (umask 077 && printf '%s' "$PBD_ACCESS_PASSWORD" > "$PWFILE")
    fi
  fi
  export PBD_ACCESS_PASSWORD

  # ---- cloudflared（免帳號的 Quick Tunnel）----
  CF="$(command -v cloudflared || true)"
  if [ -z "$CF" ]; then
    CF="$ROOT/backend/models/bin/cloudflared"
    if [ ! -x "$CF" ]; then
      echo "⬇️  下載 cloudflared…"
      mkdir -p "$(dirname "$CF")"
      BASE="https://github.com/cloudflare/cloudflared/releases/latest/download"
      ARCH="$(uname -m)"; case "$ARCH" in x86_64|amd64) ARCH=amd64;; arm64|aarch64) ARCH=arm64;; esac
      if [ "$(uname -s)" = "Darwin" ]; then
        curl -fsSL "$BASE/cloudflared-darwin-$ARCH.tgz" | tar -xz -C "$(dirname "$CF")"
      else
        curl -fsSL -o "$CF" "$BASE/cloudflared-linux-$ARCH"
      fi
      chmod +x "$CF"
    fi
  fi

  echo "🏗️  建置前端…"
  (cd "$ROOT/frontend" && npm run build)
  (cd "$ROOT/backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) &
  PIDS+=($!)
  LOG="$ROOT/backend/data/tunnel.log"
  "$CF" tunnel --no-autoupdate --url http://127.0.0.1:8000 > "$LOG" 2>&1 &
  PIDS+=($!)
  echo "🌐 建立公開網址中…"
  URL=""
  for _ in $(seq 1 60); do
    URL="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | grep -v '//api\.' | head -1 || true)"
    [ -n "$URL" ] && break
    sleep 1
  done
  [ -z "$URL" ] && { echo "❌ 無法建立公開網址，詳見 $LOG"; exit 1; }
  echo
  echo "✅ 公開網址：$URL"
  echo "   本機：http://127.0.0.1:8000    密碼：你剛剛設定的那組"
  echo "   電腦要保持開機、這個視窗不要關。每次啟動網址都會不同。按 Ctrl+C 結束。"
  open_url "$URL" &
  wait
elif [ "$MODE" = "prod" ]; then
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
