#!/usr/bin/env sh
set -eu

exec python -m uvicorn apps.api.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --log-level "$(printf '%s' "${LOG_LEVEL:-INFO}" | tr '[:upper:]' '[:lower:]')" \
  --proxy-headers \
  --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
