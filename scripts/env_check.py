#!/usr/bin/env python3
"""Validate EvoLens environment values without printing secret contents."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.runtime import RuntimeSettings  # noqa: E402

REQUIRED_TEMPLATE_KEYS = {
    "EVOLENS_DEPLOYMENT_MODE",
    "EVOLENS_DATA_DIR",
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "CORS_ORIGINS",
    "TRUSTED_HOSTS",
    "PUBLIC_WEB_URL",
    "GPT_MAX_CALLS_PER_SESSION",
    "GPT_MAX_COST_PER_SESSION_USD",
    "MAX_CONCURRENT_JOBS",
    "MAX_UPLOAD_MB",
    "LOG_LEVEL",
    "NEXT_PUBLIC_API_BASE_URL",
    "NEXT_PUBLIC_DEPLOYMENT_MODE",
}


def parse_template(path: Path) -> tuple[dict[str, str], set[str]]:
    active: dict[str, str] = {}
    documented: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        candidate = line[1:].strip() if line.startswith("#") else line
        if not candidate or "=" not in candidate:
            continue
        key, value = candidate.split("=", 1)
        key = key.strip()
        if not key.replace("_", "").isalnum():
            continue
        documented.add(key)
        if not line.startswith("#"):
            active[key] = value.strip()
    return active, documented


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args()

    values: dict[str, str] = {}
    documented: set[str] = set()
    if args.env_file:
        if not args.env_file.is_file():
            print(f"ERROR: environment file does not exist: {args.env_file}")
            return 1
        values, documented = parse_template(args.env_file)
        for key, value in values.items():
            os.environ[key] = value

    errors: list[str] = []
    warnings: list[str] = []
    if args.template:
        missing = sorted(REQUIRED_TEMPLATE_KEYS - documented)
        if missing:
            errors.append("environment template is missing: " + ", ".join(missing))

    try:
        settings = RuntimeSettings.from_env(root=ROOT)
        warnings.extend(settings.validate())
    except (RuntimeError, ValueError) as exc:
        errors.append(str(exc))
        settings = None

    mode = os.getenv("EVOLENS_DEPLOYMENT_MODE", "local_full")
    if mode == "hosted_reference":
        for name in ("PUBLIC_WEB_URL", "CORS_ORIGINS"):
            for value in os.getenv(name, "").split(","):
                parsed = urlparse(value.strip())
                if parsed.hostname in {"127.0.0.1", "localhost"}:
                    errors.append(f"{name} must not use localhost in production")
        if os.getenv("EVOLENS_ENABLE_API_DOCS", "false").lower() in {"1", "true", "yes"}:
            warnings.append("Public API documentation is enabled.")
        if settings and not args.template:
            if not settings.data_dir.exists():
                errors.append(f"persistent data path is missing: {settings.data_dir}")
            elif not os.access(settings.data_dir, os.W_OK):
                errors.append(f"persistent data path is not writable: {settings.data_dir}")
            canonical = ROOT / "data" / "showcases"
            if os.access(canonical, os.W_OK):
                warnings.append(
                    "Canonical reference files are writable by this process; production images "
                    "should keep them root-owned while the service runs as non-root."
                )
    if not os.getenv("OPENAI_API_KEY"):
        warning = "OPENAI_API_KEY is absent; GPT stays in labeled offline mode."
        if warning not in warnings:
            warnings.append(warning)
    if os.getenv("NEXT_PUBLIC_OPENAI_API_KEY"):
        errors.append("NEXT_PUBLIC_OPENAI_API_KEY must never be defined")

    print(f"Environment mode: {mode}")
    for warning in dict.fromkeys(warnings):
        print(f"WARNING: {warning}")
    for error in dict.fromkeys(errors):
        print(f"ERROR: {error}")
    if errors:
        return 1
    print("Environment validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
