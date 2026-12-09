"""Integration tests on a real database built by `make build` (DUPE_FINDER_DB_PATH).

Run with `make test-integration` (marker `integration`, excluded from `make test`).
"""

from __future__ import annotations

from collections.abc import Iterator

import duckdb
import pytest
from fastapi.testclient import TestClient

from api import settings
from api.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def real_db() -> Iterator[duckdb.DuckDBPyConnection]:
    path = settings.db_path()
    assert path.is_file(), f"no database at {path}: run `make build` first"
    with duckdb.connect(str(path), read_only=True) as connection:
        yield connection


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings.db_path())) as test_client:
        yield test_client


def test_marts_have_the_columns_the_api_reads(
    real_db: duckdb.DuckDBPyConnection, mart_columns: dict[str, dict[str, str]]
) -> None:
    """The unit-test schema (conftest) cannot drift from the real dbt marts."""
    missing: dict[str, list[str]] = {}
    for table, columns in mart_columns.items():
        rows = real_db.execute(
            "select column_name from information_schema.columns where table_name = ?",
            [table],
        ).fetchall()
        absent = sorted(set(columns) - {name for (name,) in rows})
        if absent:
            missing[table] = absent
    assert not missing, f"columns read by the API but missing in the marts: {missing}"


def test_routes_on_real_data(real_db: duckdb.DuckDBPyConnection, client: TestClient) -> None:
    code, brand = real_db.execute(
        """
        select similarity.code, product.brands
        from fct_product_similarity as similarity
        inner join dim_product as product on similarity.product_key = product.product_key
        where similarity.neighbor_rank = 1 and product.brands is not null
        order by similarity.code
        limit 1
        """
    ).fetchall()[0]

    assert client.get("/health").json()["product_count"] > 0
    found = client.get("/products/search", params={"q": brand, "limit": 50}).json()
    assert found, f"search for brand {brand!r} found nothing"

    detail = client.get(f"/products/{code}").json()
    assert detail["code"] == code
    assert len(detail["ingredients"]) >= 3

    dupes = client.get(f"/products/{code}/dupes").json()["dupes"]
    assert 1 <= len(dupes) <= 5
    assert [dupe["rank"] for dupe in dupes] == list(range(1, len(dupes) + 1))
    assert all(0 <= dupe["score"] <= 100 for dupe in dupes)
    assert all(1 <= len(dupe["top_shared_ingredients"]) <= 5 for dupe in dupes)
