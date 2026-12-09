"""Audit of the face-care extraction: funnel, fill rates, languages, list lengths, hard cases.

Prints a Markdown report and writes it to data/raw/obf_face_care.audit.md. The curated
write-up lives in docs/AUDIT_OBF.md.

Usage:
    python -m ingestion.obf.audit
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Final

import polars as pl

from ingestion.io import write_text_lf
from ingestion.obf import hard_cases
from ingestion.obf.build import OUTPUT_NAME
from ingestion.obf.download import FILENAME, metadata_path
from ingestion.obf.filters import has_ingredients, with_face_care_flags
from ingestion.paths import RAW_DIR, SOURCE_DIR

REPORT_NAME: Final = "obf_face_care.audit.md"
EXAMPLES_PER_FLAG: Final = 3
EXAMPLE_MAX_CHARS: Final = 160
SHORT_LIST_ITEMS: Final = 5
LONG_LIST_ITEMS: Final = 60
PERCENTILES: Final = (0.1, 0.25, 0.5, 0.75, 0.9)


def is_filled(column: str, dtype: pl.DataType) -> pl.Expr:
    """Not null, not blank (strings), not empty (lists)."""
    col = pl.col(column)
    if dtype == pl.String:
        return col.is_not_null() & (col.str.strip_chars().str.len_chars() > 0)
    if isinstance(dtype, pl.List):
        return col.is_not_null() & (col.list.len() > 0)
    return col.is_not_null()


def fill_rates(df: pl.DataFrame) -> dict[str, float]:
    """Share of filled values per column (0..1)."""
    if df.height == 0:
        return {name: 0.0 for name in df.columns}
    row = df.select(
        [is_filled(name, dtype).mean().alias(name) for name, dtype in df.schema.items()]
    ).row(0, named=True)
    return {name: float(value) for name, value in row.items()}


def item_counts(texts: pl.Series) -> pl.Series:
    """Naive number of items per ingredient list (comma/semicolon split)."""
    return texts.map_elements(
        lambda t: len(hard_cases.split_items(t)), return_dtype=pl.Int64
    ).alias("items")


def _as_float(value: object) -> float:
    """Polars scalar aggregates are typed as a broad union: narrow them explicitly."""
    if isinstance(value, int | float):
        return float(value)
    raise TypeError(f"expected a number, got {value!r}")


def distribution(values: pl.Series) -> dict[str, float]:
    """Min, percentiles and max of a numeric series."""
    stats = {"min": _as_float(values.min()), "max": _as_float(values.max())}
    for q in PERCENTILES:
        stats[f"p{int(q * 100)}"] = _as_float(values.quantile(q, interpolation="nearest"))
    return stats


def normalized_name_duplicates(df: pl.DataFrame) -> int:
    """Rows sharing brand + normalized product name with another row (uniqueness rule)."""
    key = pl.concat_str(
        [
            pl.col("brands").fill_null("").str.to_lowercase().str.strip_chars(),
            pl.col("product_name").fill_null("").str.to_lowercase().str.replace_all(r"\s+", " "),
        ],
        separator="|",
    )
    keyed = df.select(key.alias("key")).filter(pl.col("key") != "|")
    return int(keyed.filter(pl.col("key").is_duplicated()).height)


def compute_audit(source: pl.LazyFrame, face: pl.DataFrame) -> dict[str, Any]:
    """All figures of the audit, as plain Python values."""
    flags = with_face_care_flags(source).select(
        pl.len().alias("total"),
        has_ingredients().sum().alias("with_ingredients"),
        pl.col("is_face_care").sum().alias("face_care_any_ingredients"),
    )
    funnel = flags.collect().row(0, named=True)
    funnel["face_care_with_ingredients"] = face.height

    flagged = hard_cases.with_hard_case_flags(face.lazy()).collect()
    items = item_counts(face["ingredients_text"])
    chars = face["ingredients_text"].str.len_chars()
    langs = (
        face.group_by("ingredients_lang")
        .len()
        .sort(["len", "ingredients_lang"], descending=[True, False])
    )
    last_modified = pl.from_epoch(face["last_modified_t"], time_unit="s")

    examples: dict[str, list[dict[str, str]]] = {}
    for flag in hard_cases.FLAG_NAMES:
        rows = flagged.filter(pl.col(flag)).sort("code").head(EXAMPLES_PER_FLAG)
        examples[flag] = [
            {
                "code": code,
                "excerpt": excerpt(text, flag),
            }
            for code, text in rows.select("code", "ingredients_text").iter_rows()
        ]

    return {
        "funnel": funnel,
        "fill_rates": fill_rates(face),
        "subcategories": dict(
            face.group_by("face_care_subcategory").len().sort("len", descending=True).iter_rows()
        ),
        "ingredients_lang": dict(langs.iter_rows()),
        "ingredients_lang_equals_product_lang": _as_float(
            (face["ingredients_lang"] == face["lang"]).mean()
        ),
        "items": distribution(items),
        "chars": distribution(chars),
        "short_lists": int((items < SHORT_LIST_ITEMS).sum()),
        "long_lists": int((items > LONG_LIST_ITEMS).sum()),
        "last_modified": {
            "min": str(last_modified.min()),
            "median": str(last_modified.sort()[face.height // 2]),
            "max": str(last_modified.max()),
        },
        "duplicate_codes": int(face.height - face["code"].n_unique()),
        "duplicate_brand_name_rows": normalized_name_duplicates(face),
        "hard_cases": {
            flag: int(flagged[flag].sum()) for flag in (*hard_cases.FLAG_NAMES, "hc_any")
        },
        "hard_case_examples": examples,
    }


def excerpt(text: str, flag: str, width: int = EXAMPLE_MAX_CHARS) -> str:
    """Excerpt centered on the first match of the flag; for typos, the suspicious items."""
    if flag == "hc_typo":
        return ", ".join(hard_cases.probable_typos(text))
    one_line = " ".join(text.split())
    if len(one_line) <= width:
        return one_line
    pattern = hard_cases.pattern_for(flag)
    match = re.search(pattern, one_line) if pattern else None
    center = match.start() if match else 0
    start = max(0, min(center - width // 3, len(one_line) - width))
    end = start + width
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(one_line) else ""
    return prefix + one_line[start:end].strip() + suffix


def _pct(value: float) -> str:
    return f"{value * 100:.1f} %"


def render_markdown(audit: dict[str, Any], source_meta: dict[str, Any]) -> str:
    """Raw Markdown report (figures only)."""
    f = audit["funnel"]
    total = audit["funnel"]["face_care_with_ingredients"]
    lines = [
        "# Audit OBF — rapport brut",
        "",
        f"Export : commit `{source_meta.get('repo_commit')}`, "
        f"SHA-256 `{source_meta.get('sha256')}`",
        "",
        "## Entonnoir",
        "",
        "| Étape | Produits |",
        "| --- | --- |",
        f"| Export complet | {f['total']} |",
        f"| Avec liste d'ingrédients non vide | {f['with_ingredients']} |",
        f"| Soins visage (R1), avec ou sans ingrédients | {f['face_care_any_ingredients']} |",
        f"| Soins visage (R1) avec ingrédients | {f['face_care_with_ingredients']} |",
        "",
        "## Taux de remplissage",
        "",
        "| Colonne | Rempli |",
        "| --- | --- |",
        *[f"| `{name}` | {_pct(rate)} |" for name, rate in audit["fill_rates"].items()],
        "",
        "## Sous-catégories",
        "",
        "| Sous-catégorie | Produits |",
        "| --- | --- |",
        *[f"| `{name}` | {n} |" for name, n in audit["subcategories"].items()],
        "",
        "## Langue des listes d'ingrédients",
        "",
        "| Langue | Produits | Part |",
        "| --- | --- | --- |",
        *[
            f"| `{lang}` | {n} | {_pct(n / total)} |"
            for lang, n in audit["ingredients_lang"].items()
        ],
        "",
        f"Langue de la liste = langue principale du produit : "
        f"{_pct(audit['ingredients_lang_equals_product_lang'])}",
        "",
        "## Longueur des listes",
        "",
        "| Mesure | min | p10 | p25 | p50 | p75 | p90 | max |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        *[
            "| {label} | {min:.0f} | {p10:.0f} | {p25:.0f} | {p50:.0f} | {p75:.0f} | {p90:.0f} "
            "| {max:.0f} |".format(label=label, **audit[key])
            for label, key in (("Éléments (découpage naïf)", "items"), ("Caractères", "chars"))
        ],
        "",
        f"Listes de moins de {SHORT_LIST_ITEMS} éléments : {audit['short_lists']} ; "
        f"de plus de {LONG_LIST_ITEMS} éléments : {audit['long_lists']}",
        "",
        "## Fraîcheur et unicité",
        "",
        f"- Dernière modification : min {audit['last_modified']['min']}, "
        f"médiane {audit['last_modified']['median']}, max {audit['last_modified']['max']}",
        f"- Codes-barres en double : {audit['duplicate_codes']}",
        f"- Lignes partageant marque + nom normalisé : {audit['duplicate_brand_name_rows']}",
        "",
        "## Cas difficiles (heuristiques)",
        "",
        "| Indicateur | Produits | Part |",
        "| --- | --- | --- |",
        *[f"| `{flag}` | {n} | {_pct(n / total)} |" for flag, n in audit["hard_cases"].items()],
        "",
    ]
    for flag, rows in audit["hard_case_examples"].items():
        lines.append(f"### `{flag}`")
        lines.append("")
        lines.extend(f"- `{row['code']}` : {row['excerpt']}" for row in rows)
        lines.append("")
    return "\n".join(lines)


def run(source_dir: Path = SOURCE_DIR, raw_dir: Path = RAW_DIR) -> str:
    source = source_dir / FILENAME
    face_path = raw_dir / OUTPUT_NAME
    if not face_path.is_file():
        raise FileNotFoundError(f"{face_path} is missing: run `make ingest` first")
    source_meta: dict[str, Any] = json.loads(metadata_path(source).read_text(encoding="utf-8"))
    audit = compute_audit(pl.scan_parquet(source), pl.read_parquet(face_path))
    report = render_markdown(audit, source_meta)
    write_text_lf(raw_dir / REPORT_NAME, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit data/raw/obf_face_care.parquet.")
    parser.parse_args(argv)
    try:
        print(run())
    except FileNotFoundError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
