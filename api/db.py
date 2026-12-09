"""Read-only access to the DuckDB file produced by dbt.

One connection per request, closed right away: DuckDB locks the file, and a
connection held open by the API would block `make build`. Opening a read-only
connection costs a few milliseconds.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb

Row = dict[str, Any]


class DatabaseUnavailableError(RuntimeError):
    """The DuckDB file is missing or cannot be opened."""


@contextmanager
def connect(path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open `path` read-only; raise DatabaseUnavailableError if it cannot be opened."""
    if not path.is_file():
        raise DatabaseUnavailableError(f"DuckDB file not found: {path}")
    try:
        connection = duckdb.connect(str(path), read_only=True)
    except duckdb.Error as error:
        raise DatabaseUnavailableError(f"cannot open {path}: {error}") from error
    try:
        yield connection
    finally:
        connection.close()


def fetch_all(
    connection: duckdb.DuckDBPyConnection, sql: str, params: Sequence[object] = ()
) -> list[Row]:
    """Run a parameterized query and return rows as dicts keyed by column name."""
    cursor = connection.execute(sql, list(params))
    columns = [column[0] for column in cursor.description or ()]
    return [dict(zip(columns, values, strict=True)) for values in cursor.fetchall()]
