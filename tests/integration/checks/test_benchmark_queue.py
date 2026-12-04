"""Run the queue of scripts/lib/benchmarks.sh with a real flock and a lock of the test's own.

Every run of scripts/check.sh and scripts/nightly.sh times its benchmarks on the same four CPUs.
On 4 December 2026 a check run timed its benchmarks inside the nightly's benchmark step, and the
nightly missed two budgets (D-1119). The queue makes each benchmark step wait for its turn, so
one run times at a time. These tests stand in a small script for the benchmarks and point
PACHA_CHECK_CACHE at a temporary folder, so they never touch the queue of the node's real runs.
"""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
LIBRARY = REPOSITORY / "scripts" / "lib" / "benchmarks.sh"
# The queue reads the folder of its lock from cache_root, which this library holds.
CACHES = REPOSITORY / "scripts" / "lib" / "caches.sh"
# A wait of one second lets a held queue fail the run at once; a minute leaves a run that waits
# for the holder far more time than it needs.
SHORT_WAIT = "1"
LONG_WAIT = "60"
BASH = shutil.which("bash") or "bash"
FLOCK = shutil.which("flock")
TOUCH = shutil.which("touch") or "touch"
# bash reaches flock within milliseconds, so the deadline ends only a test whose second run
# neither waits nor starts, and it leaves a loaded node all the time it needs.
START_DEADLINE_SECONDS = float(LONG_WAIT)
# A file offers no event to wait on, so the test looks again every 10 ms.
POLL_SECONDS = 0.01
# The library writes the wait and the run of a step on lines of their own.
WAITED = re.compile(r"^benchmark queue: the benchmarks waited \d+ s for their turn$", re.MULTILINE)
RAN = re.compile(r"^benchmark queue: the benchmarks ran \d+ s in their turn$", re.MULTILINE)

# The program runs both scripts only on the node, which runs Linux (D-1119), and these tests hand
# bash POSIX paths, which Windows lacks.
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the node's scripts run on Linux")
needs_flock = pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer")

# The stand-in benchmarks write when they start and end. The run named «first» then says that it
# holds the queue and waits for a line from the test, as a long benchmark step keeps the queue.
STAND_IN_BENCHMARKS = """#!{bash}
echo "$1 starts" >>"$TIMINGS"
if [ "$1" = first ]; then
  echo holding
  read -r _
fi
echo "$1 ends" >>"$TIMINGS"
"""


def _queue_lock(cache: Path) -> Path:
    return cache / "benchmark-queue.lock"


def _queued(command: str) -> list[str]:
    """Give the bash command line that runs a command through the queue."""
    return [BASH, "-c", f'. "{CACHES}" && . "{LIBRARY}" && in_benchmark_queue {command}']


def _environment(
    cache: Path, wait: str | None, path: str | None = None, timings: Path | None = None
) -> dict[str, str]:
    """Give a run's environment, without BENCHMARK_QUEUE_SECONDS when the wait is None."""
    environment = {
        name: value for name, value in os.environ.items() if name != "BENCHMARK_QUEUE_SECONDS"
    }
    environment["PACHA_CHECK_CACHE"] = str(cache)
    if wait is not None:
        environment["BENCHMARK_QUEUE_SECONDS"] = wait
    if path is not None:
        environment["PATH"] = path
    if timings is not None:
        environment["TIMINGS"] = str(timings)
    return environment


def _run(
    command: str, cache: Path, wait: str | None, path: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command),
        env=_environment(cache, wait, path),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def _stand_in_benchmarks(folder: Path) -> Path:
    script = folder / "benchmarks"
    script.write_text(STAND_IN_BENCHMARKS.format(bash=BASH), encoding="utf-8")
    script.chmod(0o755)
    return script


def _stand_in_flock(folder: Path, arguments: Path) -> str:
    """Put a flock first on a PATH that writes down its arguments and hands the call on.

    Args:
        folder: An empty folder of the test, which receives the stand-in.
        arguments: The file into which the stand-in writes its arguments, one per line, just
            before the real flock takes or waits for the lock.

    Returns:
        The PATH that finds the stand-in before the real flock.
    """
    stand_in = folder / "flock"
    stand_in.write_text(
        f'#!{BASH}\nprintf "%s\\n" "$@" >"{arguments}"\nexec "{FLOCK}" "$@"\n', encoding="utf-8"
    )
    stand_in.chmod(0o755)
    return f"{folder}{os.pathsep}{os.environ['PATH']}"


def _read_until_holding(run: subprocess.Popen[str]) -> list[str]:
    """Give the lines that a holding run prints, up to and with its line «holding»."""
    # Popen opens a pipe for each stream that the call asks for, so stdout is never None here.
    assert run.stdout is not None
    lines = [run.stdout.readline()]
    while lines[-1] not in {"holding\n", ""}:
        lines.append(run.stdout.readline())
    return lines


