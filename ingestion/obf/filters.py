"""Face-care filter rule (R1) and column selection for the Open Beauty Facts export.

Pure Polars expressions and LazyFrame -> LazyFrame functions: no I/O, testable in memory.
Decision and figures: docs/adr/0002-regle-filtre-soins-visage.md.

Rule R1 (explicit face-care category tags):
- tags are normalized (lowercase, language prefix removed, spaces -> hyphens);
- a product is kept if one tag names a face-care product type or face care in general,
- unless one tag belongs to an excluded universe (makeup, suncare, lips, hair, body…),
  face and eye makeup removers excepted (they are cleansers);
- nail products are always excluded (amendment of step 1b: nail polish removers were
  kept through the remover exception);
- and it has a non-empty ingredient list.
"""

from __future__ import annotations

from typing import Final

import polars as pl

RULE_VERSION: Final = "R1.1-2026-12-09"

# Sub-categories, checked in this order: the first match wins.
SUBCATEGORY_PATTERNS: Final[tuple[tuple[str, str], ...]] = (
    ("eye_care", r"eye-contour|contour-des-yeux|eye-cream|creme-contour|eye-serum|under-eye|augen"),
    ("serum", r"serum|sérum|siero|essence"),
    (
        "cleanser",
        r"cleans|nettoyant|micell|demaquill|démaquill|make-?up-remov|face-wash|facial-wash"
        r"|reinigung|limpiador|gezichtsreiniging|reinigingsgel|reinigingsolie|reinigingsmelk",
    ),
    ("toner", r"toner|tonique|tonic|face-lotion|facial-mist|brume"),
    (
        "mask_exfoliant",
        r"face-mask|facial-mask|masque|sheet-mask|face-scrub|facial-scrub|gommage-visage"
        r"|peeling|exfoli|gezichtsmasker|maskers",
    ),
    (
        "moisturizer",
        r"facial-cream|face-cream|creme-visage|crème-visage|day-cream|night-cream|day-and-night"
        r"|anti-wrinkle|anti-ride|anti-aging|anti-age|moisturi|hydratant|cremas-faciales"
        r"|crema-facial|gesichtscreme|dagcreme|nachtcreme|gezichtscreme|face-oil|huile-visage",
    ),
)
FACE_GENERIC_SUBCATEGORY: Final = "face_other"

# Tags meaning "face care" without a product type.
FACE_GENERIC_PATTERN: Final = (
    r"^(face|face-care|facial-care|soins-du-visage|soin-visage|visage|gesichtspflege"
    r"|cuidado-facial|facial-skin-care|face-skincare)$"
)
# Excluded universes. PRD: no suncare, no makeup. BB/CC creams are tinted and often SPF.
# Products tagged both face and body are excluded for now (re-evaluated in phase 2).
EXCLUDED_PATTERN: Final = (
    r"makeup|make-up|maquillage|mascara|foundation|fond-de-teint|powder|poudre|blush"
    r"|concealer|bb-cream|cc-cream|lipstick|lip-|levres|lèvres"
    r"|sun|solaire|spf|after-sun|tanning|bronz"
    r"|hair|cheveu|shampoo|shampooing|scalp|beard|barbe|shaving|rasage|after-shave|aftershave"
    r"|body|corps|hand|mains|foot|pieds|shower|douche|bath|bain|soap|savon|deodorant"
    r"|baby|bebe|bébé|child|enfant|tooth|dent|mouth|perfume|parfum|eau-de-|intimate|intime"
)
# A tag matching this is never an exclusion reason: face and eye makeup removers are
# cleansers. Restricted to makeup removers (step 1b amendment): a bare "remov" also let
# nail polish removers and hair removal products through.
EXCLUSION_EXCEPTION_PATTERN: Final = r"make-?up-remov|demaquill|démaquill"
# Nail products, excluded with no exception (nail polish removers are "removers").
# "nail" only as a whole tag word, so that "snail-mucin" stays face care.
NAIL_PATTERN: Final = r"(^|-)nails?($|-)|(^|-)ongles?($|-)|nagel|dissolvant"

MAIN_LANG_KEY: Final = "main"

OUTPUT_COLUMNS: Final = (
    "code",
    "product_name",
    "brands",
    "categories_tags",
    "face_care_subcategory",
    "ingredients_text",
    "ingredients_lang",
    "lang",
    "quantity",
    "last_modified_t",
)


