"""Tests of the nightly gate on the share of the Rust loops' mutants that cargo test catches."""

import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from tools.rust_mutation_score import THRESHOLD, RustMutantCounts, main


def _write_outcomes(
    folder: Path,
    *,
    caught: int,
    missed: int,
    baseline: str | None = "Success",
) -> Path:
    # cargo-mutants lists the baseline first, then one entry per mutant, as version 27.1.0 does.
    entries: list[dict[str, object]] = []
    if baseline is not None:
        entries.append({"scenario": "Baseline", "summary": baseline, "phase_results": []})
    entries.append(
        {
            "scenario": {"Mutant": {"name": "src/vote.rs:1:1", "genre": "FnValue"}},
            "summary": "CaughtMutant",
        },
    )
    outcomes = folder / "outcomes.json"
    outcomes.write_text(
        json.dumps(
            {
                "total_mutants": caught + missed,
                "caught": caught,
                "missed": missed,
                "timeout": 0,
                "unviable": 0,
                "success": 0,
                "outcomes": entries,
                "cargo_mutants_version": "27.1.0",
            },
        ),
        encoding="utf-8",
    )
    return outcomes


def test_the_threshold_is_nine_mutants_in_ten() -> None:
    assert THRESHOLD == 90


def test_a_mutant_that_makes_a_test_hang_counts_as_caught() -> None:
    counts = RustMutantCounts(caught=8, missed=1, timeout=1, unviable=0)

    assert counts.percent_caught == 90.0


def test_a_mutant_that_does_not_compile_stays_out_of_the_share() -> None:
    counts = RustMutantCounts(caught=9, missed=1, timeout=0, unviable=5)

    assert counts.percent_caught == 90.0


def test_a_crate_without_mutants_counts_as_fully_caught() -> None:
    counts = RustMutantCounts(caught=0, missed=0, timeout=0, unviable=3)

    assert counts.percent_caught == 100.0


@given(
    caught=st.integers(min_value=0, max_value=1000),
    missed=st.integers(min_value=0, max_value=1000),
    timeout=st.integers(min_value=0, max_value=1000),
)
def test_the_share_stays_between_0_and_100_percent(caught: int, missed: int, timeout: int) -> None:
    counts = RustMutantCounts(caught=caught, missed=missed, timeout=timeout, unviable=0)

    assert 0.0 <= counts.percent_caught <= 100.0


def test_nine_caught_in_ten_pass(tmp_path: Path) -> None:
    outcomes = _write_outcomes(tmp_path, caught=9, missed=1)

    assert main([str(outcomes)]) == 0


def test_one_missed_more_fails(tmp_path: Path) -> None:
    outcomes = _write_outcomes(tmp_path, caught=8, missed=2)

    assert main([str(outcomes)]) == 1


def test_a_crate_without_mutants_passes(tmp_path: Path) -> None:
    outcomes = _write_outcomes(tmp_path, caught=0, missed=0)

    assert main([str(outcomes)]) == 0


def test_an_absent_file_fails_because_cargo_mutants_never_finished(tmp_path: Path) -> None:
    absent = tmp_path / "outcomes.json"

    assert main([str(absent)]) == 1


def test_a_failed_baseline_fails_because_no_mutant_ran(tmp_path: Path) -> None:
    outcomes = _write_outcomes(tmp_path, caught=0, missed=0, baseline="Failure")

    assert main([str(outcomes)]) == 1


def test_outcomes_without_a_baseline_fail(tmp_path: Path) -> None:
    outcomes = _write_outcomes(tmp_path, caught=9, missed=1, baseline=None)

    assert main([str(outcomes)]) == 1
