"""Deterministic 200-product CI fixture drawn from data/raw/obf_face_care.parquet.

Selection (pure functions, testable in memory):
1. every product gets a rank key sha256(seed:code): reproducible with any Polars version,
   and independent of the other rows (adding a product does not reshuffle the others);
2. hard-case coverage: at least `per_flag` products for each hard-case flag, if available,
   so that rare cases (may-contain, non-Latin scripts…) are always in the fixture;
3. the rest is allocated across sub-categories proportionally (largest remainder) with a
   minimum per sub-category, lowest rank keys first;
4. the result is completed or trimmed to exactly `size` rows by rank key.

The output keeps the exact schema of the raw file, so dbt reads it through the same path.

Usage:
    python -m ingestion.obf.fixture
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import polars as pl

from ingestion.obf import hard_cases
from ingestion.obf.build import OUTPUT_NAME, write_parquet_atomic
from ingestion.obf.download import metadata_path, sha256_of_file
from ingestion.obf.filters import RULE_VERSION
from ingestion.paths import FIXTURES_DIR, RAW_DIR

FIXTURE_NAME: Final = "obf_face_care_sample.parquet"
DEFAULT_SIZE: Final = 200
DEFAULT_SEED: Final = "dupe-finder-ci-v1"
DEFAULT_PER_FLAG: Final = 3
DEFAULT_MIN_PER_SUBCATEGORY: Final = 5
MAX_FIXTURE_BYTES: Final = 1024 * 1024


def rank_key(code: str, seed: str) -> str:
    """Stable pseudo-random key for a product."""
    return hashlib.sha256(f"{seed}:{code}".encode()).hexdigest()


def allocate(counts: Mapping[str, int], size: int, minimum: int) -> dict[str, int]:
    """Split `size` across groups proportionally to `counts` (largest remainder method),
    with at least `minimum` per group (capped by what the group has)."""
    total = sum(counts.values())
    if total == 0 or size <= 0:
        return {group: 0 for group in counts}
    size = min(size, total)
    floors = {g: min(minimum, n) for g, n in counts.items()}
    remaining = size - sum(floors.values())
    if remaining <= 0:
        return floors
    spare = {g: n - floors[g] for g, n in counts.items()}
    spare_total = sum(spare.values())
    exact = {g: remaining * s / spare_total for g, s in spare.items()}
    shares = {g: math.floor(x) for g, x in exact.items()}
    leftover = remaining - sum(shares.values())
    # Largest fractional parts first; ties broken by group name for determinism.
    for g in sorted(exact, key=lambda k: (-(exact[k] - shares[k]), k))[:leftover]:
        shares[g] += 1
    return {g: floors[g] + shares[g] for g in counts}


def select_sample(
    flagged: pl.DataFrame,
    size: int = DEFAULT_SIZE,
    seed: str = DEFAULT_SEED,
    per_flag: int = DEFAULT_PER_FLAG,
    min_per_subcategory: int = DEFAULT_MIN_PER_SUBCATEGORY,
) -> pl.DataFrame:
    """Codes of the sample, from a frame with `code`, `face_care_subcategory` and hc_* flags.

    Returns the input rows that were selected, sorted by code.
    """
    ranked = flagged.with_columns(
        pl.col("code")
        .map_elements(lambda c: rank_key(c, seed), return_dtype=pl.String)
        .alias("_rank")
    ).sort("_rank")

    selected: list[str] = []
    chosen: set[str] = set()

    def take(codes: list[str], limit: int) -> None:
        for code in codes:
            if limit <= 0:
                return
            if code not in chosen:
                chosen.add(code)
                selected.append(code)
                limit -= 1

    # 1. Hard-case coverage.
    for flag in hard_cases.FLAG_NAMES:
        with_flag = ranked.filter(pl.col(flag))["code"].to_list()
        already = sum(1 for code in with_flag if code in chosen)
        take(with_flag, per_flag - already)

    # 2. Sub-category allocation of the full size, minus what coverage already took.
    counts = dict(ranked.group_by("face_care_subcategory").len().iter_rows())
    targets = allocate(counts, size, min_per_subcategory)
    by_subcategory = ranked.select("code", "face_care_subcategory")
    for subcategory in sorted(targets):
        codes = by_subcategory.filter(pl.col("face_care_subcategory") == subcategory)["code"]
        have = sum(1 for code in codes if code in chosen)
        take(codes.to_list(), targets[subcategory] - have)

    # 3. Exact size: complete by rank, or trim the highest-ranked non-coverage picks.
    take(ranked["code"].to_list(), size - len(selected))
    final = selected[:size]
    return flagged.filter(pl.col("code").is_in(final)).sort("code")


def build_fixture_metadata(
    sample: pl.DataFrame,
    flagged_sample: pl.DataFrame,
    source_meta: Mapping[str, Any],
    seed: str,
    output_sha256: str,
) -> dict[str, Any]:
    """Lineage record versioned next to the fixture."""
    return {
        "fixture": FIXTURE_NAME,
        "row_count": sample.height,
        "seed": seed,
        "sha256": output_sha256,
        "rule_version": RULE_VERSION,
        "license": "ODbL-1.0",
        "attribution": "Open Beauty Facts contributors",
        "subcategories": dict(
            sample.group_by("face_care_subcategory").len().sort("face_care_subcategory").iter_rows()
        ),
        "hard_cases": {
            flag: int(flagged_sample[flag].sum()) for flag in (*hard_cases.FLAG_NAMES, "hc_any")
        },
        "drawn_from": {
            "file": OUTPUT_NAME,
            "sha256": source_meta.get("sha256"),
            "source": source_meta.get("source"),
        },
    }


def run(
    raw_dir: Path = RAW_DIR,
    fixtures_dir: Path = FIXTURES_DIR,
    size: int = DEFAULT_SIZE,
    seed: str = DEFAULT_SEED,
) -> Path:
    raw_path = raw_dir / OUTPUT_NAME
    if not raw_path.is_file():
        raise FileNotFoundError(f"{raw_path} is missing: run `make ingest` first")
    raw = pl.read_parquet(raw_path)
    flagged = hard_cases.with_hard_case_flags(raw.lazy()).collect()
    flagged_sample = select_sample(flagged, size=size, seed=seed)
    sample = flagged_sample.select(raw.columns)  # exact raw schema

    dest = fixtures_dir / FIXTURE_NAME
    write_parquet_atomic(sample, dest)
    if dest.stat().st_size > MAX_FIXTURE_BYTES:
        raise RuntimeError(f"{dest} is larger than {MAX_FIXTURE_BYTES} bytes")
    source_meta = json.loads(metadata_path(raw_path).read_text(encoding="utf-8"))
    meta = build_fixture_metadata(sample, flagged_sample, source_meta, seed, sha256_of_file(dest))
    metadata_path(dest).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"ok: {dest}\n  {sample.height} products, {dest.stat().st_size:,} bytes, seed {seed!r}")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw the CI fixture (deterministic).")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--seed", default=DEFAULT_SEED)
    args = parser.parse_args(argv)
    try:
        run(size=args.size, seed=args.seed)
    except (FileNotFoundError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
