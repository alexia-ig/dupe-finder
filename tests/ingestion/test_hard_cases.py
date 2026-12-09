"""Tests for hard-case heuristics and audit helpers (in-memory data, no I/O)."""

import polars as pl
import pytest

from ingestion.obf import audit, hard_cases


def _flags(text: str) -> dict[str, bool]:
    lf = pl.LazyFrame({"code": ["1"], "ingredients_text": [text]})
    row = hard_cases.with_hard_case_flags(lf).collect().row(0, named=True)
    return {name: bool(row[name]) for name in (*hard_cases.FLAG_NAMES, "hc_any")}


@pytest.mark.parametrize(
    ("text", "flag"),
    [
        ("Aqua (Water), Glycerin", "hc_parentheses"),
        ("Caprylic/Capric Triglyceride", "hc_slash"),
        ("Silica [nano]", "hc_brackets"),
        ("Ingrédients : Aqua, Glycerin", "hc_prefix"),
        ("Niacinamide 10 %, Aqua", "hc_percent"),
        ("Aqua, Glycerin*", "hc_asterisk"),
        ("Aqua [+/- CI 77891]", "hc_may_contain"),
        ("Вода, Глицерин", "hc_non_latin"),
        ("Water/Eau, Glycerin", "hc_multilingual"),
        ("Aqua, Phenoxyethandl", "hc_typo"),
    ],
)
def test_each_flag_detects_its_case(text: str, flag: str) -> None:
    flags = _flags(text)
    assert flags[flag]
    assert flags["hc_any"]


def test_clean_inci_list_has_no_flag() -> None:
    flags = _flags("Aqua, Glycerin, Niacinamide, Phenoxyethanol")
    assert not any(flags.values())


def test_aqua_water_inci_convention_is_not_multilingual() -> None:
    assert not _flags("Aqua (Water), Glycerin")["hc_multilingual"]


@pytest.mark.parametrize(
    "item",
    [
        "Dipropylene Glycol",  # prefix added to a common name
        "Methicone",  # prefix removed
        "Glyceryl Stearate SE",  # qualifier word
        "Diméthicone",  # French accent
        "Tocophérol",
        "Stearyl Alcohol",  # known variant
        "Parfum²",  # footnote marker
        "linalool°",
    ],
)
def test_legitimate_names_are_not_typos(item: str) -> None:
    assert hard_cases.probable_typos(f"Aqua, {item}") == []


@pytest.mark.parametrize(
    "item", ["Phenoxyethandl", "Potassum Sorbate", "Xantham Gum", "Ehtylhexylglycerin"]
)
def test_probable_typos_are_reported(item: str) -> None:
    assert hard_cases.probable_typos(f"Aqua, {item}, Glycerin") == [item]


def test_split_items_is_naive_on_commas_and_semicolons() -> None:
    assert hard_cases.split_items(" Aqua, Glycerin ; Parfum,, ") == ["Aqua", "Glycerin", "Parfum"]


def test_pattern_for_maps_flags_to_regexes() -> None:
    assert hard_cases.pattern_for("hc_slash") == "/"
    assert hard_cases.pattern_for("hc_multilingual") == hard_cases.MULTILINGUAL_PATTERN
    assert hard_cases.pattern_for("hc_typo") is None


def test_excerpt_is_centered_on_the_flagged_pattern() -> None:
    text = "Aqua, " + "Glycerin, " * 40 + "Silica [nano], Parfum"
    out = audit.excerpt(text, "hc_brackets", width=60)
    assert "[nano]" in out
    assert out.startswith("…")
    assert len(out) <= 62


def test_excerpt_for_typos_lists_items() -> None:
    assert audit.excerpt("Aqua, Xantham Gum", "hc_typo") == "Xantham Gum"


def test_fill_rates_treat_blank_and_empty_as_missing() -> None:
    df = pl.DataFrame(
        {
            "name": ["A", " ", None, "D"],
            "tags": [["x"], [], None, ["y"]],
            "ts": [1, None, 3, 4],
        },
        schema={"name": pl.String, "tags": pl.List(pl.String), "ts": pl.Int64},
    )
    assert audit.fill_rates(df) == {"name": 0.5, "tags": 0.5, "ts": 0.75}


def test_distribution_uses_nearest_values() -> None:
    stats = audit.distribution(pl.Series(range(1, 11)))
    assert stats["min"] == 1
    assert stats["max"] == 10
    assert stats["p50"] in (5, 6)


def test_normalized_name_duplicates_ignores_case_and_spaces() -> None:
    df = pl.DataFrame(
        {
            "brands": ["Nivea", "nivea ", "Other", None],
            "product_name": ["Day  Cream", "day cream", "Day cream", None],
        }
    )
    assert audit.normalized_name_duplicates(df) == 2