def _wait_until(ready: Path, timings: Path, second: subprocess.Popen[str]) -> None:
    """Return once the second run asks flock for the lock or starts its step."""
    limit = time.monotonic() + START_DEADLINE_SECONDS
    while not ready.exists() and "second starts" not in _read(timings):
        if second.poll() is not None:
            pytest.fail(f"the second run ended with status {second.returncode} before its turn")
        if time.monotonic() > limit:
            pytest.fail("the second run neither waited for the queue nor started its step")
        time.sleep(POLL_SECONDS)


def _read(file: Path) -> str:
    return file.read_text(encoding="utf-8") if file.exists() else ""


@needs_flock
def test_a_free_queue_runs_the_step_logs_its_wait_and_run_and_returns_its_status(
    tmp_path: Path,
) -> None:
    cache = tmp_path / "cache"

    result = _run(f'"{BASH}" -c "exit 3"', cache, SHORT_WAIT)

    assert result.returncode == 3
    assert _queue_lock(cache).is_file()
    assert WAITED.search(result.stdout)
    assert RAN.search(result.stdout)


@needs_flock
def test_two_runs_take_turns_so_the_second_times_only_after_the_first_ends(
    tmp_path: Path,
) -> None:
    cache = tmp_path / "cache"
    timings = tmp_path / "timings"
    benchmarks = _stand_in_benchmarks(tmp_path)
    stand_ins = tmp_path / "bin"
    stand_ins.mkdir()
    asked = tmp_path / "second-asks-for-the-lock"

    with subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(f'"{benchmarks}" first'),
        env=_environment(cache, LONG_WAIT, timings=timings),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as first:
        first_says = _read_until_holding(first)
        with subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
            _queued(f'"{benchmarks}" second'),
            env=_environment(
                cache, LONG_WAIT, path=_stand_in_flock(stand_ins, asked), timings=timings
            ),
            stdout=subprocess.PIPE,
            text=True,
        ) as second:
            _wait_until(asked, timings, second)
            # The first run's benchmarks end, as a check run's do, and it lets go of the queue.
            first_rest, _ = first.communicate("done\n", timeout=120)
            second_says, _ = second.communicate(timeout=120)

    assert first_says[-1] == "holding\n"
    assert _read(timings).splitlines() == [
        "first starts",
        "first ends",
        "second starts",
        "second ends",
    ]
    assert (first.returncode, second.returncode) == (0, 0)
    assert RAN.search(first_rest)
    assert WAITED.search(second_says)
    assert RAN.search(second_says)


@needs_flock
def test_a_queue_held_past_the_wait_fails_the_step_on_a_line_of_its_own_without_running_it(
    tmp_path: Path,
) -> None:
    cache = tmp_path / "cache"
    timings = tmp_path / "timings"
    benchmarks = _stand_in_benchmarks(tmp_path)
    marker = tmp_path / "second-benchmarks-ran"

    with subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(f'"{benchmarks}" first'),
        env=_environment(cache, LONG_WAIT, timings=timings),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as first:
        _read_until_holding(first)
        second = _run(f'"{TOUCH}" "{marker}"', cache, SHORT_WAIT)
        first.communicate("done\n", timeout=120)

    assert second.returncode == 1
    assert not marker.exists()
    assert second.stdout == (
        f"the benchmarks did not start: other runs held {_queue_lock(cache)} for 1 s\n"
    )


def test_without_flock_the_step_runs_at_once_and_the_run_returns_its_status(
    tmp_path: Path,
) -> None:
    # The PATH holds only touch, as a computer without flock, such as a Mac, would offer.
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "touch").symlink_to(TOUCH)
    marker = tmp_path / "benchmarks-ran"

    result = _run(
        f'"{BASH}" -c \'touch "{marker}"; exit 3\'', tmp_path / "cache", SHORT_WAIT, str(tools)
    )

    assert result.returncode == 3
    assert marker.is_file()
    assert "flock is missing" in result.stdout


@needs_flock
def test_without_a_folder_for_the_lock_the_step_runs_at_once(tmp_path: Path) -> None:
    # A file where the folder of the caches should be keeps mkdir from making that folder.
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("", encoding="utf-8")
    marker = tmp_path / "benchmarks-ran"

    result = _run(f'"{TOUCH}" "{marker}"', blocker / "cache", SHORT_WAIT)

    assert result.returncode == 0
    assert marker.is_file()
    assert "the benchmark queue has no folder" in result.stdout


@needs_flock
@pytest.mark.parametrize(
    ("setting", "wait"), [(None, "2400"), ("45", "45")], ids=["unset", "set-to-45"]
)
def test_flock_waits_as_long_as_the_setting_says_and_40_minutes_when_it_is_unset(
    tmp_path: Path, setting: str | None, wait: str
) -> None:
    stand_ins = tmp_path / "bin"
    stand_ins.mkdir()
    arguments = tmp_path / "flock-arguments"

    result = _run(
        f'"{BASH}" -c "exit 0"', tmp_path / "cache", setting, _stand_in_flock(stand_ins, arguments)
    )

    assert result.returncode == 0
    assert arguments.read_text(encoding="utf-8").splitlines() == ["--wait", wait, "9"]
