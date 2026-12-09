"""Tests for the face-care rule R1 and column selection (in-memory data, no I/O)."""

from typing import Any

import polars as pl
import pytest

from ingestion.obf import filters as f

ML = pl.List(pl.Struct({"lang": pl.String, "text": pl.String}))
SCHEMA: dict[str, Any] = {
    "code": pl.String,
    "product_name": ML,
    "brands": pl.String,
    "categories_tags": pl.List(pl.String),
    "ingredients_text": ML,
    "lang": pl.String,
    "quantity": pl.String,
    "last_modified_t": pl.Int64,
}


def _ml(**texts: str) -> list[dict[str, str]]:
    return [{"lang": lang, "text": text} for lang, text in texts.items()]


def _product(
    code: str,
    tags: list[str] | None,
    ingredients: list[dict[str, str]] | None = None,
    name: list[dict[str, str]] | None = None,
    lang: str = "en",
) -> dict[str, Any]:
    return {
        "code": code,
        "product_name": name if name is not None else _ml(main=f"Product {code}"),
        "brands": "Brand",
        "categories_tags": tags,
        "ingredients_text": ingredients if ingredients is not None else _ml(main="Aqua, Glycerin"),
        "lang": lang,
        "quantity": "50 ml",
        "last_modified_t": 1_700_000_000,
    }


def _lf(*rows: dict[str, Any]) -> pl.LazyFrame:
    return pl.LazyFrame(list(rows), schema=SCHEMA)


def _kept(*rows: dict[str, Any]) -> pl.DataFrame:
    return f.filter_face_care(_lf(*rows)).collect()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("en:Face serums", "face-serums"),
        ("fr:soins-du-visage", "soins-du-visage"),
        ("nl:Gezichts_reiniging", "gezichts-reiniging"),
        ("face", "face"),
    ],
)
def test_normalize_tag(raw: str, expected: str) -> None:
    out = pl.select(f.normalize_tag(pl.lit(raw))).item()
    assert out == expected


@pytest.mark.parametrize(
    ("tags", "subcategory"),
    [
        (["en:face-serums"], "serum"),
        (["en:facial-creams"], "moisturizer"),
        (["en:micellar-water"], "cleanser"),
        (["en:eye-makeup-remover"], "cleanser"),  # remover is not makeup
        (["en:Toners"], "toner"),
        (["en:face-masks"], "mask_exfoliant"),
        (["en:eye-contour-creams"], "eye_care"),  # eye care wins over cream
        (["nl:dagcreme"], "moisturizer"),
        (["en:face"], "face_other"),  # generic face tag
        (["en:cleansers", "en:make-up-removers"], "cleanser"),
        (["en:face", "fr:huile-demaquillante"], "cleanser"),
        (["en:serums", "en:snail-mucin-essences"], "serum"),  # "snail" is not "nail"
    ],
)
def test_face_care_products_are_kept_with_subcategory(tags: list[str], subcategory: str) -> None:
    out = _kept(_product("1", tags))
    assert out["face_care_subcategory"].to_list() == [subcategory]


@pytest.mark.parametrize(
    "tags",
    [
        ["en:face", "en:face-makeup"],  # makeup
        ["en:facial-creams", "en:facial-sunscreens"],  # suncare
        ["en:face", "en:bb-creams"],  # BB cream: tinted, often SPF
        ["en:moisturizers", "en:cc-creams"],
        ["en:face", "en:lip-balms"],  # lips
        ["en:facial-creams", "en:body-creams"],  # face and body: excluded for now
        ["en:skin-care"],  # ambiguous only: not in R1
        ["en:shampoos"],
        # R1 amendment (step 1b): the remover exception covers face and eye makeup
        # removers only; nail products are always excluded.
        ["en:face", "en:cleansers", "en:nail-polish-remover"],
        ["en:face", "en:cleansers", "de:nagellackentferner"],
        ["en:face", "fr:dissolvants"],
        ["en:face", "en:hair-removal"],
        [],
        None,
    ],
)
def test_non_face_care_products_are_dropped(tags: list[str] | None) -> None:
    assert _kept(_product("1", tags)).height == 0


@pytest.mark.parametrize(
    "ingredients",
    [[], _ml(main="   "), _ml(main="", fr="")],
)
def test_products_without_ingredients_are_dropped(ingredients: list[dict[str, str]]) -> None:
    assert _kept(_product("1", ["en:face-serums"], ingredients=ingredients)).height == 0


def test_main_ingredient_list_is_preferred_and_lang_resolved() -> None:
    row = _product(
        "1", ["en:face-serums"], ingredients=_ml(en="Water", main="Eau, Glycérine"), lang="fr"
    )
    out = _kept(row)
    assert out["ingredients_text"].to_list() == ["Eau, Glycérine"]
    assert out["ingredients_lang"].to_list() == ["fr"]  # "main" -> product language


def test_fallback_is_first_non_empty_list_by_language_code() -> None:
    row = _product("1", ["en:face-serums"], ingredients=_ml(fr="Eau", de="Wasser", en=" "))
    out = _kept(row)
    assert out["ingredients_text"].to_list() == ["Wasser"]  # "de" < "fr", blank "en" ignored
    assert out["ingredients_lang"].to_list() == ["de"]


def test_product_name_is_flattened() -> None:
    out = _kept(_product("1", ["en:face"], name=_ml(en="Night cream", main="Crème de nuit")))
    assert out["product_name"].to_list() == ["Crème de nuit"]


def test_output_columns_and_order() -> None:
    out = _kept(_product("2", ["en:face"]), _product("1", ["en:face-serums"]))
    assert tuple(out.columns) == f.OUTPUT_COLUMNS
    assert out["code"].to_list() == ["1", "2"]  # sorted by code
