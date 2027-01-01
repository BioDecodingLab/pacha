"""Tests that the limits of the check «tests» cut each library's threads, as Linux counts them.

The check «tests» of scripts/check.sh sets one variable per library that reads its limit when
it loads, and the plugin tests.support.one_thread sets DuckDB's and x265's own settings. A
variable with a wrong name changes nothing and fails no test, so these tests count the threads
that each library starts under the limits (D-1119). Linux lists a process's threads under /proc.
The plugin limits nothing unless its fixture runs for each test, so one test runs pytest with
the plugin, as the check does, and reads the limits from a test of that run.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="only Linux lists a process's threads under /proc"
)

CHECK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check.sh"
# The check «tests» sets its variables on the lines before its `run pytest`.
LIMITS = re.compile(r"^\s*(?P<limits>(?:[A-Z_]+=\S+ )+)\\\n\s*run pytest ", re.MULTILINE)

# Each child uses one library's pool, then prints how many threads it holds. rayon's pool
# counts one thread more than the others, since rayon starts its threads apart from the caller.
USES_POOL: Final = {
    "numpy": ("import numpy; matrix = numpy.ones((300, 300)); matrix @ matrix", 1),
    "torch": ("import torch; matrix = torch.ones(300, 300); (matrix @ matrix).sum()", 1),
    "rayon": ("import pacha_loops; pacha_loops.digest_media(bytes(1000))", 2),
}
COUNT_THREADS: Final = "import os; print(len(os.listdir('/proc/self/task')))"
LOADED_BY_PLUGIN: Final = (
    "import sys; import tests.support.one_thread; "
    "print(*(name for name in sys.modules if name.split('.')[0] in ('pacha', 'pacha_worker')))"
)
# Under the limits, DuckDB still starts and ends a few threads around a connection, when it
# chooses: on 28 November 2026 the count moved from 5 fewer to 8 more on the node. Either
# setting left at its default starts one thread per online core, 255 more on the node's 256
# cores. The checks never retry a test (D-1119), so the bound must hold on every run: 32 does,
# and on the node it still finds a pool that the settings miss.
DUCKDB_THREAD_BOUND: Final = 32
# The child counts before its first query, which is the one that starts threads for good: a pool
# that this query left behind would hide inside a later count. DuckDB loads NumPy with it, whose
# BLAS has threads of its own, so the child loads NumPy first.
DUCKDB_THREADS: Final = """
import json
import os
import sys
from pathlib import Path

import numpy
import pytest

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import FileKey, unlocked
from pacha.shared_kernel.views import AnalysisFiles
from tests.support import module_files, one_thread

SETTINGS = "SELECT current_setting('threads'), current_setting('async_threads')"
folder = Path(sys.argv[1])
with pytest.MonkeyPatch.context() as patch, unlocked(folder, FileKey.random()):
    one_thread.limit_threads(patch)
    module_files.ModuleFiles(folder).arrange(Module.MEDIA, "card", {"id": "card-1"})
    before = len(os.listdir("/proc/self/task"))
    with AnalysisFiles(folder, [Module.MEDIA]).reading() as session:
        rows = session.execute("SELECT id FROM media.card").fetchall()
        settings = session.execute(SETTINGS).fetchall()
        inside = len(os.listdir("/proc/self/task"))
print(json.dumps({"rows": rows, "settings": settings, "started": inside - before}))
"""
# The child counts its threads while x265 encodes a HEIC photo under the plugin's limits. A
# sample can miss a thread, so the peak never exceeds the threads that x265 started.
X265_PEAK: Final = """
import os
import threading

import pytest

from tests.support import media_samples, one_thread

peak = [0]
done = threading.Event()


def watch() -> None:
    while not done.is_set():
        peak[0] = max(peak[0], len(os.listdir("/proc/self/task")))


with pytest.MonkeyPatch.context() as patch:
    one_thread.limit_threads(patch)
    watcher = threading.Thread(target=watch)
    watcher.start()
    before = len(os.listdir("/proc/self/task"))
    media_samples.heic(size=(640, 480))
    done.set()
    watcher.join()
print(peak[0] - before)
"""
# A test of the child's session writes what each limited module reads to the file that
# THREAD_PROBE names.
SESSION_PROBE: Final = """
import importlib
import json
import os
from pathlib import Path

