"""Run the queue of scripts/lib/browsers.sh with a real flock and a lock of the test's own.

On 3 December 2026 several check runs drove browsers at once on the node, and the browser steps
failed in 30 of 105 runs on waits that ran out (D-1119). The queue makes each browser step wait
its turn on one lock, so one run drives browsers at a time. These tests stand in an invented
command for a browser step and point PACHA_CHECK_CACHE, the folder of the queue's lock, at the
test's own folder. The queue's lock is held either by the test itself or by a queued run. The
last test runs the function start of scripts/check.sh, whose status lines the summary prints.
"""

import fcntl
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest

from tests.support import flock_queues

REPOSITORY = Path(__file__).resolve().parents[3]
CACHES_LIBRARY = REPOSITORY / "scripts" / "lib" / "caches.sh"
LIBRARY = REPOSITORY / "scripts" / "lib" / "browsers.sh"
CHECK_SCRIPT = REPOSITORY / "scripts" / "check.sh"
BASH = shutil.which("bash") or "bash"
FLOCK = shutil.which("flock")
TOUCH = shutil.which("touch") or "touch"
SLEEP = shutil.which("sleep") or "sleep"
# A wait of one second lets a held queue fail the run at once; a minute leaves a run that
# waits for a holder's release far more time than it needs.
SHORT_WAIT = "1"
LONG_WAIT = "60"
# bash reaches flock within milliseconds. The deadline ends only a test whose run neither waits
# nor ends, so it can match the run's own wait and leave a loaded node all the time it needs.
DEADLINE_SECONDS = float(LONG_WAIT)
# /proc and the runs' log offer no event to wait on, so the test reads them every 10 ms.
POLL_SECONDS = 0.01
# A check run asks for its first browser turn minutes after its start, so each queued shell
# starts its count at 500 s, more than any wait of these tests lasts.
SHELL_AGE = 500
# The queue's log counts whole seconds, so a run held this long logs a wait of at least 3 s,
# while a step that ends at once logs a run of 0 or 1 s.
HELD_SECONDS = 3.0

# The program runs scripts/check.sh and scripts/nightly.sh only on the node, which runs Linux,
# and Windows lacks fcntl's locks and /proc (D-1119). mypy, which checks the code as Windows
# too, follows only a test of sys.platform, so this assertion tells it the module's systems.
# conftest.py keeps pytest on Windows from importing the module.
assert sys.platform != "win32"

needs_flock = pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer")
# Linux lists each process's children in this file of /proc when its kernel keeps that list.
OWN_CHILDREN = Path(f"/proc/{os.getpid()}/task/{os.getpid()}/children")
needs_children_list = pytest.mark.skipif(
    not OWN_CHILDREN.exists(), reason="this computer's /proc lists no children of a process"
)


def _queue_lock(root: Path) -> Path:
    return root / "browser-queue.lock"


@contextmanager
def _held_queue(root: Path) -> Iterator[None]:
    """Hold the queue's lock, as another run's browser step would, until the block ends."""
    with flock_queues.held_lock(_queue_lock(root)):
        yield


