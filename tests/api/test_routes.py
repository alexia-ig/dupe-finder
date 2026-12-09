"""Route tests on a small DuckDB database built in the test (see conftest)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


def test_health_reports_product_count(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "product_count": 4}


def test_health_is_503_when_database_is_missing(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "missing.duckdb")) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "Base de données indisponible."}


@pytest.mark.parametrize(
    ("query", "codes"),
    [
        ("creme", ["111"]),  # accents ignored
        ("CRÈME hydratante", ["111"]),  # case ignored, every word must match
        ("marque ete", ["111"]),  # brand
        ("moisturizer", ["222"]),
        ("hydra", ["333", "111"]),  # name starting with the query first
        ("nothing here", []),
        ("100%_", []),  # LIKE wildcards have no special meaning
    ],
)
def test_search(client: TestClient, query: str, codes: list[str]) -> None:
    response = client.get("/products/search", params={"q": query})
    assert response.status_code == 200
    assert [item["code"] for item in response.json()] == codes


def test_search_returns_summary_fields_and_respects_limit(client: TestClient) -> None:
    response = client.get("/products/search", params={"q": "hydra", "limit": 1})
    assert response.json() == [
        {"code": "333", "name": "Hydrating Cream", "brand": "Third", "subcategory": "moisturizer"}
    ]


@pytest.mark.parametrize(
    "params",
    [{"q": "a"}, {"q": "ok", "limit": 0}, {"q": "ok", "limit": 51}, {}],
)
def test_search_validates_parameters(client: TestClient, params: dict[str, object]) -> None:
    assert client.get("/products/search", params=params).status_code == 422


def test_product_detail(client: TestClient) -> None:
    response = client.get("/products/111")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Crème Hydratante Légère"
    assert body["brand"] == "Marque Été"
    assert body["subcategory"] == "moisturizer"
    assert body["contains_uv_filter"] is False
    assert body["ingredient_count"] == 3
    assert body["obf_url"] == "https://world.openbeautyfacts.org/product/111"
    assert body["ingredients"] == [
        {"position": 1, "name": "aqua", "match_method": "synonym"},
        {"position": 2, "name": "glycerin", "match_method": "identity"},
        {"position": 3, "name": "niacinamide", "match_method": "identity"},
    ]


@pytest.mark.parametrize("path", ["/products/999", "/products/999/dupes"])
def test_unknown_product_is_a_clean_404(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json() == {"detail": "Produit introuvable : 999"}


def test_dupes_with_label_and_shared_ingredients(client: TestClient) -> None:
    response = client.get("/products/111/dupes")
    assert response.status_code == 200
    body = response.json()
    assert body["product"]["code"] == "111"
    first, second = body["dupes"]
    assert first["rank"] == 1
    assert first["product"]["code"] == "222"
    assert first["score"] == 62
    assert (first["level"], first["label"]) == ("very_close", "Très proche")
    assert first["shared_ingredient_count"] == 2
    assert first["top_shared_ingredients"] == [
        {"name": "niacinamide", "position": 3, "neighbor_position": 2},
        {"name": "aqua", "position": 1, "neighbor_position": 1},
    ]
    assert (second["level"], second["label"]) == (None, None)  # below the last threshold


def test_dupes_limit(client: TestClient) -> None:
    response = client.get("/products/111/dupes", params={"limit": 1})
    assert [dupe["rank"] for dupe in response.json()["dupes"]] == [1]
    assert client.get("/products/111/dupes", params={"limit": 21}).status_code == 422


def test_product_without_neighbours_has_empty_dupes(client: TestClient) -> None:
    response = client.get("/products/444/dupes")
    assert response.status_code == 200
    assert response.json()["dupes"] == []


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("http://localhost:5173", True),
        ("http://127.0.0.1:3000", True),
        ("https://example.com", False),
        ("http://localhost.example.com", False),
    ],
)
def test_cors_is_limited_to_localhost(client: TestClient, origin: str, allowed: bool) -> None:
    response = client.get("/health", headers={"Origin": origin})
    assert ("access-control-allow-origin" in response.headers) is allowed


def test_openapi_documents_routes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        "/health",
        "/products/search",
        "/products/{code}",
        "/products/{code}/dupes",
    }
    assert "404" in paths["/products/{code}/dupes"]["get"]["responses"]
