"""Write the outcome of each scenario's test to a file, with the scenario's feature file and line.

tools/flow_coverage.py must tell which scenario of which feature file passed, failed or is
pending, and a collected test carries neither its feature file nor its line. pytest-bdd keeps
the template of each scenario, with both, in a registry keyed by the test's function. The hook
below reads it when pytest collects the test, so the note exists before any fixture runs, and a
failure in a fixture's setup still counts against its scenario. The recorder then writes one
JSON line per test outcome, with that note, to the file that «--flow-results» names. The tool
loads this module with pytest's «-p» option. Under pytest-xdist the hook runs in each worker,
and the recorder runs only in the process that gathers the reports, since a worker's own file
would overwrite the others' (D-1047, D-1119).
"""

import json
from pathlib import Path
from typing import Final

import pytest
from pytest_bdd.scenario import scenario_wrapper_template_registry

# The two notes that the hook adds to a test; the recorder reads them back from the test's report.
FEATURE_PROPERTY: Final = "pacha_feature"
LINE_PROPERTY: Final = "pacha_scenario_line"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the option that names the results file.

    Args:
        parser: pytest's option parser.
    """
    parser.getgroup("pacha").addoption(
        "--flow-results",
        metavar="FILE",
        default=None,
        help="write one JSON line per test outcome to FILE, for tools.flow_coverage",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Start recording when the run names a results file.

    Args:
        config: pytest's configuration.
    """
    results = config.getoption("--flow-results")
    # pytest-xdist gives the configuration of each worker, and of no other process, a «workerinput».
    if results is not None and not hasattr(config, "workerinput"):
        config.pluginmanager.register(_Recorder(Path(str(results))), "pacha-flow-recorder")


def pytest_itemcollected(item: pytest.Item) -> None:
    """Note the feature file and the line of the scenario that a collected test runs.

    A test that no scenario made, such as a plain function in a step module, gets no note, and
    neither does an item that is no test function.

    Args:
        item: The collected item.
    """
    if not isinstance(item, pytest.Function):
        return
    template = scenario_wrapper_template_registry.get(item.obj)
    if template is not None:
        item.user_properties.append((FEATURE_PROPERTY, template.feature.filename))
        item.user_properties.append((LINE_PROPERTY, template.line_number))


def _reason(report: pytest.TestReport) -> str:
    """Give the first line of why a test failed or was skipped, and nothing for a passed one."""
    longrepr = report.longrepr
    if longrepr is None:
        return ""
    if isinstance(longrepr, tuple):
        # A skipped test's report holds the file, the line and the text «Skipped: <reason>».
        text = str(longrepr[2]).removeprefix("Skipped: ")
    else:
        crash = getattr(longrepr, "reprcrash", None)
        text = str(longrepr) if crash is None else str(crash.message)
    return text.splitlines()[0] if text else ""


class _Recorder:
    """Collect one JSON line for each report that decides a scenario's outcome."""

    def __init__(self, results: Path) -> None:
        self._results = results
        self._lines: list[str] = []

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Keep the report of a test's call, and the report of any phase that did not pass.

        A failure in the setup or the teardown of a test counts against its scenario, so the
        tool sees it whether or not the call ran or passed. The note that pytest_itemcollected
        made rides along, and a test that no scenario made has none, so its lines hold no
        feature file.

        Args:
            report: The report of one phase of one test.
        """
        if report.when != "call" and report.outcome == "passed":
            return
        notes = dict(report.user_properties)
        self._lines.append(
            json.dumps(
                {
                    "nodeid": report.nodeid,
                    "feature": notes.get(FEATURE_PROPERTY),
                    "line": notes.get(LINE_PROPERTY),
                    "outcome": report.outcome,
                    "reason": _reason(report),
                }
            )
        )

    def pytest_sessionfinish(self) -> None:
        """Write the lines, once the whole run has ended."""
        self._results.write_text("".join(f"{line}\n" for line in self._lines), encoding="utf-8")