def _is_free(lock: Path) -> bool:
    """Tell whether no process holds the lock, by taking it without waiting and letting it go."""
    with lock.open("a", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(handle, fcntl.LOCK_UN)
        return True


def _flock_waits_below(pid: int) -> bool:
    """Tell whether a process below the given one is a flock that sleeps.

    flock(1) takes a free lock and ends at once, so a flock that sleeps waits for a held lock.
    /proc/locks cannot show that wait here: it leaves out a lock whose owner has ended, and the
    owner of a queued run's lock is the flock that took it.

    Args:
        pid: The process of a queued run.

    Returns:
        True when a descendant's /proc stat line names the command flock in state «S», such
        as `4242 (flock) S 4240 ...`.
    """
    pending = [pid]
    while pending:
        current = pending.pop()
        task = Path(f"/proc/{current}/task/{current}")
        try:
            line = (task / "stat").read_text(encoding="ascii")
            children = (task / "children").read_text(encoding="ascii").split()
        except OSError:
            # The process ended between the listing of its parent's children and this read.
            continue
        command, _, after = line.partition(" (")[2].rpartition(") ")
        if command == "flock" and after.split()[0] == "S":
            return True
        pending.extend(int(child) for child in children)
    return False


def _wait_for(condition_met: Callable[[], bool], what: str) -> None:
    """Return once the condition holds, and fail the test when the deadline passes first.

    Args:
        condition_met: Tells whether the condition holds.
        what: The condition in words, for the failure's message.
    """
    limit = time.monotonic() + DEADLINE_SECONDS
    while not condition_met():
        if time.monotonic() > limit:
            pytest.fail(f"the test waited {DEADLINE_SECONDS} s for {what}")
        time.sleep(POLL_SECONDS)


def _queued(command: str) -> list[str]:
    """Give the bash command line that runs a command through the queue.

    The shell starts its count of seconds at SHELL_AGE, as scripts/check.sh has run for minutes
    when its browser steps ask for a turn, so a wait counted from the shell's start shows.
    """
    return [
        BASH,
        "-uc",
        f'SECONDS={SHELL_AGE}; . "{CACHES_LIBRARY}" && . "{LIBRARY}" && in_browser_queue {command}',
    ]


def _environment(
    root: Path, wait: str | None, path: str | None = None, extra: dict[str, str] | None = None
) -> dict[str, str]:
    """Give the run's environment, without BROWSER_QUEUE_SECONDS when the wait is None."""
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in {"BROWSER_QUEUE_SECONDS", "BROWSER_WAITS"}
    }
    environment["PACHA_CHECK_CACHE"] = str(root)
    if wait is not None:
        environment["BROWSER_QUEUE_SECONDS"] = wait
    if path is not None:
        environment["PATH"] = path
    return environment | (extra or {})


def _run(
    command: str,
    root: Path,
    wait: str | None,
    path: str | None = None,
    extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command),
        env=_environment(root, wait, path, extra),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def _start(
    command: str, root: Path, extra: dict[str, str], output: int = subprocess.DEVNULL
) -> subprocess.Popen[str]:
    """Start a queued run with the given variables, whose command may read its standard input."""
    return subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command),
        env=_environment(root, LONG_WAIT, extra=extra),
        stdin=subprocess.PIPE,
        stdout=output,
        text=True,
    )


def _log_lines(log: Path) -> list[str]:
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@needs_flock
def test_a_free_queue_runs_the_step_and_returns_its_status(tmp_path: Path) -> None:
    result = _run(f'"{BASH}" -c "exit 3"', tmp_path, SHORT_WAIT)

    assert result.returncode == 3
    assert _queue_lock(tmp_path).is_file()


@needs_flock
def test_the_step_log_gives_the_wait_apart_from_the_run_and_the_waits_file_adds_the_wait(
    tmp_path: Path,
) -> None:
    # The step's earlier turn left its wait in the file, and the summary sums every turn's.
    waits = tmp_path / "journeys.browser-waits"
    waits.write_text("12\n", encoding="utf-8")

    result = _run(
        f'"{BASH}" -c "echo the step runs"',
        tmp_path,
        SHORT_WAIT,
        extra={"BROWSER_WAITS": str(waits)},
    )

    lines = result.stdout.splitlines()
    assert result.returncode == 0
    assert lines[0] == "browser queue: the step waited 0 s for its turn"
    assert lines[1] == "the step runs"
    assert lines[2].startswith("browser queue: the step ran ")
    assert lines[2].endswith(" s in its turn")
    assert waits.read_text(encoding="utf-8") == "12\n0\n"


