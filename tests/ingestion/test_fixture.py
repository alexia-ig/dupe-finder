"""Tests for the deterministic CI fixture selection (in-memory data, no I/O)."""

import polars as pl
import pytest

from ingestion.obf import fixture, hard_cases


def _population(n_by_subcategory: dict[str, int], rare_flag_codes: set[str]) -> pl.DataFrame:
    """Synthetic flagged frame: one rare flag (`hc_may_contain`) on a few codes."""
    rows = []
    for subcategory, n in n_by_subcategory.items():
        for i in range(n):
            code = f"{subcategory}-{i:04d}"
            row: dict[str, object] = {"code": code, "face_care_subcategory": subcategory}
            for flag in hard_cases.FLAG_NAMES:
                row[flag] = flag == "hc_may_contain" and code in rare_flag_codes
            row["hc_any"] = code in rare_flag_codes
            rows.append(row)
    return pl.DataFrame(rows)


POPULATION = {"moisturizer": 300, "cleanser": 200, "serum": 80, "eye_care": 6}
RARE = {"cleanser-0007", "serum-0042", "eye_care-0003", "moisturizer-0299"}


def test_rank_key_is_stable_and_seed_dependent() -> None:
    assert fixture.rank_key("123", "s") == fixture.rank_key("123", "s")
    assert fixture.rank_key("123", "s") != fixture.rank_key("123", "t")


def test_allocate_sums_to_size_with_minimum() -> None:
    shares = fixture.allocate({"a": 900, "b": 90, "c": 10, "d": 2}, size=100, minimum=5)
    assert sum(shares.values()) == 100
    assert shares["c"] >= 5
    assert shares["d"] == 2  # capped by what the group has
    assert shares["a"] > shares["b"] > shares["c"]


def test_allocate_handles_small_population() -> None:
    assert fixture.allocate({"a": 3, "b": 2}, size=200, minimum=5) == {"a": 3, "b": 2}
    assert fixture.allocate({}, size=10, minimum=5) == {}


def test_sample_has_exact_size_and_unique_codes() -> None:
    sample = fixture.select_sample(_population(POPULATION, RARE), size=50, seed="s", per_flag=3)
    assert sample.height == 50
    assert sample["code"].n_unique() == 50
    assert sample["code"].to_list() == sorted(sample["code"].to_list())


def test_sample_covers_rare_hard_cases() -> None:
    sample = fixture.select_sample(_population(POPULATION, RARE), size=50, seed="s", per_flag=3)
    assert sample["hc_may_contain"].sum() == 3


def test_sample_respects_subcategory_minimum() -> None:
    sample = fixture.select_sample(
        _population(POPULATION, RARE), size=50, seed="s", min_per_subcategory=5
    )
    counts = dict(sample.group_by("face_care_subcategory").len().iter_rows())
    assert counts["eye_care"] >= 5
    assert set(counts) == set(POPULATION)


def test_sample_is_deterministic_and_changes_with_seed() -> None:
    population = _population(POPULATION, RARE)
    first = fixture.select_sample(population, size=50, seed="s")["code"].to_list()
    again = fixture.select_sample(population, size=50, seed="s")["code"].to_list()
    other = fixture.select_sample(population, size=50, seed="other")["code"].to_list()
    assert first == again
    assert first != other


def test_sample_does_not_depend_on_input_row_order() -> None:
    population = _population(POPULATION, RARE)
    shuffled = population.sample(fraction=1.0, shuffle=True, seed=1)
    assert (
        fixture.select_sample(population, size=50, seed="s")["code"].to_list()
        == fixture.select_sample(shuffled, size=50, seed="s")["code"].to_list()
    )


@pytest.mark.parametrize("size", [1, 10, 586, 1000])
def test_sample_size_is_capped_by_population(size: int) -> None:
    sample = fixture.select_sample(_population(POPULATION, RARE), size=size, seed="s")
    assert sample.height == min(size, sum(POPULATION.values()))
