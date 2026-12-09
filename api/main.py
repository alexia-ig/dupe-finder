"""Dupe Finder API: read-only routes over the dbt marts.

Run locally with `make api`; OpenAPI documentation at /docs.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Final

import duckdb
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import queries, settings
from api.db import DatabaseUnavailableError, Row, connect, fetch_all
from api.schemas import (
    Dupe,
    DupesResponse,
    ErrorResponse,
    HealthResponse,
    Ingredient,
    ProductDetail,
    ProductSummary,
    SharedIngredient,
)

# Local front only (any port): the API is not exposed elsewhere at step 1c.
LOCAL_ORIGIN_REGEX: Final = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
MAX_SEARCH_TERMS: Final = 10
TOP_SHARED_INGREDIENTS: Final = 5
NOT_FOUND: Final[dict[int | str, dict[str, Any]]] = {
    404: {"model": ErrorResponse, "description": "Produit introuvable."}
}

Code = Annotated[
    str, PathParam(min_length=1, max_length=64, description="Code-barres Open Beauty Facts.")
]


def get_connection(request: Request) -> Iterator[duckdb.DuckDBPyConnection]:
    """One read-only connection per request (see api.db)."""
    with connect(request.app.state.db_path) as connection:
        yield connection


Connection = Annotated[duckdb.DuckDBPyConnection, Depends(get_connection)]


def _summary(row: Row) -> ProductSummary:
    return ProductSummary(
        code=row["code"],
        name=row["product_name"],
        brand=row["brands"],
        subcategory=row["face_care_subcategory"],
    )


def _product_row(connection: duckdb.DuckDBPyConnection, code: str) -> Row:
    rows = fetch_all(connection, queries.PRODUCT, [code])
    if not rows:
        raise HTTPException(status_code=404, detail=f"Produit introuvable : {code}")
    return rows[0]


def create_app(db_path: Path | None = None) -> FastAPI:
    """Build the application; `db_path` defaults to settings.db_path()."""
    app = FastAPI(
        title="Dupe Finder API",
        description=(
            "API en lecture seule sur les modèles dbt de Dupe Finder : recherche de soins "
            "visage, fiche produit et produits proches avec l'explication du score. Aucun "
            "calcul ici : scores, étiquettes et ingrédients communs viennent de dbt."
        ),
        version="0.1.0",
    )
    app.state.db_path = db_path or settings.db_path()
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=LOCAL_ORIGIN_REGEX,
        allow_methods=["GET"],
        allow_headers=[],
    )

    @app.exception_handler(DatabaseUnavailableError)
    async def database_unavailable(_: Request, error: DatabaseUnavailableError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "Base de données indisponible."})

    @app.get(
        "/health",
        summary="État du service",
        responses={503: {"model": ErrorResponse, "description": "Base indisponible."}},
    )
    def health(connection: Connection) -> HealthResponse:
        """Vérifie que la base DuckDB répond et renvoie le nombre de produits."""
        count = fetch_all(connection, queries.PRODUCT_COUNT)[0]["product_count"]
        return HealthResponse(status="ok", product_count=count)

    @app.get("/products/search", summary="Rechercher un produit")
    def search_products(
        connection: Connection,
        q: Annotated[
            str,
            Query(
                min_length=2,
                max_length=100,
                description="Mots du nom ou de la marque (casse et accents ignorés).",
            ),
        ],
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
    ) -> list[ProductSummary]:
        """Produits dont le nom ou la marque contient tous les mots de `q`."""
        terms = q.split()[:MAX_SEARCH_TERMS]
        if not terms:
            return []
        rows = fetch_all(connection, queries.search_sql(len(terms)), [*terms, q, q, limit])
        return [_summary(row) for row in rows]

    @app.get("/products/{code}", summary="Fiche produit", responses=NOT_FOUND)
    def get_product(connection: Connection, code: Code) -> ProductDetail:
        """Fiche d'un produit consultable, avec sa liste INCI normalisée."""
        row = _product_row(connection, code)
        ingredients = fetch_all(connection, queries.PRODUCT_INGREDIENTS, [code])
        return ProductDetail(
            **_summary(row).model_dump(),
            contains_uv_filter=row["contains_uv_filter"],
            ingredient_count=row["ingredient_count"],
            obf_url=row["obf_url"],
            ingredients=[
                Ingredient(
                    position=item["ingredient_position"],
                    name=item["ingredient_name"],
                    match_method=item["match_method"],
                )
                for item in ingredients
            ],
        )

    @app.get("/products/{code}/dupes", summary="Produits proches", responses=NOT_FOUND)
    def get_dupes(
        connection: Connection,
        code: Code,
        limit: Annotated[int, Query(ge=1, le=20)] = 5,
    ) -> DupesResponse:
        """Produits les plus proches (même sous-catégorie, même filtre UV), avec le score,
        l'étiquette et les ingrédients communs les plus lourds. Liste vide si aucun."""
        product = _summary(_product_row(connection, code))
        dupes = fetch_all(connection, queries.DUPES, [code, limit])
        shared: dict[str, list[SharedIngredient]] = {}
        for item in fetch_all(
            connection, queries.DUPES_SHARED_INGREDIENTS, [code, limit, TOP_SHARED_INGREDIENTS]
        ):
            shared.setdefault(item["neighbor_code"], []).append(
                SharedIngredient(
                    name=item["ingredient_name"],
                    position=item["ingredient_position"],
                    neighbor_position=item["neighbor_ingredient_position"],
                )
            )
        return DupesResponse(
            product=product,
            dupes=[
                Dupe(
                    rank=row["neighbor_rank"],
                    product=_summary(row),
                    obf_url=row["obf_url"],
                    score=row["similarity_score"],
                    level=row["similarity_level"],
                    label=row["similarity_label"],
                    similarity_j_idf=row["similarity_j_idf"],
                    similarity_j=row["similarity_j"],
                    shared_ingredient_count=row["shared_ingredient_count"],
                    top_shared_ingredients=shared.get(row["code"], []),
                )
                for row in dupes
            ],
        )

    return app


app = create_app()
