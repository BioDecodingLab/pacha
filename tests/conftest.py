"""Settings that every test of the core shares: the Hypothesis profiles and the markers.

The pull-request checks run Hypothesis derandomised and without its example database, so
a check gives the same verdict on every run; the nightly run draws more examples and keeps
the database, so a rare failure shows and then repeats (D-1119).
"""

import os

import pytest
from hypothesis import settings

from tests.contracts.operations.contract import PENDING

# No deadline: the node runs many tests at once, so a time limit per example would fail
# tests by chance, and the benchmarks measure time instead.
settings.register_profile("pr", derandomize=True, database=None, deadline=None)
settings.register_profile("nightly", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "pr"))

PRIVATE_DATA = "PACHA_PRIVATE_DATA"

# The fixtures give each test its own folder, files, ports, random stream and clock, and the
# guards refuse a SQLite opening or a fixed port that breaks a boundary, in every test (D-1119).
# The last plugin starts the slow acceptance scenarios first, so that no test worker meets one
# at the end of a run and goes on alone (D-1114).
pytest_plugins = (
    "tests.support.fixtures",
    "tests.contracts.architecture.guards",
    "tests.support.scenarios_first",
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip each test of the organisation's real files where their folder is unknown.

    Real files never enter the repository, so such a test reads them only through the
    folder that PACHA_PRIVATE_DATA names (D-1107).

    Args:
        items: The tests that pytest collected.
    """
    if os.environ.get(PRIVATE_DATA):
        return
    skip = pytest.mark.skip(reason=f"{PRIVATE_DATA} is not set")
    for item in items:
        if item.get_closest_marker("private_data"):
            item.add_marker(skip)


def pytest_report_teststatus(report: pytest.TestReport) -> tuple[str, str, str] | None:
    """Report an operation contract test whose operation keeps its skeleton body as pending.

    The test strategy counts a pending test apart from the passed, failed and skipped ones, so
    the summary shows how many contract tests still wait for their operation (D-1119). The hook
    lives in this root file, because pytest-xdist's controller reads only the root conftest
    when it prints each worker's result.

    Args:
        report: The report of one phase of one test.

    Returns:
        The category, letter and word of a pending test, or None to keep pytest's own.
    """
    if report.skipped and isinstance(report.longrepr, tuple):
        reason = report.longrepr[2]
        if reason.removeprefix("Skipped: ").startswith(PENDING):
            return "pending", "p", "PENDING"
    return None
