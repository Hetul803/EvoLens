#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

api_host="${API_HOST:-${EVOLENS_HOST:-127.0.0.1}}"
api_port="${API_PORT:-${EVOLENS_API_PORT:-8000}}"
web_port="${WEB_PORT:-${EVOLENS_WEB_PORT:-3000}}"
export NEXT_PUBLIC_API_BASE_URL="${NEXT_PUBLIC_API_BASE_URL:-${NEXT_PUBLIC_API_URL:-http://${api_host}:${api_port}}}"
export PYTHONPATH="${project_root}/packages/evolens_engine/src:${PYTHONPATH:-}"

children=()
stop_children() {
  local child
  for child in "${children[@]:-}"; do
    kill "$child" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap stop_children EXIT INT TERM

if [[ ! -x .venv/bin/python ]]; then
  echo "Python environment not found. Run 'make install' first." >&2
  exit 2
fi
mkdir -p .evolens

.venv/bin/python -m uvicorn apps.api.main:app \
  --reload \
  --reload-dir apps/api \
  --reload-dir packages/evolens_engine/src \
  --host "$api_host" \
  --port "$api_port" &
children+=("$!")

npm --prefix apps/web run dev -- --port "$web_port" &
children+=("$!")

echo "EvoLens web: http://127.0.0.1:${web_port}"
echo "EvoLens API: http://${api_host}:${api_port}"

while :; do
  for child in "${children[@]}"; do
    if ! kill -0 "$child" 2>/dev/null; then
      wait "$child"
      exit $?
    fi
  done
  sleep 1
done
