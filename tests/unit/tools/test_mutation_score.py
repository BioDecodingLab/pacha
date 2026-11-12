"""Tests of the nightly gate on the share of mutants that the tests catch."""

import json
from pathlib import Path

from tools.mutation_score import THRESHOLD, MutantCounts, main


def _write_meta(mutants: Path, name: str, functions: dict[str, str]) -> None:
    meta = mutants / "src" / "pacha" / "annotation" / f"{name}.py.meta"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"hash_by_function_name": functions}), encoding="utf-8")


def _write_stats(mutants: Path, killed: int, survived: int, timeout: int = 0) -> None:
    stats = {
        "killed": killed,
        "survived": survived,
        "total": killed + survived + timeout,
        "no_tests": 0,
        "skipped": 0,
        "suspicious": 0,
        "timeout": timeout,
        "check_was_interrupted_by_user": 0,
        "segfault": 0,
    }
    (mutants / "mutmut-cicd-stats.json").write_text(json.dumps(stats), encoding="utf-8")


def test_the_threshold_is_four_mutants_in_five() -> None:
    assert THRESHOLD == 80


def test_a_mutant_that_makes_a_test_hang_counts_as_caught() -> None:
    counts = MutantCounts(killed=7, survived=2, timeout=1, total=10, skipped=0)

    assert counts.percent_caught == 80.0


def test_skipped_mutants_stay_out_of_the_share() -> None:
    counts = MutantCounts(killed=8, survived=2, timeout=0, total=12, skipped=2)

    assert counts.percent_caught == 80.0


def test_modules_without_mutants_pass(tmp_path: Path) -> None:
    _write_meta(tmp_path, "__init__", {})

    assert main([str(tmp_path)]) == 0


def test_an_absent_folder_fails_because_mutmut_never_ran(tmp_path: Path) -> None:
    absent = tmp_path / "mutants"

    assert main([str(absent)]) == 1


def test_a_folder_without_meta_files_fails_because_mutmut_stopped_early(tmp_path: Path) -> None:
    _write_stats(tmp_path, killed=8, survived=2)

    assert main([str(tmp_path)]) == 1


def test_a_score_at_the_threshold_passes(tmp_path: Path) -> None:
    _write_meta(tmp_path, "rule", {"x_vote": "9ee4f30a2b03"})
    _write_stats(tmp_path, killed=8, survived=2)

    assert main([str(tmp_path)]) == 0


def test_a_score_under_the_threshold_fails(tmp_path: Path) -> None:
    _write_meta(tmp_path, "rule", {"x_vote": "9ee4f30a2b03"})
    _write_stats(tmp_path, killed=7, survived=3)

    assert main([str(tmp_path)]) == 1


def test_mutants_without_their_counts_fail(tmp_path: Path) -> None:
    _write_meta(tmp_path, "rule", {"x_vote": "9ee4f30a2b03"})

    assert main([str(tmp_path)]) == 1