@needs_flock
@needs_children_list
def test_a_run_that_waits_for_its_turn_logs_the_wait_and_leaves_it_out_of_the_run(
    tmp_path: Path,
) -> None:
    # The test holds the queue until the queued run's flock has slept for HELD_SECONDS, then
    # lets go, and the step ends at once.
    waits = tmp_path / "journeys.browser-waits"
    step = f'"{BASH}" -c "echo the step runs"'

    with ExitStack() as hold:
        hold.enter_context(_held_queue(tmp_path))
        with _start(step, tmp_path, {"BROWSER_WAITS": str(waits)}, subprocess.PIPE) as queued:
            _wait_for(lambda: _flock_waits_below(queued.pid), "the run's wait")
            asleep_since = time.monotonic()
            _wait_for(lambda: time.monotonic() - asleep_since >= HELD_SECONDS, "the hold to end")
            hold.close()
            log = queued.communicate(timeout=120)[0].splitlines()

    waited = int(
        log[0].removeprefix("browser queue: the step waited ").removesuffix(" s for its turn")
    )
    ran = int(log[2].removeprefix("browser queue: the step ran ").removesuffix(" s in its turn"))
    assert queued.returncode == 0
    assert log[1] == "the step runs"
    assert waited >= HELD_SECONDS
    assert int(waits.read_text(encoding="utf-8")) == waited
    assert ran <= 1


@needs_flock
@needs_children_list
def test_two_runs_that_start_at_once_take_turns_and_never_overlap(tmp_path: Path) -> None:
    log = tmp_path / "steps.log"
    # Each stand-in step writes its start, then waits for a line from the test, as a browser
    # step keeps its turn while its browsers run, and then writes its end.
    step = f'"{BASH}" -c \'echo "start $STEP" >>"{log}"; read -r _; echo "end $STEP" >>"{log}"\''

    with ExitStack() as runs:
        started = {
            name: runs.enter_context(_start(step, tmp_path, {"STEP": name}))
            for name in ("first", "second")
        }
        _wait_for(lambda: len(_log_lines(log)) == 1, "the first turn")
        holder = _log_lines(log)[0].split()[1]
        other = "second" if holder == "first" else "first"
        _wait_for(lambda: _flock_waits_below(started[other].pid), "the other run's wait")
        while_held = _log_lines(log)
        started[holder].communicate("done\n", timeout=120)
        _wait_for(lambda: len(_log_lines(log)) == 3, "the other run's turn")
        started[other].communicate("done\n", timeout=120)

    assert while_held == [f"start {holder}"]
    assert _log_lines(log) == [f"start {holder}", f"end {holder}", f"start {other}", f"end {other}"]
    assert [started[name].returncode for name in (holder, other)] == [0, 0]


