"""A small DuckDB database shaped like the dbt marts read by the API.

Only the columns the API reads are created. test_integration.py checks that they
exist with the same names in the real marts, so this schema cannot drift silently.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import duckdb
import pytest
from fastapi.testclient import TestClient

from api.main import create_app

MART_COLUMNS: Final[dict[str, dict[str, str]]] = {
    "dim_product": {
        "product_key": "varchar",
        "code": "varchar",
        "product_name": "varchar",
        "brands": "varchar",
        "face_care_subcategory": "varchar",
        "contains_uv_filter": "boolean",
        "ingredient_count": "bigint",
        "obf_url": "varchar",
        "search_text": "varchar",
    },
    "fct_product_ingredient": {
        "code": "varchar",
        "ingredient_position": "bigint",
        "ingredient_name": "varchar",
        "match_method": "varchar",
    },
    "fct_product_similarity": {
        "product_key": "varchar",
        "neighbor_product_key": "varchar",
        "code": "varchar",
        "neighbor_code": "varchar",
        "neighbor_rank": "bigint",
        "similarity_j_idf": "double",
        "similarity_j": "double",
        "shared_ingredient_count": "bigint",
        "similarity_score": "integer",
        "similarity_level": "varchar",
        "similarity_label": "varchar",
    },
    "fct_product_similarity_ingredient": {
        "product_key": "varchar",
        "neighbor_product_key": "varchar",
        "ingredient_name": "varchar",
        "ingredient_position": "bigint",
        "neighbor_ingredient_position": "bigint",
        "contribution_rank": "bigint",
    },
}

PRODUCTS: Final = [
    # key, code, name, brand, subcategory, uv, ingredient_count, search_text
    ("k1", "111", "Crème Hydratante Légère", "Marque Été", "moisturizer", False, 3),
    ("k2", "222", "Light Moisturizer", "Other Brand", "moisturizer", False, 3),
    ("k3", "333", "Hydrating Cream", "Third", "moisturizer", False, 2),
    ("k4", "444", "Gel nettoyant", None, "cleanser", False, 2),
]
INGREDIENTS: Final = [
    ("111", 1, "aqua", "synonym"),
    ("111", 2, "glycerin", "identity"),
    ("111", 3, "niacinamide", "identity"),
    ("222", 1, "aqua", "identity"),
    ("222", 2, "niacinamide", "identity"),
    ("222", 3, "parfum", "identity"),
]
SIMILARITY: Final = [
    # product, neighbor, code, neighbor code, rank, j idf, j, shared, score, level, label
    ("k1", "k2", "111", "222", 1, 0.62, 0.70, 2, 62, "very_close", "Très proche"),
    ("k1", "k3", "111", "333", 2, 0.12, 0.30, 1, 12, None, None),
]
SHARED: Final = [
    ("k1", "k2", "niacinamide", 3, 2, 1),
    ("k1", "k2", "aqua", 1, 1, 2),
    ("k1", "k3", "glycerin", 2, 2, 1),
]


def build_database(path: Path) -> None:
    """Create the mart tables with MART_COLUMNS and insert the rows above."""
    with duckdb.connect(str(path)) as connection:
        for table, columns in MART_COLUMNS.items():
            definition = ", ".join(f"{name} {kind}" for name, kind in columns.items())
            connection.execute(f"create table {table} ({definition})")
        connection.executemany(
            "insert into dim_product values (?, ?, ?, ?, ?, ?, ?, "
            "'https://world.openbeautyfacts.org/product/' || ?, "
            "lower(strip_accents(coalesce(?, '') || ' ' || ?)))",
            [(*row, row[1], row[3], row[2]) for row in PRODUCTS],
        )
        connection.executemany(
            "insert into fct_product_ingredient values (?, ?, ?, ?)", INGREDIENTS
        )
        connection.executemany(
            "insert into fct_product_similarity values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            SIMILARITY,
        )
        connection.executemany(
            "insert into fct_product_similarity_ingredient values (?, ?, ?, ?, ?, ?)", SHARED
        )


@pytest.fixture(scope="session")
def mart_columns() -> dict[str, dict[str, str]]:
    """Columns the API reads, per mart (shared with the integration test)."""
    return MART_COLUMNS


@pytest.fixture
def db_file(tmp_path: Path) -> Path:
    path = tmp_path / "marts.duckdb"
    build_database(path)
    return path


@pytest.fixture
def client(db_file: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_file)) as test_client:
        yield test_client
