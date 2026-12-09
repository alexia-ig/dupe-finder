"""Repository paths shared by ingestion scripts."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SOURCE_DIR = RAW_DIR / "source"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
