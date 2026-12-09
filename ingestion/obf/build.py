"""Build data/raw/obf_face_care.parquet from the downloaded export (rule R1).

Writes the Parquet file atomically, plus a `.meta.json` lineage record: source file digest
and dataset commit, rule version, row count, output digest.

Usage:
    python -m ingestion.obf.build
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import polars as pl

from ingestion.obf.download import FILENAME, metadata_path, sha256_of_file
from ingestion.obf.filters import RULE_VERSION, filter_face_care
from ingestion.paths import RAW_DIR, SOURCE_DIR

OUTPUT_NAME: Final = "obf_face_care.parquet"


def write_parquet_atomic(df: pl.DataFrame, dest: Path) -> None:
    """Write to a temporary file, then rename: never leaves a half-written output."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        df.write_parquet(tmp, compression="zstd", statistics=True)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def build_lineage(
    source_meta: dict[str, Any], df: pl.DataFrame, output_sha256: str, built_at: datetime
) -> dict[str, Any]:
    """Lineage record for the filtered file."""
    return {
        "output": OUTPUT_NAME,
        "built_at": built_at.astimezone(UTC).isoformat(timespec="seconds"),
        "rule_version": RULE_VERSION,
        "rule_doc": "docs/adr/0002-regle-filtre-soins-visage.md",
        "row_count": df.height,
        "columns": df.columns,
        "sha256": output_sha256,
        "source": {
            key: source_meta.get(key)
            for key in ("file", "repo_commit", "download_url", "sha256", "license", "source_page")
        },
    }


def build(source_dir: Path = SOURCE_DIR, raw_dir: Path = RAW_DIR) -> Path:
    """Filter the export and write the face-care Parquet file with its lineage record."""
    source = source_dir / FILENAME
    source_meta_path = metadata_path(source)
    if not source.is_file() or not source_meta_path.is_file():
        raise FileNotFoundError(f"{source} or its metadata is missing: run the download first")
    source_meta: dict[str, Any] = json.loads(source_meta_path.read_text(encoding="utf-8"))
    if sha256_of_file(source) != source_meta["sha256"]:
        raise RuntimeError(f"{source} does not match its metadata digest: download it again")

    df = filter_face_care(pl.scan_parquet(source)).collect()
    dest = raw_dir / OUTPUT_NAME
    write_parquet_atomic(df, dest)
    lineage = build_lineage(source_meta, df, sha256_of_file(dest), datetime.now(UTC))
    metadata_path(dest).write_text(json.dumps(lineage, indent=2) + "\n", encoding="utf-8")
    print(
        f"ok: {dest}\n  {df.height:,} face-care products (rule {RULE_VERSION}), "
        f"source commit {source_meta.get('repo_commit')}"
    )
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build data/raw/obf_face_care.parquet (rule R1).")
    parser.parse_args(argv)
    try:
        build()
    except (FileNotFoundError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
