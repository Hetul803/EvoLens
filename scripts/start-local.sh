#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example; live GPT remains disabled until OPENAI_API_KEY is set."
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

api_host="${API_HOST:-${EVOLENS_HOST:-127.0.0.1}}"
api_port="${API_PORT:-${EVOLENS_API_PORT:-8000}}"
web_host="${EVOLENS_WEB_HOST:-127.0.0.1}"
web_port="${WEB_PORT:-${EVOLENS_WEB_PORT:-3000}}"
state_dir="$project_root/.evolens/run"
log_dir="$project_root/.evolens/logs"
api_pid_file="$state_dir/api.pid"
web_pid_file="$state_dir/web.pid"

mkdir -p "$state_dir" "$log_dir"

process_alive() {
  local pid_file="$1"
  [[ -f "$pid_file" ]] || return 1
  local process_id
  process_id="$(<"$pid_file")"
  [[ "$process_id" =~ ^[0-9]+$ ]] && kill -0 "$process_id" 2>/dev/null
}

if process_alive "$api_pid_file" || process_alive "$web_pid_file"; then
  echo "EvoLens already has a recorded local process. Run 'make status' or 'make stop'."
  exit 0
fi

if lsof -nP -iTCP:"$api_port" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "API port $api_port is already in use; refusing to stop an unrelated process." >&2
  exit 2
fi
if lsof -nP -iTCP:"$web_port" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Web port $web_port is already in use; refusing to stop an unrelated process." >&2
  exit 2
fi

if [[ ! -x .venv/bin/python || ! -d apps/web/node_modules ]]; then
  echo "Installing missing Python or frontend dependencies..."
  make install
fi

if [[ ! -f data/showcases/hypso1-sea-land-cloud-v1.npz || ! -f data/showcases/ossl-icraf-isric-visnir-v1.npz ]]; then
  echo "Tracked public showcase derivatives are missing. Restore them before launching." >&2
  exit 2
fi

export NEXT_PUBLIC_API_BASE_URL="${NEXT_PUBLIC_API_BASE_URL:-${NEXT_PUBLIC_API_URL:-http://${api_host}:${api_port}}}"
export PYTHONPATH="$project_root/packages/evolens_engine/src:${PYTHONPATH:-}"

echo "Building the local web application..."
npm --prefix apps/web run build >"$log_dir/web-build.log" 2>&1

# Next.js standalone output intentionally omits static assets from the server bundle. Copy
# only the freshly generated public build assets into that bundle before launching it.
standalone_web_dir="$project_root/apps/web/.next/standalone/apps/web"
if [[ ! -f "$standalone_web_dir/server.js" ]]; then
  echo "Standalone web server was not produced. See $log_dir/web-build.log" >&2
  exit 1
fi
mkdir -p "$standalone_web_dir/.next"
cp -R "$project_root/apps/web/.next/static" "$standalone_web_dir/.next/"

nohup .venv/bin/python -m uvicorn apps.api.main:app \
  --host "$api_host" --port "$api_port" \
  >"$log_dir/api.log" 2>&1 &
api_pid=$!
echo "$api_pid" >"$api_pid_file"

api_ready=0
for _ in {1..90}; do
  if curl --fail --silent "http://${api_host}:${api_port}/health" >/dev/null 2>&1; then
    api_ready=1
    break
  fi
  if ! kill -0 "$api_pid" 2>/dev/null; then
    break
  fi
  sleep 1
done
if [[ "$api_ready" != "1" ]]; then
  echo "API did not become healthy. See $log_dir/api.log" >&2
  kill "$api_pid" 2>/dev/null || true
  rm -f "$api_pid_file"
  exit 1
fi

HOSTNAME="$web_host" PORT="$web_port" \
  nohup node "$standalone_web_dir/server.js" \
  >"$log_dir/web.log" 2>&1 &
web_pid=$!
echo "$web_pid" >"$web_pid_file"

web_ready=0
for _ in {1..60}; do
  if curl --fail --silent "http://${web_host}:${web_port}" >/dev/null 2>&1; then
    web_ready=1
    break
  fi
  if ! kill -0 "$web_pid" 2>/dev/null; then
    break
  fi
  sleep 1
done
if [[ "$web_ready" != "1" ]]; then
  echo "Web application did not become healthy. See $log_dir/web.log" >&2
  kill "$web_pid" "$api_pid" 2>/dev/null || true
  rm -f "$web_pid_file" "$api_pid_file"
  exit 1
fi

echo "EvoLens is running."
echo "Web: http://${web_host}:${web_port}"
echo "API: http://${api_host}:${api_port}"
echo "Logs: $log_dir"
