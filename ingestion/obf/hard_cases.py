"""Heuristics that flag ingredient lists likely to be hard to normalize.

Used by the audit (to count and show examples) and by the CI fixture (to make sure hard
cases are sampled). These are illustrative heuristics, not a measurement of data quality:
the real tokenization and matching live in dbt (step 1b) and phase 2.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Iterable
from typing import Final

import polars as pl

# Regex flags on the raw ingredient text. Patterns are valid for both Polars (Rust regex)
# and Python `re` (used to locate examples): no look-around, no \p{...} classes.
PATTERNS: Final[dict[str, str]] = {
    "parentheses": r"\(",
    "slash": r"/",
    "brackets": r"\[",
    "prefix": r"(?i)^\s*(ingredients?|ingr[ée]dients?|inci|zutaten|ingredienti|ingredientes)\s*:",
    "percent": r"\d\s*%",
    "asterisk": r"\*",
    "may_contain": r"(?i)may contain|peut contenir|\+/-",
    # Greek, Cyrillic, Arabic, Thai, CJK, Hangul (explicit Unicode ranges).
    "non_latin": "[Ͱ-ϿЀ-ӿ؀-ۿ฀-๿一-鿿가-힯]",
}
# "Water" in plain languages. `aqua` is excluded: "Aqua (Water)" is the INCI convention,
# not a multilingual list. Two or more distinct words suggest several languages.
WATER_WORDS: Final = ("water", "eau", "agua", "wasser", "acqua")
MULTILINGUAL_PATTERN: Final = r"(?i)\b(" + "|".join(WATER_WORDS) + r")\b"

# Very common INCI names, used to spot probable typos (e.g. "glycerinn", "phenoxyethnol").
COMMON_INCI: Final = (
    "aqua",
    "glycerin",
    "niacinamide",
    "phenoxyethanol",
    "dimethicone",
    "butylene glycol",
    "propylene glycol",
    "pentylene glycol",
    "sodium hyaluronate",
    "hyaluronic acid",
    "tocopherol",
    "tocopheryl acetate",
    "xanthan gum",
    "cetearyl alcohol",
    "cetyl alcohol",
    "ethylhexylglycerin",
    "panthenol",
    "allantoin",
    "carbomer",
    "sodium hydroxide",
    "citric acid",
    "parfum",
    "glyceryl stearate",
    "squalane",
    "sodium benzoate",
    "potassium sorbate",
    "disodium edta",
    "caprylyl glycol",
    "sodium chloride",
    "limonene",
    "linalool",
)
# Legitimate spellings that are close to a common name but are not typos.
KNOWN_VARIANTS: Final = frozenset(
    {
        "glycerine",
        "glycérine",
        "glycerol",
        "tocopherol acetate",
        "tocopheryl",
        "cetyl alcohol",
        "cetearyl alcohol",
        "parfum (fragrance)",
        "butylene glycol",
        "propylene glycol",
        "pentylene glycol",
        "hexylene glycol",
        "caprylyl glycol",
        "stearyl alcohol",
        "cetostearyl alcohol",
        "behenyl alcohol",
        "glyceryl isostearate",
        "glyceryl distearate",
        "sodium hyaluronate",
        "hyaluronic acid",
        "citric acid",
        "sorbic acid",
        "benzoic acid",
        "sodium citrate",
        "sodium chloride",
        "sodium hydroxide",
        "potassium hydroxide",
        "sodium benzoate",
        "potassium sorbate",
        "disodium edta",
        "tetrasodium edta",
        "trisodium edta",
        "glyceryl stearate",
        "glyceryl caprylate",
        "dimethicone",
        "cyclopentasiloxane",
        "carbomer",
        "acrylates/c10-30 alkyl acrylate crosspolymer",
        "parfum",
        "aqua",
    }
)
TYPO_MIN_RATIO: Final = 0.88

_SPLIT_RE: Final = re.compile(r"[,;]")


def flag_expressions(text: pl.Expr) -> list[pl.Expr]:
    """One boolean column per heuristic, named `hc_<name>`."""
    distinct_water_words = (
        text.str.to_lowercase().str.extract_all(MULTILINGUAL_PATTERN).list.unique().list.len()
    )
    return [text.str.contains(p).fill_null(False).alias(f"hc_{n}") for n, p in PATTERNS.items()] + [
        (distinct_water_words >= 2).fill_null(False).alias("hc_multilingual")
    ]


def pattern_for(flag: str) -> str | None:
    """Regex behind a regex-based flag (`hc_slash` -> `/`), None for `hc_typo`."""
    if flag == "hc_multilingual":
        return MULTILINGUAL_PATTERN
    return PATTERNS.get(flag.removeprefix("hc_"))


def split_items(text: str) -> list[str]:
    """Naive split on commas/semicolons, for audit statistics only (not the real tokenizer)."""
    return [item.strip() for item in _SPLIT_RE.split(text) if item.strip()]


def _fold(text: str) -> str:
    """Lowercase, strip accents and collapse spaces: `Diméthicone ` -> `dimethicone`."""
    # Footnote markers (`parfum²`, `linalool°`) are a punctuation issue, not a typo.
    # Stripped before NFKD, which would turn `²` into a plain `2`.
    stripped = text.lower().strip(" .*°²³¹◊†‡")
    decomposed = unicodedata.normalize("NFKD", stripped)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", without_accents).strip()


def _is_compound_or_qualified(candidate: str, target: str) -> bool:
    """Real names built on a common one are not typos: `dipropylene glycol`, `methicone`,
    `d-limonene` (prefix added or removed), `glyceryl stearate se` (extra word)."""
    return (
        candidate.endswith(target)
        or target.endswith(candidate)
        or candidate.startswith(target + " ")
    )


def probable_typos(
    text: str,
    vocabulary: Iterable[str] = COMMON_INCI,
    min_ratio: float = TYPO_MIN_RATIO,
) -> list[str]:
    """Items close to, but not equal to, a common INCI name: candidates for review.

    Accents are ignored (`tocophérol` is a French spelling, not a typo), as well as
    known variants and names built on a common one. False positives remain possible.
    """
    vocab = tuple(vocabulary)
    found: list[str] = []
    for item in split_items(text):
        candidate = _fold(item)
        if not candidate or candidate in vocab or candidate in KNOWN_VARIANTS:
            continue
        matches = difflib.get_close_matches(candidate, vocab, n=1, cutoff=min_ratio)
        if matches and not _is_compound_or_qualified(candidate, matches[0]):
            found.append(item.strip())
    return found


def with_hard_case_flags(lf: pl.LazyFrame, text_column: str = "ingredients_text") -> pl.LazyFrame:
    """Add `hc_*` flags, `hc_typo` and `hc_any`."""
    flagged = lf.with_columns(*flag_expressions(pl.col(text_column))).with_columns(
        pl.col(text_column)
        .map_elements(lambda t: len(probable_typos(t)) > 0, return_dtype=pl.Boolean)
        .fill_null(False)
        .alias("hc_typo")
    )
    flag_names = [f"hc_{name}" for name in PATTERNS] + ["hc_multilingual", "hc_typo"]
    return flagged.with_columns(pl.any_horizontal(flag_names).alias("hc_any"))


FLAG_NAMES: Final = tuple([f"hc_{name}" for name in PATTERNS] + ["hc_multilingual", "hc_typo"])