WORKER_MODULES = ("pacha_worker.detection", "pacha_worker.runners", "pacha_worker.scoring")
LIMITED = ("threads", "async_threads")


def test_the_limits_hold_in_a_test_of_the_session() -> None:
    copied_tables = importlib.import_module("pacha.shared_kernel.copied_tables")
    samples = importlib.import_module("tests.support.media_samples")
    seen = {
        "cores": [importlib.import_module(name).usable_cores() for name in WORKER_MODULES],
        "duckdb": {name: copied_tables._IN_MEMORY.get(name) for name in LIMITED},
        "x265": dict(samples.HEIC_ENCODER_SETTINGS),
    }
    Path(os.environ["THREAD_PROBE"]).write_text(json.dumps(seen), encoding="utf-8")
"""


def _check_limits() -> dict[str, str]:
    found = LIMITS.search(CHECK_SCRIPT.read_text(encoding="utf-8"))
    assert found is not None, "the check «tests» sets no variable before its pytest"
    return dict(pair.split("=", 1) for pair in found["limits"].split())


@pytest.mark.parametrize("library", sorted(USES_POOL))
def test_a_library_that_reads_the_environment_starts_at_most_one_thread_under_the_check(
    library: str,
) -> None:
    code, threads = USES_POOL[library]
    environment = {**os.environ, **_check_limits()}

    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [sys.executable, "-c", f"{code}; {COUNT_THREADS}"],
        capture_output=True,
        check=True,
        text=True,
        env=environment,
    )

    assert int(completed.stdout) == threads


def test_the_plugin_loads_no_module_of_pacha_before_coverage_starts() -> None:
    # pytest loads a plugin of -p before pytest-cov starts, and a module loaded earlier loses
    # its import-time lines from the floors, as the shared kernel's did on 27 November 2026.
    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [sys.executable, "-c", LOADED_BY_PLUGIN],
        capture_output=True,
        check=True,
        cwd=CHECK_SCRIPT.parents[1],
        text=True,
    )

    assert completed.stdout.split() == []


def test_duckdb_reads_on_one_thread_for_queries_and_one_for_files(tmp_path: Path) -> None:
    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [sys.executable, "-c", DUCKDB_THREADS, str(tmp_path)],
        capture_output=True,
        check=True,
        cwd=CHECK_SCRIPT.parents[1],
        text=True,
        env={**os.environ, **_check_limits()},
    )

    counted = json.loads(completed.stdout)
    assert (counted["rows"], counted["settings"]) == ([["card-1"]], [[1, 1]])
    assert counted["started"] <= DUCKDB_THREAD_BOUND


def test_x265_starts_at_most_two_threads_for_a_heic_photo_under_the_plugin() -> None:
    # Without the limit, x265 started about 260 threads for the node's 256 online cores,
    # whatever the worker's affinity; with one pool, it added two threads on the node.
    environment = {**os.environ, **_check_limits()}

    completed = subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [sys.executable, "-c", X265_PEAK],
        capture_output=True,
        check=True,
        cwd=CHECK_SCRIPT.parents[1],
        text=True,
        env=environment,
    )

    assert int(completed.stdout) <= 2


def test_the_plugin_limits_each_test_of_a_session_that_loads_it(tmp_path: Path) -> None:
    # The child hands the plugin to a pytest-xdist worker, as the check «tests» does, and runs
    # one test file there. Its own pytest.ini keeps the repository's settings out, and it loads
    # no other plugin, so it starts in about a second instead of nine.
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_probe.py").write_text(SESSION_PROBE, encoding="utf-8")
    probe = tmp_path / "seen.json"
    command = [sys.executable, "-m", "pytest", "-p", "xdist.plugin", "-n", "1"]
    command += ["-p", "tests.support.one_thread", "-p", "no:cacheprovider"]
    environment = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "THREAD_PROBE": str(probe)}

    subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own code.
        [*command, str(tmp_path / "test_probe.py")],
        capture_output=True,
        check=True,
        cwd=CHECK_SCRIPT.parents[1],
        env=environment,
    )

    assert json.loads(probe.read_text(encoding="utf-8")) == {
        "cores": [1, 1, 1],
        "duckdb": {"threads": "1", "async_threads": "1"},
        "x265": {"x265:pools": "1"},
    }
