"""Response models (Pydantic): they define the API contract shown in OpenAPI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SimilarityLevel = Literal["very_close", "close", "somewhat_close"]
MatchMethod = Literal["identity", "synonym"]


class ErrorResponse(BaseModel):
    detail: str = Field(description="Message d'erreur.")


class HealthResponse(BaseModel):
    status: Literal["ok"]
    product_count: int = Field(description="Nombre de produits consultables.")


class ProductSummary(BaseModel):
    code: str = Field(description="Code-barres Open Beauty Facts.")
    name: str | None = Field(description="Nom du produit, tel que saisi dans OBF.")
    brand: str | None = Field(description="Marque(s), telle(s) que saisie(s) dans OBF.")
    subcategory: str = Field(
        description="Sous-catégorie de soin visage (règle R1.1) : cleanser, serum…"
    )


class Ingredient(BaseModel):
    position: int = Field(description="Rang dans la liste INCI (1 = premier).")
    name: str = Field(description="Nom maître normalisé.")
    match_method: MatchMethod = Field(
        description="identity : token nettoyé pris tel quel ; synonym : via la table de synonymes."
    )


class ProductDetail(ProductSummary):
    contains_uv_filter: bool = Field(
        description="Filtre UV par la composition ou par spf/lsf/fps dans le nom."
    )
    ingredient_count: int = Field(description="Nombre d'ingrédients distincts.")
    obf_url: str = Field(description="Fiche du produit sur Open Beauty Facts.")
    ingredients: list[Ingredient] = Field(description="Liste INCI normalisée, dans l'ordre.")


class SharedIngredient(BaseModel):
    name: str = Field(description="Nom maître de l'ingrédient commun.")
    position: int = Field(description="Position dans le produit de référence.")
    neighbor_position: int = Field(description="Position dans le produit proche.")


class Dupe(BaseModel):
    rank: int = Field(description="1 = le plus proche.")
    product: ProductSummary
    obf_url: str = Field(description="Fiche du produit proche sur Open Beauty Facts.")
    score: int = Field(
        description=(
            "Score de 0 à 100 (100 fois J avec poids de rareté), pour le tri et la "
            "transparence technique. Ce n'est pas un pourcentage de ressemblance et "
            "l'interface ne l'affiche pas : elle montre l'étiquette."
        )
    )
    level: SimilarityLevel | None = Field(
        description="Code de l'étiquette ; null sous le dernier seuil."
    )
    label: str | None = Field(description="Très proche, Proche, Assez proche ou null.")
    similarity_j_idf: float = Field(description="J pondéré par position et rareté (0 à 1).")
    similarity_j: float = Field(description="J pondéré par la position seule (0 à 1).")
    shared_ingredient_count: int = Field(description="Nombre d'ingrédients communs.")
    top_shared_ingredients: list[SharedIngredient] = Field(
        description="Ingrédients communs les plus lourds, par contribution décroissante."
    )


class DupesResponse(BaseModel):
    product: ProductSummary
    dupes: list[Dupe] = Field(description="Produits proches, du plus proche au moins proche.")
