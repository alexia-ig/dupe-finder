"""Runtime settings, read from the environment (no secret: only a file path)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
DB_PATH_ENV: Final = "DUPE_FINDER_DB_PATH"
DEFAULT_DB_PATH: Final = REPO_ROOT / "data" / "dev.duckdb"


def db_path() -> Path:
    """DuckDB file read by the API: `$DUPE_FINDER_DB_PATH`, else the dev database."""
    value = os.environ.get(DB_PATH_ENV)
    return Path(value).resolve() if value else DEFAULT_DB_PATH
