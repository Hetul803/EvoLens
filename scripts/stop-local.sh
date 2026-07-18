#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="$project_root/.evolens/run"

stop_recorded() {
  local name="$1"
  local pid_file="$2"
  if [[ ! -f "$pid_file" ]]; then
    echo "$name: no recorded process"
    return
  fi
  local process_id
  process_id="$(<"$pid_file")"
  if [[ ! "$process_id" =~ ^[0-9]+$ ]] || ! kill -0 "$process_id" 2>/dev/null; then
    echo "$name: removed stale PID record"
    rm -f "$pid_file"
    return
  fi
  kill "$process_id"
  for _ in {1..20}; do
    if ! kill -0 "$process_id" 2>/dev/null; then
      rm -f "$pid_file"
      echo "$name: stopped"
      return
    fi
    sleep 0.25
  done
  kill -KILL "$process_id" 2>/dev/null || true
  rm -f "$pid_file"
  echo "$name: force-stopped after graceful timeout"
}

stop_recorded "Web" "$state_dir/web.pid"
stop_recorded "API" "$state_dir/api.pid"
