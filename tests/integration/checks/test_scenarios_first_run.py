"""Run a small invented suite with pytest-xdist and the plugin that starts the scenarios first.

The plugin cuts the list of tests as pytest-xdist does and must see the list that pytest-xdist
will cut. Both hold only in a real run, with the shuffle of pytest-randomly and an option «-m»
that takes tests out (D-1114, D-1119).
"""

import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[3]
WORKERS = 2
SCENARIOS = 4
# SCENARIOS and QUICK_TESTS add up to an odd number, so the two shares differ in length, and a cut
# that rounds the other way misses the head of the second share.
QUICK_TESTS = 21
SLOW_TESTS = 20
# Each worker writes the tests that it runs, in its order, into a file of its own.
CONFTEST = """import os
from pathlib import Path


def pytest_runtest_setup(item):
    with Path(os.environ["PYTEST_XDIST_WORKER"] + ".ran").open("a") as ran:
        ran.write(item.nodeid + "\\n")
"""


def _invent_suite(folder: Path) -> None:
    """Write a suite of scenarios, quick tests and tests that carry the marker «slow»."""
    files = {
        "pytest.ini": "[pytest]\nmarkers =\n    slow: a test that the run leaves out\n",
        "conftest.py": CONFTEST,
        "tests/acceptance/test_scenarios.py": _tests("scenario", SCENARIOS),
        "tests/unit/test_quick.py": _tests("quick", QUICK_TESTS),
        "tests/unit/test_slow.py": "import pytest\n\npytestmark = pytest.mark.slow\n"
        + _tests("slow", SLOW_TESTS),
    }
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")


def _tests(name: str, count: int) -> str:
    return "".join(f"\n\ndef test_{name}_{number}():\n    pass\n" for number in range(count))


def _run_suite(folder: Path) -> list[list[str]]:
    """Run the suite's tests but the slow ones, and give what each worker ran, in its order."""
    # A test worker runs this test, and the child must read none of the variables that
    # pytest-xdist and pytest set in it. The child loads the three plugins that it names and
    # no other, so it starts in about a second.
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTEST_")
    }
    environment |= {"PYTHONPATH": str(REPOSITORY), "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
    command = [sys.executable, "-m", "pytest", "tests", "-m", "not slow", "-p", "no:cacheprovider"]
    command += ["-p", "xdist", "-n", str(WORKERS), "--dist", "worksteal"]
    # One seed gives one shuffle, so the test gives the same verdict on every run. The seed must put
    # quick tests first, or a plugin that takes every test for a scenario would pass as well.
    command += ["-p", "randomly", "--randomly-seed=2"]
    command += ["-p", "tests.support.scenarios_first"]
    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own suite.
        command, capture_output=True, check=False, cwd=folder, env=environment, text=True
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return [
        file.read_text(encoding="utf-8").splitlines() for file in sorted(folder.glob("gw*.ran"))
    ]


def test_each_worker_starts_with_a_scenario_and_each_test_runs_once(tmp_path: Path) -> None:
    _invent_suite(tmp_path)

    ran = _run_suite(tmp_path)

    assert ["test_scenario_" in tests[0] for tests in ran] == [True] * WORKERS
    counts = Counter(test for tests in ran for test in tests)
    assert len(counts) == SCENARIOS + QUICK_TESTS
    assert set(counts.values()) == {1}
