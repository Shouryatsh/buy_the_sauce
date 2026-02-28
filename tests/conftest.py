"""conftest.py – shared pytest fixtures."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Redirect all DB access to a temp file so tests don't pollute the project."""
    db_file = tmp_path / "test_bts.db"
    monkeypatch.setenv("BTS_DB_PATH", str(db_file))
