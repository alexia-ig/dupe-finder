"""Tests for the OBF download helpers (no network)."""

import io
import json
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path

import pytest

from ingestion.obf import download as dl

COMMIT = "ff6f2aa58d6a7b440200775d53ded8c931249ff8"
PAYLOAD = b"not really parquet, but bytes are bytes"


def _headers(etag: str, size: str, commit: str) -> Message:
    headers = Message()
    headers["X-Linked-ETag"] = etag
    headers["X-Linked-Size"] = size
    headers["X-Repo-Commit"] = commit
    return headers


def _remote_for(payload: bytes) -> dl.RemoteFileInfo:
    sha, size = dl.sha256_of_stream(io.BytesIO(payload))
    return dl.RemoteFileInfo(sha256=sha, size_bytes=size, repo_commit=COMMIT)


def test_validate_revision_accepts_main_and_full_commit() -> None:
    assert dl.validate_revision("main") == "main"
    assert dl.validate_revision(COMMIT) == COMMIT


@pytest.mark.parametrize("bad", ["ff6f2aa", "v1.0", "", COMMIT.upper(), "main/../x"])
def test_validate_revision_rejects_short_or_unknown(bad: str) -> None:
    with pytest.raises(ValueError, match="revision"):
        dl.validate_revision(bad)


def test_build_url_pins_revision() -> None:
    assert dl.build_url(COMMIT) == (
        "https://huggingface.co/datasets/openfoodfacts/product-database/resolve/"
        f"{COMMIT}/beauty.parquet?download=true"
    )


def test_parse_remote_info_strips_quotes_from_etag() -> None:
    sha = "a" * 64
    info = dl.parse_remote_info(_headers(f'"{sha}"', "123", COMMIT))
    assert info == dl.RemoteFileInfo(sha256=sha, size_bytes=123, repo_commit=COMMIT)


@pytest.mark.parametrize(
    ("etag", "size", "commit"),
    [
        ('"not-a-sha"', "123", COMMIT),
        (f'"{"a" * 64}"', "abc", COMMIT),
        (f'"{"a" * 64}"', "123", "nope"),
    ],
)
def test_parse_remote_info_rejects_missing_or_invalid_headers(
    etag: str, size: str, commit: str
) -> None:
    with pytest.raises(dl.IntegrityError):
        dl.parse_remote_info(_headers(etag, size, commit))


def test_sha256_of_stream_copies_to_sink() -> None:
    sink = io.BytesIO()
    sha, size = dl.sha256_of_stream(io.BytesIO(PAYLOAD), sink)
    assert size == len(PAYLOAD)
    assert sink.getvalue() == PAYLOAD
    assert sha == _remote_for(PAYLOAD).sha256


def test_verify_passes_on_match() -> None:
    remote = _remote_for(PAYLOAD)
    dl.verify(remote.sha256, remote.size_bytes, remote)


def test_verify_fails_on_digest_mismatch() -> None:
    remote = _remote_for(PAYLOAD)
    with pytest.raises(dl.IntegrityError, match="SHA-256 mismatch"):
        dl.verify("0" * 64, remote.size_bytes, remote)


def test_verify_fails_on_size_mismatch() -> None:
    remote = _remote_for(PAYLOAD)
    with pytest.raises(dl.IntegrityError, match="size mismatch"):
        dl.verify(remote.sha256, remote.size_bytes + 1, remote)


def test_build_metadata_records_provenance_and_license() -> None:
    remote = _remote_for(PAYLOAD)
    meta = dl.build_metadata("main", remote, remote.sha256, datetime(2026, 11, 20, tzinfo=UTC))
    assert meta["revision_requested"] == "main"
    assert meta["repo_commit"] == COMMIT
    assert COMMIT in meta["download_url"]  # replayable URL, not "main"
    assert meta["source_page"] == "https://world.openbeautyfacts.org/data"
    assert meta["license"] == "ODbL-1.0"
    assert meta["downloaded_at"] == "2026-11-20T00:00:00+00:00"
    json.dumps(meta)  # must be serializable


def test_is_up_to_date_requires_file_metadata_and_matching_digest(tmp_path: Path) -> None:
    remote = _remote_for(PAYLOAD)
    file_path = tmp_path / dl.FILENAME
    assert not dl.is_up_to_date(file_path, remote)

    file_path.write_bytes(PAYLOAD)
    assert not dl.is_up_to_date(file_path, remote)  # metadata missing

    dl.metadata_path(file_path).write_text("{}", encoding="utf-8")
    assert dl.is_up_to_date(file_path, remote)

    file_path.write_bytes(PAYLOAD + b"tampered")
    assert not dl.is_up_to_date(file_path, remote)
