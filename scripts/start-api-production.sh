#!/usr/bin/env sh
set -eu

case "${1:-serve}" in
  migrate)
    set -- python /workspace/scripts/migrate.py
    ;;
  serve)
    set -- python -m uvicorn apps.api.main:app \
      --host 0.0.0.0 \
      --port "${PORT:-8000}" \
      --log-level "$(printf '%s' "${LOG_LEVEL:-INFO}" | tr '[:upper:]' '[:lower:]')" \
      --proxy-headers \
      --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
    ;;
  *)
    printf 'Unknown API launcher mode: %s\n' "$1" >&2
    exit 64
    ;;
esac

if [ "$(id -u)" -eq 0 ]; then
  data_dir="${EVOLENS_DATA_DIR:-/data}"
  mkdir -p "$data_dir"
  chown -R evolens:evolens "$data_dir"
  exec setpriv --reuid=evolens --regid=evolens --init-groups "$@"
fi

exec "$@"
