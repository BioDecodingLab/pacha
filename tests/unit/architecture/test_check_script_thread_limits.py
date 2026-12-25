"""Tests of the check «tests» and of the steps that keep the libraries' own threads.

The check «tests» limits the libraries' threads and lists its 30 slowest phases. The benchmarks
keep four threads, since QA-3 times ONNX Runtime on four cores. In scripts/nightly.sh only the
mutation step sets limits, which tests/integration/checks/test_benchmark_pins.py checks; the other
steps keep each library's default (D-1119). The check also starts its workers without
git's configuration in the home folder.
"""

from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parents[3]
CHECK_SCRIPT = ROOT / "scripts" / "check.sh"
NIGHTLY_SCRIPT = ROOT / "scripts" / "nightly.sh"
LIMITS: Final = (
    "OPENBLAS_NUM_THREADS=1",
    "OMP_NUM_THREADS=1",
    "RAYON_NUM_THREADS=1",
    "-p tests.support.one_thread",
)


def _function(script: str, name: str) -> str:
    """Give a shell function's text, from its opening line to its closing brace."""
    start = script.index(f"\n{name}() {{\n")
    return script[start : script.index("\n}\n", start)]


def test_the_check_tests_limits_each_library_and_lists_its_slowest_phases() -> None:
    check_tests = _function(CHECK_SCRIPT.read_text(encoding="utf-8"), "check_tests")

    assert [limit in check_tests for limit in LIMITS] == [True] * len(LIMITS)
    assert "--durations=30" in check_tests


def test_the_check_tests_skips_the_git_configuration_of_the_home_folder() -> None:
    # pytest-benchmark runs six git commands as each worker starts, and git's reading of its
    # configuration in the node's NFS home made each start wait 30 to 75 s (D-1119).
    check_tests = _function(CHECK_SCRIPT.read_text(encoding="utf-8"), "check_tests")

    assert "GIT_CONFIG_GLOBAL=/dev/null" in check_tests


def test_the_benchmarks_and_the_nightly_test_runs_keep_each_librarys_threads() -> None:
    benchmarks = _function(CHECK_SCRIPT.read_text(encoding="utf-8"), "check_benchmarks")
    nightly = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    other_steps = nightly.replace(_function(nightly, "mutation"), "")

    assert [limit for limit in LIMITS if limit in benchmarks or limit in other_steps] == []