def normalize_tag(tag: pl.Expr) -> pl.Expr:
    """`en:Face serums` -> `face-serums`."""
    return (
        tag.str.to_lowercase()
        .str.replace(r"^[a-z]{2,3}:", "")
        .str.replace_all(r"[\s_]+", "-")
        .str.strip_chars("-")
    )


def _any_tag(tags: pl.Expr, pattern: str) -> pl.Expr:
    return tags.list.eval(pl.element().str.contains(pattern)).list.any().fill_null(False)


def _is_excluded(tags: pl.Expr) -> pl.Expr:
    return (
        tags.list.eval(
            (
                pl.element().str.contains(EXCLUDED_PATTERN)
                & ~pl.element().str.contains(EXCLUSION_EXCEPTION_PATTERN)
            )
            | pl.element().str.contains(NAIL_PATTERN)
        )
        .list.any()
        .fill_null(False)
    )


def _non_empty_entries(multilingual: pl.Expr) -> pl.Expr:
    """Keep {lang, text} entries whose text is not blank."""
    return multilingual.list.eval(
        pl.element().filter(pl.element().struct.field("text").str.strip_chars().str.len_chars() > 0)
    )


def _pick_entry(multilingual: pl.Expr) -> pl.Expr:
    """Entry `main` if present, else the first non-empty one by language code (deterministic).

    `main` exists for nearly all products (24 019 of 24 110 with ingredients in the analyzed
    export). The fallback does not look for the product language: list.eval cannot read
    another column, and the case is marginal.
    """
    entries = _non_empty_entries(multilingual)
    main = entries.list.eval(
        pl.element().filter(pl.element().struct.field("lang") == MAIN_LANG_KEY)
    ).list.first()
    fallback = entries.list.eval(
        pl.element().sort_by(pl.element().struct.field("lang"))
    ).list.first()
    return pl.coalesce(main, fallback)


def has_ingredients() -> pl.Expr:
    """True if at least one ingredient list (any language) is not blank."""
    return (_non_empty_entries(pl.col("ingredients_text")).list.len() > 0).fill_null(False)


def with_face_care_flags(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Add `tags_normalized`, `is_face_care` (rule R1, without the ingredient condition)
    and `face_care_subcategory`."""
    tags = pl.col("tags_normalized")
    specific = [
        _any_tag(tags, pattern).alias(f"_is_{name}") for name, pattern in SUBCATEGORY_PATTERNS
    ]
    # First matching pattern wins: coalesce of "name if matched else null", in order.
    subcategory = pl.coalesce(
        [pl.when(pl.col(f"_is_{name}")).then(pl.lit(name)) for name, _ in SUBCATEGORY_PATTERNS]
        + [pl.lit(FACE_GENERIC_SUBCATEGORY)]
    )
    any_specific = pl.any_horizontal([pl.col(f"_is_{name}") for name, _ in SUBCATEGORY_PATTERNS])
    return (
        lf.with_columns(
            pl.col("categories_tags")
            .list.eval(normalize_tag(pl.element()))
            .fill_null(pl.lit([], dtype=pl.List(pl.String)))
            .alias("tags_normalized")
        )
        .with_columns(*specific, _any_tag(tags, FACE_GENERIC_PATTERN).alias("_is_generic"))
        .with_columns(
            ((any_specific | pl.col("_is_generic")) & ~_is_excluded(tags)).alias("is_face_care"),
            subcategory.alias("face_care_subcategory"),
        )
        .drop([f"_is_{name}" for name, _ in SUBCATEGORY_PATTERNS] + ["_is_generic"])
    )


def select_output_columns(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Flatten multilingual fields and keep the columns of data/raw/obf_face_care.parquet."""
    ingredients = _pick_entry(pl.col("ingredients_text"))
    ingredients_key = ingredients.struct.field("lang")
    return lf.select(
        pl.col("code"),
        _pick_entry(pl.col("product_name")).struct.field("text").alias("product_name"),
        pl.col("brands"),
        pl.col("categories_tags"),
        pl.col("face_care_subcategory"),
        ingredients.struct.field("text").alias("ingredients_text"),
        # "main" means "in the product's main language".
        pl.when(ingredients_key == MAIN_LANG_KEY)
        .then(pl.col("lang"))
        .otherwise(ingredients_key)
        .alias("ingredients_lang"),
        pl.col("lang"),
        pl.col("quantity"),
        pl.col("last_modified_t"),
    )


def filter_face_care(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Rule R1 + non-empty ingredient list, with output columns, sorted by code."""
    return (
        with_face_care_flags(lf)
        .filter(pl.col("is_face_care") & has_ingredients())
        .pipe(select_output_columns)
        .sort("code")
    )
