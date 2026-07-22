from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def test_clean_migration_creates_expected_schema(tmp_path: Path) -> None:
    database = tmp_path / "evolens.db"
    environment = os.environ.copy()
    environment.update(
        {
            "EVOLENS_DEPLOYMENT_MODE": "local_full",
            "EVOLENS_DATA_DIR": str(tmp_path),
            "EVOLENS_DATABASE_URL": f"sqlite:///{database}",
        }
    )
    result = subprocess.run(
        [sys.executable, "scripts/migrate.py", "--check"],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "schema is ready" in result.stdout
    assert database.is_file()
    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        }
    assert {"projectrecord", "project_activity_v3", "schema_migrations"}.issubset(tables)
