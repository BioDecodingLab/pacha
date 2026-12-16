"""Tests of the pytest plugin that records each scenario's outcome for the list (D-1047, D-1119)."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from tools.flow_coverage_plugin import (
    FEATURE_PROPERTY,
    LINE_PROPERTY,
    pytest_configure,
    pytest_itemcollected,
)

if TYPE_CHECKING:
    import pytest


class _Recording(Protocol):
    """The two hooks of the recorder that the configuration registers."""

    def pytest_runtest_logreport(self, report: "pytest.TestReport") -> None: ...

    def pytest_sessionfinish(self) -> None: ...


class _Plugins:
    """Keep the plugins that the configuration registers."""

    def __init__(self) -> None:
        self.registered: list[str] = []
        self.recorder: _Recording | None = None

    def register(self, plugin: _Recording, name: str) -> None:
        self.registered.append(name)
        self.recorder = plugin


class _Config:
    """Stand in for pytest's configuration, with or without the mark of an xdist worker."""

    def __init__(self, results: Path | None, *, worker: bool) -> None:
        self.pluginmanager = _Plugins()
        self._results = results
        if worker:
            self.workerinput = {"workerid": "gw0"}

    def getoption(self, name: str) -> str | None:
        assert name == "--flow-results"
        return None if self._results is None else str(self._results)


def _registered(results: Path | None, *, worker: bool) -> list[str]:
    config = _Config(results, worker=worker)
    pytest_configure(cast("pytest.Config", config))
    return config.pluginmanager.registered


def test_the_process_that_gathers_the_reports_records_when_the_run_names_a_file(
    tmp_path: Path,
) -> None:
    assert _registered(tmp_path / "results.jsonl", worker=False) == ["pacha-flow-recorder"]


def test_a_worker_records_nothing_since_its_file_could_overwrite_the_gatherers(
    tmp_path: Path,
) -> None:
    assert not _registered(tmp_path / "results.jsonl", worker=True)


def test_a_run_that_names_no_file_records_nothing() -> None:
    assert not _registered(None, worker=False)


class _NoTestFunction:
    """Stand in for a collected item that is no test function, so it has no function to look up."""

    def __init__(self) -> None:
        self.user_properties: list[tuple[str, object]] = []


def test_an_item_that_is_no_test_function_gets_no_note() -> None:
    item = _NoTestFunction()

    pytest_itemcollected(cast("pytest.Item", item))

    assert not item.user_properties


class _Report:
    """Stand in for the report of one phase of one test, with the notes the hook may have made."""

    def __init__(
        self, when: str, outcome: str, *, noted: bool = False, longrepr: object = None
    ) -> None:
        self.when = when
        self.outcome = outcome
        self.nodeid = "steps/test_count.py::test_a"
        self.longrepr = longrepr
        self.user_properties = (
            [(FEATURE_PROPERTY, "/work/count.feature"), (LINE_PROPERTY, 12)] if noted else []
        )


def _recorded(tmp_path: Path, *reports: _Report) -> list[dict[str, object]]:
    results = tmp_path / "results.jsonl"
    config = _Config(results, worker=False)
    pytest_configure(cast("pytest.Config", config))
    recorder = config.pluginmanager.recorder
    assert recorder is not None
    for report in reports:
        recorder.pytest_runtest_logreport(cast("pytest.TestReport", report))
    recorder.pytest_sessionfinish()
    return [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines()]


def test_the_call_of_a_test_is_recorded_with_its_scenario_and_a_passed_setup_or_teardown_is_not(
    tmp_path: Path,
) -> None:
    lines = _recorded(
        tmp_path,
        _Report("setup", "passed", noted=True),
        _Report("call", "passed", noted=True),
        _Report("teardown", "passed", noted=True),
    )

    assert len(lines) == 1
    assert lines[0] == {
        "outcome": "passed",
        "reason": "",
        "line": 12,
        "feature": "/work/count.feature",
        "nodeid": "steps/test_count.py::test_a",
    }


def test_a_failed_or_skipped_setup_is_recorded_against_its_scenario(tmp_path: Path) -> None:
    lines = _recorded(
        tmp_path, _Report("setup", "failed", noted=True), _Report("setup", "skipped", noted=True)
    )

    assert [(line["outcome"], line["feature"], line["line"]) for line in lines] == [
        ("failed", "/work/count.feature", 12),
        ("skipped", "/work/count.feature", 12),
    ]


def test_a_test_that_no_scenario_made_is_recorded_without_a_feature_file_or_a_line(
    tmp_path: Path,
) -> None:
    lines = _recorded(tmp_path, _Report("call", "failed"))

    assert [(line["feature"], line["line"]) for line in lines] == [(None, None)]


def test_a_skip_without_a_reason_records_an_empty_reason(tmp_path: Path) -> None:
    # pytest gives a skipped test's report the file, the line and the text «Skipped: <reason>».
    skipped = _Report(
        "setup", "skipped", noted=True, longrepr=("steps/test_count.py", 12, "Skipped: ")
    )

    lines = _recorded(tmp_path, skipped)

    assert [line["reason"] for line in lines] == [""]
