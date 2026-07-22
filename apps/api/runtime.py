"""Runtime configuration shared by local-full and hosted-reference deployments."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

DEPLOYMENT_MODES = {"local_full", "hosted_reference"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _csv(*names: str, default: str = "") -> tuple[str, ...]:
    raw = default
    for name in names:
        value = os.getenv(name)
        if value is not None:
            raw = value
            break
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _positive_int(*names: str, default: int) -> int:
    raw = next((os.getenv(name) for name in names if os.getenv(name) is not None), None)
    value = default if raw is None or not raw.strip() else int(raw)
    if value <= 0:
        raise RuntimeError(f"{names[0]} must be a positive integer")
    return value


def _positive_float(*names: str, default: float) -> float:
    raw = next((os.getenv(name) for name in names if os.getenv(name) is not None), None)
    value = default if raw is None or not raw.strip() else float(raw)
    if value <= 0:
        raise RuntimeError(f"{names[0]} must be positive")
    return value


def _boolean(name: str, *, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class RuntimeSettings:
    deployment_mode: str
    data_dir: Path
    cors_origins: tuple[str, ...]
    trusted_hosts: tuple[str, ...]
    public_web_url: str | None
    api_docs_enabled: bool
    request_limit_bytes: int
    requests_per_minute: int
    gpt_calls_per_session: int
    gpt_cost_per_session_usd: float
    max_concurrent_jobs: int
    trust_proxy_headers: bool
    allow_insecure_hosted_http: bool

    @property
    def hosted_reference(self) -> bool:
        return self.deployment_mode == "hosted_reference"

    @classmethod
    def from_env(cls, *, root: Path | None = None) -> RuntimeSettings:
        project_root = root or Path(__file__).resolve().parents[2]
        mode = os.getenv("EVOLENS_DEPLOYMENT_MODE", "local_full").strip()
        if mode not in DEPLOYMENT_MODES:
            allowed = ", ".join(sorted(DEPLOYMENT_MODES))
            raise RuntimeError(f"EVOLENS_DEPLOYMENT_MODE must be one of: {allowed}")
        default_data = Path("/data") if mode == "hosted_reference" else project_root / ".evolens"
        data_dir = Path(os.getenv("EVOLENS_DATA_DIR", str(default_data))).expanduser()
        if not data_dir.is_absolute():
            data_dir = project_root / data_dir
        local_origins = "http://127.0.0.1:3000,http://localhost:3000"
        origins = _csv("CORS_ORIGINS", "EVOLENS_CORS_ORIGINS", default=local_origins)
        hosts = _csv(
            "TRUSTED_HOSTS",
            "EVOLENS_TRUSTED_HOSTS",
            default="127.0.0.1,localhost,testserver" if mode == "local_full" else "",
        )
        docs_default = mode == "local_full"
        docs_enabled = _boolean("EVOLENS_ENABLE_API_DOCS", default=docs_default)
        maximum_upload_mb = _positive_int(
            "MAX_UPLOAD_MB",
            "EVOLENS_MAX_UPLOAD_MB",
            default=1 if mode == "hosted_reference" else 250,
        )
        return cls(
            deployment_mode=mode,
            data_dir=data_dir.resolve(),
            cors_origins=origins,
            trusted_hosts=hosts,
            public_web_url=os.getenv("PUBLIC_WEB_URL") or None,
            api_docs_enabled=docs_enabled,
            request_limit_bytes=maximum_upload_mb * 1024 * 1024,
            requests_per_minute=_positive_int("EVOLENS_REQUESTS_PER_MINUTE", default=60),
            gpt_calls_per_session=_positive_int(
                "GPT_MAX_CALLS_PER_SESSION",
                "EVOLENS_GPT_MAX_CALLS_PER_PROJECT",
                default=2 if mode == "hosted_reference" else 5,
            ),
            gpt_cost_per_session_usd=_positive_float(
                "GPT_MAX_COST_PER_SESSION_USD",
                "EVOLENS_GPT_MAX_PROJECT_SPEND_USD",
                default=0.25,
            ),
            max_concurrent_jobs=_positive_int("MAX_CONCURRENT_JOBS", default=1),
            trust_proxy_headers=_boolean("EVOLENS_TRUST_PROXY_HEADERS", default=False),
            allow_insecure_hosted_http=_boolean(
                "EVOLENS_ALLOW_INSECURE_HOSTED_HTTP", default=False
            ),
        )

    def validate(self) -> list[str]:
        """Return warnings and raise for unsafe hosted-reference configuration."""

        warnings: list[str] = []
        if not self.hosted_reference:
            if not os.getenv("OPENAI_API_KEY"):
                warnings.append("OPENAI_API_KEY is absent; GPT runs in labeled offline mode.")
            return warnings
        if not self.data_dir.is_absolute():
            raise RuntimeError("EVOLENS_DATA_DIR must be absolute in hosted_reference mode")
        if not self.public_web_url:
            raise RuntimeError("PUBLIC_WEB_URL is required in hosted_reference mode")
        if not self.cors_origins or "*" in self.cors_origins:
            raise RuntimeError(
                "hosted_reference requires explicit CORS_ORIGINS; wildcard is unsafe"
            )
        if self.public_web_url.rstrip("/") not in {item.rstrip("/") for item in self.cors_origins}:
            raise RuntimeError("PUBLIC_WEB_URL must be included exactly in CORS_ORIGINS")
        if not self.trusted_hosts or "*" in self.trusted_hosts:
            raise RuntimeError(
                "hosted_reference requires explicit TRUSTED_HOSTS; wildcard is unsafe"
            )
        urls = (*self.cors_origins, self.public_web_url)
        for value in urls:
            parsed = urlparse(value)
            if parsed.scheme == "https":
                continue
            loopback = parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS
            if not (self.allow_insecure_hosted_http and loopback):
                raise RuntimeError(
                    "hosted_reference URLs must use HTTPS outside loopback smoke tests"
                )
        if self.api_docs_enabled:
            warnings.append("API documentation is explicitly enabled in hosted_reference mode.")
        if not os.getenv("OPENAI_API_KEY"):
            warnings.append("OPENAI_API_KEY is absent; GPT runs in labeled offline mode.")
        if not (
            os.getenv("OPENAI_INPUT_COST_PER_MILLION")
            and os.getenv("OPENAI_OUTPUT_COST_PER_MILLION")
        ):
            warnings.append(
                "GPT cost rates are not configured; call and token guards remain active, but "
                "local USD metering is unavailable."
            )
        return warnings


def runtime_settings() -> RuntimeSettings:
    """Read current environment values; useful for isolated deployment tests."""

    return RuntimeSettings.from_env()


def default_database_url() -> str:
    settings = runtime_settings()
    return f"sqlite:///{settings.data_dir / 'evolens.db'}"
