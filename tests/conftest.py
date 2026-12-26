"""Pytest configuration isolating all tests onto a temporary SQLite database."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TMP_DB_DIR = tempfile.TemporaryDirectory(prefix="aegis_pytest_")
_TMP_DB_PATH = Path(_TMP_DB_DIR.name) / "test_aegis.db"
os.environ.setdefault("DB_URL", f"sqlite+aiosqlite:///{_TMP_DB_PATH.as_posix()}")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("SECURITY_API_KEY", "")


@pytest.fixture(autouse=True, scope="session")
def _setup_test_db():
    from src.core.database import reconfigure_database

    reconfigure_database(
        sync_url=f"sqlite:///{_TMP_DB_PATH.as_posix()}",
        async_url=f"sqlite+aiosqlite:///{_TMP_DB_PATH.as_posix()}",
    )
    yield
    _TMP_DB_DIR.cleanup()
