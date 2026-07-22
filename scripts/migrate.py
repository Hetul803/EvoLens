"""Apply EvoLens' additive schema migrations without starting the API server."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api import models as _models  # noqa: E402,F401 - registers SQLModel tables
from apps.api.database import initialize_database  # noqa: E402
from apps.api.runtime import runtime_settings  # noqa: E402


def main() -> None:
    settings = runtime_settings()
    settings.validate()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    initialize_database()
    print(f"EvoLens schema is ready for {settings.deployment_mode} mode.")


if __name__ == "__main__":
    main()
