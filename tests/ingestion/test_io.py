"""Tests for shared ingestion file helpers."""

import json
from pathlib import Path

from ingestion.io import write_json, write_text_lf


def test_write_json_uses_lf_line_endings_on_every_platform(tmp_path: Path) -> None:
    path = tmp_path / "meta.json"
    write_json(path, {"a": 1, "b": [1, 2]})
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert json.loads(raw) == {"a": 1, "b": [1, 2]}


def test_write_text_lf_keeps_unicode_and_lf(tmp_path: Path) -> None:
    path = tmp_path / "report.md"
    write_text_lf(path, "# Audit\n\nÉléments : 1\n")
    assert path.read_bytes() == "# Audit\n\nÉléments : 1\n".encode()
