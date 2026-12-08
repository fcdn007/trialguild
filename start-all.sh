#!/usr/bin/env bash
# 一键启动：FastAPI 后端(:8000) + Next.js 前端(:3000)
# 用法:
#   ./start-all.sh            # 启动全部（前端 dev 模式）
#   ./start-all.sh --setup    # 首次使用：装后端/前端依赖
#   ./start-all.sh --prod     # 前端用生产模式（next build && next start）
set -euo pipefail

# 沙箱/宿主环境常带 NODE_ENV=production，会导致 npm 跳过 devDependencies、
# next dev 行为异常。这里统一清掉，由 next 自行设置。
unset NODE_ENV

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGS="$ROOT/logs"
API_PORT=8000
WEB_PORT=3000
mkdir -p "$LOGS"

SETUP=0; PROD=0
for arg in "$@"; do
  case "$arg" in
    --setup) SETUP=1 ;;
    --prod)  PROD=1 ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "未知参数: $arg（可选 --setup / --prod / --help）" >&2; exit 2 ;;
  esac
done

# ---------- Python 解释器 ----------
PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "[错误] 未找到 $ROOT/.venv/bin/python。请先创建 venv 并安装依赖。" >&2
  exit 1
fi
echo "[0/4] Python: $PY"

# ---------- 首次安装 ----------
if [ "$SETUP" = 1 ]; then
  echo "[setup] 安装后端依赖（fastapi / uvicorn / pydantic-settings）…"
  "$PY" -m pip install -q "fastapi>=0.115,<0.140" "uvicorn[standard]>=0.30" "pydantic-settings>=2.5"
  if [ ! -d "$ROOT/web/node_modules" ]; then
    echo "[setup] 安装前端依赖（npm install）…"
    (cd "$ROOT/web" && npm install)
  fi
fi

# ---------- 依赖自检 ----------
if ! "$PY" -c "import uvicorn, fastapi" >/dev/null 2>&1; then
  echo "[错误] 缺少后端依赖（uvicorn / fastapi）。首次使用请运行：./start-all.sh --setup" >&2
  exit 1
fi
if [ ! -d "$ROOT/web/node_modules" ]; then
  echo "[错误] 缺少前端依赖 web/node_modules。首次使用请运行：./start-all.sh --setup" >&2
  exit 1
fi

# ---------- 端口预检 ----------
for p in "$API_PORT" "$WEB_PORT"; do
  if curl -s -o /dev/null -m 2 "http://127.0.0.1:$p"; then
    echo "[错误] 端口 $p 已被占用。请先停止占用进程再运行本脚本。" >&2
    exit 1
  fi
done

cleanup() {
  echo
  echo "[stop] 停止后端(:$API_PORT) / 前端(:$WEB_PORT)…"
  [ -n "${API_PID:-}" ] && kill "$API_PID" 2>/dev/null || true
  [ -n "${WEB_PID:-}" ] && kill "$WEB_PID" 2>/dev/null || true
  wait 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM

echo "[1/4] FastAPI 后端:  http://127.0.0.1:$API_PORT  （日志 logs/api.log）"
( cd "$ROOT" && PYTHONPATH="$ROOT/backend:$ROOT" "$PY" -m uvicorn app.main:app \
    --host 127.0.0.1 --port "$API_PORT" >"$LOGS/api.log" 2>&1 ) &
API_PID=$!

if [ "$PROD" = 1 ]; then
  echo "[2/4] Next.js 前端（生产模式）: http://127.0.0.1:$WEB_PORT  （日志 logs/web.log）"
  ( cd "$ROOT/web" && npm run build >/dev/null 2>&1 && npm run start >"$LOGS/web.log" 2>&1 ) &
else
  echo "[2/4] Next.js 前端（dev）: http://127.0.0.1:$WEB_PORT  （日志 logs/web.log）"
  ( cd "$ROOT/web" && npm run dev >"$LOGS/web.log" 2>&1 ) &
fi
WEB_PID=$!

echo
echo "[3/4] 全部服务启动中。浏览器访问 http://127.0.0.1:$WEB_PORT"
echo "      查看日志: tail -F logs/api.log logs/web.log"
echo "      按 Ctrl+C 停止全部服务"
tail -n +1 -F "$LOGS/api.log" "$LOGS/web.log"
