# Dupe Finder — developer commands. Run `make help` for the list.
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

# dbt target: dev (default) | ci | prod. Override with `make check DBT_TARGET=ci`.
DBT_TARGET ?= dev
export DBT_TARGET

# Some Windows antivirus products that inspect HTTPS (e.g. Avast Web Shield) set
# SSLKEYLOGFILE to a pseudo-file such as \\.\aswMonFltProxy\<id>. When Python's OpenSSL
# tries to write TLS session keys there, the process crashes with
# "OPENSSL_Uplink ... no OPENSSL_Applink" (seen with dbt). This variable is a debugging
# aid only (TLS key logging for Wireshark-like tools); nothing in this project needs it,
# so it is removed from the environment of every command run by make.
# No effect in CI, where the variable is not set. See README "Dépannage".
unexport SSLKEYLOGFILE

DBT := cd transform && uv run dbt
DBT_FLAGS := --profiles-dir .

# The ci target reads the frozen 200-product fixture instead of data/raw/ (same source,
# only the dbt var obf_face_care_path changes; path relative to transform/).
OBF_FIXTURE_PATH := ../tests/fixtures/obf_face_care_sample.parquet
ifeq ($(DBT_TARGET),ci)
DBT_VARS := --vars '{obf_face_care_path: $(OBF_FIXTURE_PATH)}'
else
DBT_VARS :=
endif

# DuckDB file read by the API and the integration tests: the one built for DBT_TARGET.
API_DB_PATH ?= $(CURDIR)/data/$(DBT_TARGET).duckdb

# Open Beauty Facts export version (Hugging Face dataset commit). Pinned to the version
# analyzed in docs/AUDIT_OBF.md so that figures stay reproducible.
# Latest version: `make ingest OBF_REVISION=main`.
OBF_REVISION ?= ff6f2aa58d6a7b440200775d53ded8c931249ff8

.PHONY: help setup lint format test dbt-deps dbt-debug check build test-integration api clean ingest audit fixture

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup: ## Install Python deps (locked), git hooks and dbt packages
	uv sync --locked
	uv run pre-commit install
	$(MAKE) dbt-deps

lint: ## Lint Python (ruff, mypy) and SQL (sqlfluff), no file modified
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run sqlfluff lint transform

format: ## Auto-fix Python formatting and lint issues
	uv run ruff check --fix .
	uv run ruff format .

test: ## Run pytest
	uv run pytest

dbt-deps: ## Install dbt packages (versions locked in package-lock.yml)
	$(DBT) deps $(DBT_FLAGS)

dbt-debug: ## Check dbt config and DuckDB connection for DBT_TARGET
	$(DBT) debug $(DBT_FLAGS)

check: lint test dbt-debug ## Everything that must pass before saying "done"

build: ## dbt build (seeds, models, tests) on DBT_TARGET; dev needs `make ingest` first
	$(DBT) build $(DBT_FLAGS) $(DBT_VARS)

test-integration: ## API tests on the database built by `make build` (DBT_TARGET)
	DUPE_FINDER_DB_PATH="$(API_DB_PATH)" uv run pytest -m integration

api: ## Run the read-only API locally on http://127.0.0.1:8000 (docs at /docs)
	DUPE_FINDER_DB_PATH="$(API_DB_PATH)" uv run uvicorn api.main:app --reload --host 127.0.0.1 --port 8000

ingest: ## Download OBF export (OBF_REVISION), verify it, build data/raw/obf_face_care.parquet
	uv run python -m ingestion.obf.download --revision $(OBF_REVISION)
	uv run python -m ingestion.obf.build

audit: ## Audit the face-care extraction (writes data/raw/obf_face_care.audit.md)
	uv run python -m ingestion.obf.audit

fixture: ## Draw the 200-product CI fixture (deterministic) into tests/fixtures/
	uv run python -m ingestion.obf.fixture

clean: ## Remove caches and dbt build artefacts (keeps data/)
	rm -rf .ruff_cache .mypy_cache .pytest_cache transform/target transform/logs
