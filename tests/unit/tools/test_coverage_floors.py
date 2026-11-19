"""Tests of the coverage floor that each module of the core must reach."""

import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from tools.coverage_floors import (
    FLOORS,
    Counts,
    ModuleShare,
    judge,
    main,
    module_of,
    shares_by_module,
)


def _counts(statements: int, covered_lines: int, branches: int, covered_branches: int) -> Counts:
    return Counts(
        statements=statements,
        covered_lines=covered_lines,
        branches=branches,
        covered_branches=covered_branches,
    )


def _report(files: dict[str, tuple[int, int, int, int]]) -> str:
    summaries = {
        path: {
            "summary": {
                "num_statements": numbers[0],
                "covered_lines": numbers[1],
                "num_branches": numbers[2],
                "covered_branches": numbers[3],
                "percent_covered": 0.0,
            },
        }
        for path, numbers in files.items()
    }
    return json.dumps({"meta": {"branch_coverage": True}, "files": summaries})


def test_each_module_of_the_core_has_its_floor() -> None:
    assert FLOORS == {
        "shared_kernel": 90,
        "annotation": 90,
        "synchronisation": 90,
        "models": 85,
        "field_register": 85,
        "media": 85,
        "publication": 85,
        "local_api": 85,
        "desktop_shell": 80,
        "worker": 85,
    }


def test_a_file_belongs_to_the_package_under_pacha() -> None:
    assert module_of("src/pacha/annotation/consensus/rule.py") == "annotation"


def test_a_clone_in_a_folder_named_pacha_still_finds_the_module() -> None:
    assert module_of("/home/someone/pacha/src/pacha/media/a.py") == "media"


def test_a_file_of_the_models_worker_counts_with_the_worker() -> None:
    assert module_of("src/pacha_worker/detection.py") == "worker"
    assert module_of("src/pacha_worker/__init__.py") == "worker"


def test_a_clone_in_a_folder_named_pacha_worker_still_finds_the_core_module() -> None:
    assert module_of("/home/someone/pacha_worker/src/pacha/models/domain.py") == "models"


def test_a_file_at_the_root_of_pacha_counts_with_the_kernel() -> None:
    assert module_of("src/pacha/__init__.py") == "shared_kernel"


def test_files_of_one_module_add_up() -> None:
    files = {
        "src/pacha/media/a.py": _counts(10, 9, 4, 3),
        "src/pacha/media/b.py": _counts(10, 10, 6, 6),
    }

    shares = shares_by_module(files)

    assert shares["media"] == ModuleShare("media", _counts(20, 19, 10, 9))


def test_a_share_counts_statements_and_branches_together() -> None:
    # A file of 18 statements with 7 run and both branches taken: coverage.py reports 45%.
    share = ModuleShare("annotation", _counts(18, 7, 2, 2))

    assert share.percent == 45.0


def test_a_module_whose_branches_all_ran_fails_when_most_lines_did_not() -> None:
    files = {"src/pacha/annotation/a.py": _counts(20, 5, 2, 2)}

    verdict = judge(shares_by_module(files)["annotation"])

    assert not verdict.passed


def test_a_module_without_branches_is_measured_by_its_statements() -> None:
    share = ModuleShare("models", _counts(20, 15, 0, 0))

    assert share.percent == 75.0


def test_a_module_at_its_floor_passes() -> None:
    share = ModuleShare("media", _counts(80, 68, 20, 17))

    assert judge(share).passed


def test_a_module_just_under_its_floor_fails() -> None:
    share = ModuleShare("media", _counts(80, 68, 20, 16))

    assert not judge(share).passed


def test_a_module_without_code_passes_and_says_so() -> None:
    share = ModuleShare("annotation", _counts(0, 0, 0, 0))

    verdict = judge(share)

    assert verdict.passed
    assert verdict.line == "annotation: no code yet"


def test_a_failing_module_names_its_share_and_its_floor() -> None:
    share = ModuleShare("annotation", _counts(8, 7, 2, 1))

    verdict = judge(share)

    assert (
        verdict.line == "annotation: 80.0% of 8 statements and 2 branches, under its floor of 90%"
    )


def test_a_package_without_a_floor_fails() -> None:
    share = ModuleShare("invented_module", _counts(10, 10, 0, 0))

    verdict = judge(share)

    assert not verdict.passed
    assert verdict.line == "invented_module: no floor in tools/coverage_floors.py"


@st.composite
def _file_counts(draw: st.DrawFn) -> Counts:
    statements = draw(st.integers(min_value=0, max_value=10_000))
    branches = draw(st.integers(min_value=0, max_value=10_000))
    return _counts(
        statements,
        draw(st.integers(min_value=0, max_value=statements)),
        branches,
        draw(st.integers(min_value=0, max_value=branches)),
    )


@given(counts=_file_counts())
def test_a_share_lies_between_none_and_all(counts: Counts) -> None:
    share = ModuleShare("media", counts)

    assert 0.0 <= share.percent <= 100.0


@given(counts=_file_counts())
def test_a_statement_that_never_ran_never_raises_the_share(counts: Counts) -> None:
    with_unrun = counts.plus(_counts(1, 0, 0, 0))

    before = ModuleShare("media", counts).percent
    after = ModuleShare("media", with_unrun).percent

    assert after < before or after == before == 0.0


def test_the_command_passes_when_every_module_reaches_its_floor(tmp_path: Path) -> None:
    report = tmp_path / "coverage.json"
    report.write_text(_report({"src/pacha/media/a.py": (10, 10, 2, 2)}), encoding="utf-8")

    assert main([str(report)]) == 0


def test_the_command_fails_when_one_module_misses_its_floor(tmp_path: Path) -> None:
    report = tmp_path / "coverage.json"
    files = {
        "src/pacha/media/a.py": (10, 10, 2, 2),
        "src/pacha/annotation/a.py": (10, 5, 2, 1),
    }
    report.write_text(_report(files), encoding="utf-8")

    assert main([str(report)]) == 1
