"""Isolate tests from the user's durable EvoLens workspace."""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="evolens-tests-"))
os.environ["EVOLENS_DATABASE_URL"] = f"sqlite:///{_TEST_ROOT / 'evolens-test.db'}"
os.environ["EVOLENS_RUNTIME_DIR"] = str(_TEST_ROOT / "runtime")


@atexit.register
def _remove_test_workspace() -> None:
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)
