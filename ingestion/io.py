"""File helpers with platform-independent bytes (LF line endings, UTF-8)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any


def write_text_lf(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line endings, also on Windows (no CRLF translation)."""
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json(path: Path, data: Mapping[str, Any]) -> None:
    """Pretty-printed JSON, UTF-8, LF, trailing newline: identical bytes on every OS."""
    write_text_lf(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
