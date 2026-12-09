"""Download the Open Beauty Facts Parquet export with integrity check and provenance metadata.

The export is hosted on Hugging Face. A HEAD request on the `resolve` URL answers with a
redirect whose headers carry the published SHA-256 (`X-Linked-ETag`), the size
(`X-Linked-Size`) and the dataset commit (`X-Repo-Commit`). The file is then streamed to a
`.part` file while hashing, checked against the published digest, and only then renamed.

Usage:
    python -m ingestion.obf.download                       # latest version (main)
    python -m ingestion.obf.download --revision <commit>   # replay an exact past version
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import Message
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Any, Final

from ingestion.paths import SOURCE_DIR

HF_REPO: Final = "openfoodfacts/product-database"
FILENAME: Final = "beauty.parquet"
SOURCE_PAGE: Final = "https://world.openbeautyfacts.org/data"
LICENSE: Final = "ODbL-1.0"
LICENSE_URL: Final = "https://opendatacommons.org/licenses/odbl/1-0/"
CONTENTS_LICENSE_URL: Final = "https://opendatacommons.org/licenses/dbcl/1-0/"
ATTRIBUTION: Final = "Open Beauty Facts contributors"
USER_AGENT: Final = "dupe-finder-ingestion (portfolio project; bulk export download)"
DEFAULT_REVISION: Final = "main"
CHUNK_SIZE: Final = 1024 * 1024
TIMEOUT_SECONDS: Final = 60

_COMMIT_RE: Final = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE: Final = re.compile(r"^[0-9a-f]{64}$")


class IntegrityError(RuntimeError):
    """Raised when a downloaded file does not match its published size or digest."""


@dataclass(frozen=True)
class RemoteFileInfo:
    """What the server publishes about the file, read before downloading it."""

    sha256: str
    size_bytes: int
    repo_commit: str


def validate_revision(revision: str) -> str:
    """Accept `main` or a full 40-character commit hash (short hashes are ambiguous)."""
    if revision == DEFAULT_REVISION or _COMMIT_RE.match(revision):
        return revision
    raise ValueError(f"revision must be 'main' or a full 40-hex commit hash, got {revision!r}")


def build_url(revision: str) -> str:
    """Stable `resolve` URL of the export for a given revision (no signed CDN URL)."""
    return (
        f"https://huggingface.co/datasets/{HF_REPO}/resolve/"
        f"{validate_revision(revision)}/{FILENAME}?download=true"
    )


def parse_remote_info(headers: Message) -> RemoteFileInfo:
    """Read published digest, size and commit from Hugging Face redirect headers."""
    sha256 = (headers.get("X-Linked-ETag") or "").strip().strip('"').lower()
    size = headers.get("X-Linked-Size") or ""
    commit = (headers.get("X-Repo-Commit") or "").strip().lower()
    if not _SHA256_RE.match(sha256):
        raise IntegrityError(f"no valid published SHA-256 in headers (X-Linked-ETag={sha256!r})")
    if not size.isdigit():
        raise IntegrityError(f"no valid published size in headers (X-Linked-Size={size!r})")
    if not _COMMIT_RE.match(commit):
        raise IntegrityError(f"no valid dataset commit in headers (X-Repo-Commit={commit!r})")
    return RemoteFileInfo(sha256=sha256, size_bytes=int(size), repo_commit=commit)


def sha256_of_stream(stream: IO[bytes], sink: IO[bytes] | None = None) -> tuple[str, int]:
    """Hash a byte stream chunk by chunk, optionally copying it to `sink`."""
    digest = hashlib.sha256()
    total = 0
    while chunk := stream.read(CHUNK_SIZE):
        digest.update(chunk)
        total += len(chunk)
        if sink is not None:
            sink.write(chunk)
    return digest.hexdigest(), total


def sha256_of_file(path: Path) -> str:
    """SHA-256 of a local file."""
    with path.open("rb") as handle:
        return sha256_of_stream(handle)[0]


def verify(actual_sha256: str, actual_size: int, expected: RemoteFileInfo) -> None:
    """Fail loudly if the downloaded bytes differ from what the server published."""
    if actual_size != expected.size_bytes:
        raise IntegrityError(f"size mismatch: got {actual_size}, expected {expected.size_bytes}")
    if actual_sha256 != expected.sha256:
        raise IntegrityError(f"SHA-256 mismatch: got {actual_sha256}, expected {expected.sha256}")


def build_metadata(
    revision: str, remote: RemoteFileInfo, sha256: str, downloaded_at: datetime
) -> dict[str, Any]:
    """Provenance record written next to the downloaded file."""
    return {
        "source": "Open Beauty Facts",
        "source_page": SOURCE_PAGE,
        "hf_repo": HF_REPO,
        "file": FILENAME,
        "revision_requested": revision,
        "repo_commit": remote.repo_commit,
        # URL pinned to the commit: replays this exact file with --revision <repo_commit>.
        "download_url": build_url(remote.repo_commit),
        "downloaded_at": downloaded_at.astimezone(UTC).isoformat(timespec="seconds"),
        "size_bytes": remote.size_bytes,
        "sha256": sha256,
        "sha256_published": remote.sha256,
        "license": LICENSE,
        "license_url": LICENSE_URL,
        "contents_license_url": CONTENTS_LICENSE_URL,
        "attribution": ATTRIBUTION,
    }


def metadata_path(file_path: Path) -> Path:
    """`beauty.parquet` -> `beauty.parquet.meta.json`."""
    return file_path.with_name(file_path.name + ".meta.json")


def is_up_to_date(file_path: Path, remote: RemoteFileInfo) -> bool:
    """True if the local file exists and its actual digest matches the published one."""
    return (
        file_path.is_file()
        and metadata_path(file_path).is_file()
        and sha256_of_file(file_path) == remote.sha256
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Stop at the first redirect so its Hugging Face headers can be read."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        # Returning None makes urllib raise HTTPError with the redirect's headers.
        return None


def probe(url: str) -> RemoteFileInfo:
    """HEAD request without following the redirect, to read published file info."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            return parse_remote_info(response.headers)
    except urllib.error.HTTPError as error:
        if error.code in (301, 302, 303, 307, 308):
            return parse_remote_info(error.headers)
        raise


def download(
    revision: str = DEFAULT_REVISION, dest_dir: Path = SOURCE_DIR, force: bool = False
) -> Path:
    """Download (or reuse) the export for `revision`, verify it, write its metadata."""
    url = build_url(revision)
    remote = probe(url)
    dest = dest_dir / FILENAME
    if not force and is_up_to_date(dest, remote):
        print(f"up to date: {dest} (commit {remote.repo_commit})")
        return dest

    dest_dir.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    print(f"downloading {url}\n  commit {remote.repo_commit}, {remote.size_bytes:,} bytes")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with (
            urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response,
            part.open("wb") as sink,
        ):
            sha256, size = sha256_of_stream(response, sink)
        verify(sha256, size, remote)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    os.replace(part, dest)

    meta = build_metadata(revision, remote, sha256, datetime.now(UTC))
    metadata_path(dest).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"ok: {dest}\n  sha256 {sha256} (matches published digest)")
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--revision",
        default=DEFAULT_REVISION,
        help="'main' (default) or a full dataset commit hash to replay a past ingestion",
    )
    parser.add_argument("--force", action="store_true", help="download even if up to date")
    args = parser.parse_args(argv)
    try:
        download(revision=validate_revision(args.revision), force=args.force)
    except (ValueError, IntegrityError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
