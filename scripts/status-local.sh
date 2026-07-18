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
web_host="${EVOLENS_WEB_HOST:-127.0.0.1}"
web_port="${WEB_PORT:-${EVOLENS_WEB_PORT:-3000}}"
state_dir="$project_root/.evolens/run"

show_process() {
  local name="$1"
  local pid_file="$2"
  if [[ -f "$pid_file" ]]; then
    local process_id
    process_id="$(<"$pid_file")"
    if [[ "$process_id" =~ ^[0-9]+$ ]] && kill -0 "$process_id" 2>/dev/null; then
      echo "$name process: running (PID $process_id)"
      return
    fi
  fi
  echo "$name process: stopped"
}

show_process "API" "$state_dir/api.pid"
show_process "Web" "$state_dir/web.pid"

if curl --fail --silent "http://${api_host}:${api_port}/health" >/dev/null 2>&1; then
  echo "API health: healthy at http://${api_host}:${api_port}"
else
  echo "API health: unavailable"
fi
if curl --fail --silent "http://${web_host}:${web_port}" >/dev/null 2>&1; then
  echo "Web health: healthy at http://${web_host}:${web_port}"
else
  echo "Web health: unavailable"
fi