@needs_flock
def test_a_wait_that_runs_out_fails_the_step_with_its_own_line_without_running_it(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "browsers-started"
    waits = tmp_path / "window-tests.browser-waits"

    with _held_queue(tmp_path):
        result = _run(
            f'"{TOUCH}" "{marker}"', tmp_path, SHORT_WAIT, extra={"BROWSER_WAITS": str(waits)}
        )

    assert result.returncode == 1
    assert not marker.exists()
    assert result.stdout.splitlines() == [
        f"the step did not start: other runs held {_queue_lock(tmp_path)} for 1 s"
    ]
    assert 1 <= int(waits.read_text(encoding="utf-8")) < SHELL_AGE


@needs_flock
def test_a_process_that_the_step_leaves_behind_does_not_keep_the_queue(tmp_path: Path) -> None:
    # The step starts a process in the background and ends, as a browser that outlives its
    # tests would. The step prints the process's id, so the test can end it, and the process
    # writes nowhere, so the run's output ends with the step.
    leave_one = f'"{BASH}" -c \'"{SLEEP}" 300 >/dev/null 2>&1 & echo "left $!"\''
    result = _run(leave_one, tmp_path, SHORT_WAIT)
    left = [int(line.split()[1]) for line in result.stdout.splitlines() if line.startswith("left")]

    try:
        free = _is_free(_queue_lock(tmp_path))
    finally:
        for pid in left:
            os.kill(pid, signal.SIGTERM)

    assert result.returncode == 0
    assert len(left) == 1
    assert free


@needs_flock
@pytest.mark.parametrize(
    ("setting", "wait"), [(None, "3600"), ("45", "45")], ids=["unset", "set-to-45"]
)
def test_flock_waits_as_long_as_the_setting_says_and_an_hour_when_it_is_unset(
    tmp_path: Path, setting: str | None, wait: str
) -> None:
    # The run still takes the queue's lock, through the real flock behind the stand-in.
    assert FLOCK is not None
    path, arguments = flock_queues.recording_flock(tmp_path, FLOCK)

    result = _run(f'"{BASH}" -c "exit 0"', tmp_path / "queue", setting, path=path)

    assert result.returncode == 0
    assert arguments.read_text(encoding="utf-8").splitlines() == ["--wait", wait, "9"]


@needs_flock
def test_a_queue_without_its_folder_runs_the_step_at_once_and_returns_its_status(
    tmp_path: Path,
) -> None:
    # The folder of the lasting caches would lie below a regular file, so mkdir cannot make it.
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("", encoding="utf-8")

    result = _run(f'"{BASH}" -c "echo started; exit 4"', blocker / "caches", SHORT_WAIT)

    assert result.stdout.splitlines() == [
        "the browser queue has no folder, so the step starts its browsers at once",
        "started",
    ]
    assert result.returncode == 4


def test_without_flock_the_step_runs_at_once_and_the_run_returns_its_status(
    tmp_path: Path,
) -> None:
    # Another run holds the queue, and the step still starts at once, since without flock the
    # queue cannot see that run.
    path = flock_queues.path_without_flock(tmp_path)
    with _held_queue(tmp_path):
        result = _run(f'"{BASH}" -c "echo started; exit 3"', tmp_path, SHORT_WAIT, path=path)

    assert result.stdout.splitlines() == [
        "flock is missing, so the step starts its browsers without waiting for a turn",
        "started",
    ]
    assert result.returncode == 3


@pytest.mark.parametrize(
    ("waits", "note"),
    [
        (None, ""),
        ("", ""),
        ("0\n", "waited 0 s for the browsers\n"),
        ("12\n30\n", "waited 42 s for the browsers\n"),
    ],
    ids=["no-turn", "empty-file", "one-turn", "two-turns"],
)
def test_the_summary_note_sums_the_waits_of_the_step(
    tmp_path: Path, waits: str | None, note: str
) -> None:
    file = tmp_path / "pre-commit.browser-waits"
    if waits is not None:
        file.write_text(waits, encoding="utf-8")

    result = subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        [BASH, "-uc", f'. "{LIBRARY}" && browser_waits_note "{file}"'],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 0
    assert result.stdout == note


def _check_function(name: str) -> str:
    """Give one function of scripts/check.sh, from `name() {` to the `}` at the first column."""
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    found = re.search(rf"^{name}\(\) \{{\n.*?^\}}$", script, re.MULTILINE | re.DOTALL)
    assert found is not None, f"scripts/check.sh defines no function {name}"
    return found[0]


@needs_flock
def test_a_check_status_gives_the_browser_wait_after_the_time_and_other_checks_give_none(
    tmp_path: Path,
) -> None:
    # The summary of scripts/check.sh prints each status that its function start writes. The
    # two browser checks share the queue in the test's own folder, and digits become N, since
    # the times and the waits depend on the computer.
    names = ("window-tests", "journeys", "vale")
    script = "\n".join(
        [
            f'CHECKS=()\nOUT="{tmp_path}"\n. "{CACHES_LIBRARY}"\n. "{LIBRARY}"',
            _check_function("start"),
            f'start window-tests in_browser_queue "{BASH}" -c "exit 0"',
            f'start journeys in_browser_queue "{BASH}" -c "exit 1"',
            f'start vale "{BASH}" -c "exit 0"',
            "wait",
        ]
    )

    subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own script.
        [BASH, "-uc", script],
        env=_environment(tmp_path / "queue", LONG_WAIT),
        check=True,
        timeout=120,
    )

    statuses = {
        name: re.sub(r"\d+", "N", (tmp_path / f"{name}.status").read_text(encoding="utf-8"))
        for name in names
    }
    assert statuses == {
        "window-tests": "passed N waited N s for the browsers\n",
        "journeys": "failed N waited N s for the browsers\n",
        "vale": "passed N \n",
    }
