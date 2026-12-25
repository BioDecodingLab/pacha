"""Run the queue of scripts/lib/browsers.sh with a real flock and a lock of the test's own.

On 3 December 2026 several check runs drove browsers at once on the node, and the browser steps
failed in 30 of 105 runs on waits that ran out (D-1119). The queue makes each browser step wait
its turn on one lock, so one run drives browsers at a time. A run of the program, whose
environment sets PACHA_CHECK_JOBS, takes the next turn before any own run, since the program's
runs gate each merge (D-1114). These tests stand in an invented command for a browser step and
point PACHA_CHECK_CACHE, the folder of the queue's lock, at the test's own folder. Each test sets
or removes PACHA_CHECK_JOBS itself, because the node's check sets it and an agent's run does not.
It also removes PACHA_OWN_JOBS, which an agent's run may set and which marks no run. The queue's
lock is held either by the test itself or by a queued run. A step with cores of its own, such as
the journeys of the merge queue's check, passes the queue. The last test runs the function start
of scripts/check.sh, whose status lines the summary prints.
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
from contextlib import AbstractContextManager, ExitStack, contextmanager
from enum import Enum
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
TRUE = shutil.which("true") or "true"
# A wait of one second lets a held queue fail the run at once; a minute leaves a run that
# waits for a holder's release far more time than it needs.
SHORT_WAIT = "1"
LONG_WAIT = "60"
# bash reaches flock within milliseconds. The deadline ends only a test whose run neither waits
# nor ends, so it can match the run's own wait and leave a loaded node all the time it needs.
DEADLINE_SECONDS = float(LONG_WAIT)
# /proc and the runs' log offer no event to wait on, so the test reads them every 10 ms.
POLL_SECONDS = 0.01
# bash's SECONDS counts from the shell's start, and the queue reads it where bash lacks
# EPOCHREALTIME. A check run asks for its first browser turn minutes after its start, so each
# queued shell starts that count at 500 s, more than any wait of these tests lasts.
SHELL_AGE = 500
# The queue's log rounds each span down to whole seconds, so a run held this long logs a wait of
# at least 3 s. A step that ends at once logs a run of 0 s, and the test allows 1 s for a loaded
# node.
HELD_SECONDS = 3.0
# A run of the program that waits for the queue sleeps in this flock, whose arguments name the
# wait of _start and the queue's descriptor.
QUEUE_WAIT = ("flock", "--wait", LONG_WAIT, "9")
# An own run sleeps between its tries of the queue, five seconds unless BROWSER_POLL_SECONDS
# says otherwise. The tests that wait for an own run's turn try every second, to end sooner.
OWN_POLL_DEFAULT = "5"
FAST_POLL = {"BROWSER_POLL_SECONDS": "1"}
# A tick of the wall clock falls at the fraction 0 of its second. A run that starts at the first
# fraction below takes a free queue across the next tick; a run that starts at the second takes
# the queue before that tick and then runs a step of TICK_STEP_SECONDS across it.
TICK_IN_THE_WAIT = 900_000
TICK_IN_THE_RUN = 700_000
TICK_STEP_SECONDS = "0.3"
# The stand-in flock sleeps 60 ms before each call, so the take of a free queue lasts at least
# 120 ms: two calls for a run of the program, three for an own run. A take aimed at 100 ms before
# a tick therefore spans it whenever bash reaches the queue less than 100 ms late; on the node,
# bash came 6 to 8 ms late.
SLOW_FLOCK_SECONDS = "0.06"
# The tests that set the queue's clock start it at this reading of EPOCHREALTIME.
CLOCK_START = "1797620497.000000"

# The program runs scripts/check.sh and scripts/nightly.sh only on the node, which runs Linux,
# and Windows lacks fcntl's locks and /proc (D-1119). mypy, which checks the code as Windows
# too, follows only a test of sys.platform, so this assertion tells it the module's systems.
# conftest.py keeps pytest on Windows from importing the module.
assert sys.platform != "win32"


class RunClass(Enum):
    """The two classes of check run that the queue orders, each named as the step's log names it."""

    PROGRAM = "a run of the program"
    OWN = "an own run"


needs_flock = pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer")
# Linux lists each process's children in this file of /proc when its kernel keeps that list.
OWN_CHILDREN = Path(f"/proc/{os.getpid()}/task/{os.getpid()}/children")
needs_children_list = pytest.mark.skipif(
    not OWN_CHILDREN.exists(), reason="this computer's /proc lists no children of a process"
)


def _queue_lock(root: Path) -> Path:
    return root / "browser-queue.lock"


def _program_lock(root: Path) -> Path:
    return root / "browser-queue-program.lock"


@contextmanager
def _held_queue(root: Path) -> Iterator[None]:
    """Hold the queue's lock, as another run's browser step would, until the block ends."""
    with flock_queues.held_lock(_queue_lock(root)):
        yield


@contextmanager
def _waiting_program_run(root: Path) -> Iterator[None]:
    """Hold the program's file in shared mode, as a waiting run of the program would."""
    lock = _program_lock(root)
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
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


def _sleeps_below(pid: int, words: tuple[str, ...]) -> bool:
    """Tell whether a process below the given one sleeps in a command that starts with the words.

    flock(1) takes a free lock and ends at once, so a flock that sleeps waits for a held lock.
    An own run sleeps in sleep(1) only after a try of the queue failed. /proc/locks cannot show
    a flock's wait here: it leaves out a lock whose owner has ended, and the owner of a queued
    run's lock is the flock that took it.

    Args:
        pid: The process of a queued run.
        words: The first words of the command, such as QUEUE_WAIT or `("sleep",)`.

    Returns:
        True when a descendant's /proc stat line gives the state «S», such as
        `4242 (flock) S 4240 ...`, and its command line starts with the words.
    """
    pending = [pid]
    while pending:
        current = pending.pop()
        task = Path(f"/proc/{current}/task/{current}")
        try:
            line = (task / "stat").read_text(encoding="ascii")
            command = (task / "cmdline").read_bytes().split(b"\0")
            children = (task / "children").read_text(encoding="ascii").split()
        except OSError:
            # The process ended between the listing of its parent's children and this read.
            continue
        state = line.rpartition(") ")[2].split()[0]
        if state == "S" and tuple(word.decode() for word in command[: len(words)]) == words:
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


def _queued(command: str, first: str = "") -> list[str]:
    """Give the bash command line that runs a command through the queue.

    The shell starts its count of seconds at SHELL_AGE, as scripts/check.sh has run for minutes
    when its browser steps ask for a turn, so a wait counted from the shell's start shows. The
    first commands, such as a sleep until a moment of the wall clock, run right before the queue.
    """
    return [
        BASH,
        "-uc",
        (
            f'SECONDS={SHELL_AGE}; . "{CACHES_LIBRARY}" && . "{LIBRARY}" && '
            f"{first}in_browser_queue {command}"
        ),
    ]


def _environment(
    root: Path,
    wait: str | None,
    run: RunClass,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Give the run's environment, without BROWSER_QUEUE_SECONDS when the wait is None.

    A run of the program gets PACHA_CHECK_JOBS, as the program sets it. An own run loses that
    variable, and every run loses PACHA_OWN_JOBS, since the test's process may hold both. The
    extra variables, such as a PATH, come last.
    """
    environment = {
        name: value
        for name, value in os.environ.items()
        if name
        not in {
            "BROWSER_QUEUE_SECONDS",
            "BROWSER_POLL_SECONDS",
            "BROWSER_WAITS",
            "PACHA_CHECK_JOBS",
            "PACHA_OWN_JOBS",
        }
    }
    environment["PACHA_CHECK_CACHE"] = str(root)
    if run is RunClass.PROGRAM:
        environment["PACHA_CHECK_JOBS"] = "6"
    if wait is not None:
        environment["BROWSER_QUEUE_SECONDS"] = wait
    return environment | (extra or {})


def _run(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per part a test varies.
    command: str,
    root: Path,
    wait: str | None,
    run: RunClass,
    extra: dict[str, str] | None = None,
    *,
    first: str = "",
) -> subprocess.CompletedProcess[str]:
    """Run a command through the queue to its end, after the first commands of _queued."""
    return subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command, first),
        env=_environment(root, wait, run, extra),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def _start(
    command: str,
    root: Path,
    run: RunClass,
    extra: dict[str, str],
    output: int = subprocess.DEVNULL,
) -> subprocess.Popen[str]:
    """Start a queued run with the given variables, whose command may read its standard input."""
    return subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command),
        env=_environment(root, LONG_WAIT, run, extra=extra),
        stdin=subprocess.PIPE,
        stdout=output,
        text=True,
    )


def _log_lines(log: Path) -> list[str]:
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@needs_flock
@pytest.mark.parametrize("run", list(RunClass))
def test_a_free_queue_runs_the_step_and_returns_its_status(tmp_path: Path, run: RunClass) -> None:
    result = _run(f'"{BASH}" -c "exit 3"', tmp_path, SHORT_WAIT, run)

    assert result.returncode == 3
    assert _queue_lock(tmp_path).is_file()


@needs_flock
@pytest.mark.parametrize(
    ("run", "extra"),
    [
        (RunClass.PROGRAM, {}),
        (RunClass.OWN, {}),
        (RunClass.OWN, {"PACHA_CHECK_JOBS": ""}),
        (RunClass.OWN, {"PACHA_OWN_JOBS": "12"}),
    ],
    ids=["program-run", "own-run", "own-run-with-an-empty-mark", "own-run-with-twelve-workers"],
)
def test_the_step_log_gives_the_wait_and_the_class_apart_from_the_run_and_adds_the_wait(
    tmp_path: Path, run: RunClass, extra: dict[str, str]
) -> None:
    # The step's earlier turn left its wait in the file, and the summary sums every turn's. A
    # person who writes `PACHA_CHECK_JOBS= bash scripts/check.sh` starts an own run, since
    # check.sh counts an empty value as none and only the program sets a number there. A coder's
    # PACHA_OWN_JOBS gives the run more test workers and never the program's turn.
    waits = tmp_path / "journeys.browser-waits"
    waits.write_text("12\n", encoding="utf-8")

    result = _run(
        f'"{BASH}" -c "echo the step runs"',
        tmp_path,
        SHORT_WAIT,
        run,
        extra={"BROWSER_WAITS": str(waits)} | extra,
    )

    lines = result.stdout.splitlines()
    assert result.returncode == 0
    assert lines[0] == f"browser queue: the step waited 0 s for its turn, as {run.value}"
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
        with _start(
            step, tmp_path, RunClass.PROGRAM, {"BROWSER_WAITS": str(waits)}, subprocess.PIPE
        ) as queued:
            _wait_for(lambda: _sleeps_below(queued.pid, QUEUE_WAIT), "the run's wait")
            asleep_since = time.monotonic()
            _wait_for(lambda: time.monotonic() - asleep_since >= HELD_SECONDS, "the hold to end")
            hold.close()
            log = queued.communicate(timeout=120)[0].splitlines()

    waited = int(
        log[0]
        .removeprefix("browser queue: the step waited ")
        .removesuffix(f" s for its turn, as {RunClass.PROGRAM.value}")
    )
    ran = int(log[2].removeprefix("browser queue: the step ran ").removesuffix(" s in its turn"))
    assert queued.returncode == 0
    assert log[1] == "the step runs"
    assert waited >= HELD_SECONDS
    assert int(waits.read_text(encoding="utf-8")) == waited
    assert ran <= 1


def _turn_step(log: Path) -> str:
    """Give a stand-in step that logs its start and its end, with a line from the test between.

    The step keeps its turn until the test sends that line, as a browser step keeps its turn
    while its browsers run.
    """
    return f'"{BASH}" -c \'echo "start $STEP" >>"{log}"; read -r _; echo "end $STEP" >>"{log}"\''


@needs_flock
@needs_children_list
def test_two_runs_that_start_at_once_take_turns_and_never_overlap(tmp_path: Path) -> None:
    log = tmp_path / "steps.log"
    step = _turn_step(log)

    with ExitStack() as runs:
        started = {
            name: runs.enter_context(_start(step, tmp_path, RunClass.PROGRAM, {"STEP": name}))
            for name in ("first", "second")
        }
        _wait_for(lambda: len(_log_lines(log)) == 1, "the first turn")
        holder = _log_lines(log)[0].split()[1]
        other = "second" if holder == "first" else "first"
        _wait_for(lambda: _sleeps_below(started[other].pid, QUEUE_WAIT), "the other run's wait")
        while_held = _log_lines(log)
        started[holder].communicate("done\n", timeout=120)
        _wait_for(lambda: len(_log_lines(log)) == 3, "the other run's turn")
        started[other].communicate("done\n", timeout=120)

    assert while_held == [f"start {holder}"]
    assert _log_lines(log) == [f"start {holder}", f"end {holder}", f"start {other}", f"end {other}"]
    assert [started[name].returncode for name in (holder, other)] == [0, 0]


@needs_flock
@needs_children_list
def test_a_run_of_the_program_that_waits_beside_an_own_run_takes_the_next_turn_first(
    tmp_path: Path,
) -> None:
    # The test's hold stands for the turn in progress. The own run waits first, and the run of
    # the program starts waiting after it; the program's file stays held while that run waits
    # and while its turn lasts. A failure lets go of the hold before it waits for the runs.
    log = tmp_path / "steps.log"
    step = _turn_step(log)
    program_file = _program_lock(tmp_path)

    with ExitStack() as runs, ExitStack() as hold:
        hold.enter_context(_held_queue(tmp_path))
        own = runs.enter_context(_start(step, tmp_path, RunClass.OWN, FAST_POLL | {"STEP": "own"}))
        _wait_for(lambda: _sleeps_below(own.pid, ("sleep",)), "the own run's wait")
        program = runs.enter_context(
            _start(step, tmp_path, RunClass.PROGRAM, FAST_POLL | {"STEP": "program"})
        )
        _wait_for(lambda: _sleeps_below(program.pid, QUEUE_WAIT), "the program's wait")
        held_while_waiting = not _is_free(program_file)
        hold.close()
        _wait_for(lambda: len(_log_lines(log)) == 1, "the next turn")
        held_in_turn = not _is_free(program_file)
        program.communicate("done\n", timeout=120)
        _wait_for(lambda: len(_log_lines(log)) == 3, "the own run's turn")
        own.communicate("done\n", timeout=120)

    assert _log_lines(log) == ["start program", "end program", "start own", "end own"]
    assert held_while_waiting
    assert held_in_turn
    assert [program.returncode, own.returncode] == [0, 0]


@needs_flock
@needs_children_list
def test_an_own_run_takes_its_turn_once_no_run_of_the_program_waits(tmp_path: Path) -> None:
    # The test waits as a run of the program would, while nothing holds the queue. The own run
    # tries the program's file before the queue, so the queue stays free for that run of the
    # program while the own run sleeps.
    marker = tmp_path / "browsers-started"

    with ExitStack() as hold:
        hold.enter_context(_waiting_program_run(tmp_path))
        with _start(
            f'"{TOUCH}" "{marker}"', tmp_path, RunClass.OWN, FAST_POLL, subprocess.PIPE
        ) as own:
            _wait_for(lambda: _sleeps_below(own.pid, ("sleep",)), "the own run's wait")
            started_while_waiting = marker.exists()
            queue_free_while_waiting = _is_free(_queue_lock(tmp_path))
            hold.close()
            log = own.communicate(timeout=120)[0].splitlines()

    assert not started_while_waiting
    assert queue_free_while_waiting
    assert marker.exists()
    assert own.returncode == 0
    assert log[0].endswith(f" s for its turn, as {RunClass.OWN.value}")


@needs_flock
@needs_children_list
def test_a_turn_in_progress_ends_before_a_waiting_run_of_the_program_starts(
    tmp_path: Path,
) -> None:
    # The run of the program waits for the queue itself, so the own run in its turn let go of
    # the program's file.
    log = tmp_path / "steps.log"
    step = _turn_step(log)

    with ExitStack() as runs:
        own = runs.enter_context(_start(step, tmp_path, RunClass.OWN, FAST_POLL | {"STEP": "own"}))
        _wait_for(lambda: _log_lines(log) == ["start own"], "the own run's turn")
        program = runs.enter_context(
            _start(step, tmp_path, RunClass.PROGRAM, FAST_POLL | {"STEP": "program"})
        )
        _wait_for(lambda: _sleeps_below(program.pid, QUEUE_WAIT), "the program's wait")
        while_own_turn = _log_lines(log)
        own.communicate("done\n", timeout=120)
        _wait_for(lambda: len(_log_lines(log)) == 3, "the program's turn")
        program.communicate("done\n", timeout=120)

    assert while_own_turn == ["start own"]
    assert _log_lines(log) == ["start own", "end own", "start program", "end program"]
    assert [own.returncode, program.returncode] == [0, 0]


@needs_flock
def test_a_run_of_the_program_starts_at_once_while_other_runs_of_the_program_wait(
    tmp_path: Path,
) -> None:
    with _waiting_program_run(tmp_path):
        result = _run(f'"{BASH}" -c "echo started"', tmp_path, SHORT_WAIT, RunClass.PROGRAM)

    assert result.returncode == 0
    assert result.stdout.splitlines()[1] == "started"


def _recording_sleep(folder: Path) -> tuple[str, Path]:
    """Put a sleep first on a PATH that writes down each length and then sleeps it.

    Args:
        folder: The test's own folder, which receives the stand-in and the file of lengths.

    Returns:
        The PATH, and the file where the stand-in writes each length, one per line.
    """
    stand_ins = folder / "bin"
    stand_ins.mkdir()
    lengths = folder / "sleep-lengths"
    stand_in = stand_ins / "sleep"
    stand_in.write_text(
        f'#!{BASH}\necho "$1" >>"{lengths}"\nexec "{SLEEP}" "$@"\n', encoding="utf-8"
    )
    stand_in.chmod(0o755)
    return f"{stand_ins}{os.pathsep}{os.environ['PATH']}", lengths


@needs_flock
@pytest.mark.parametrize(("setting", "interval"), [(None, OWN_POLL_DEFAULT), ("2", "2")])
def test_an_own_run_tries_the_queue_every_five_seconds_unless_the_setting_says_otherwise(
    tmp_path: Path, setting: str | None, interval: str
) -> None:
    # The first sleep comes after the first try, with the whole wait of a minute still left, so
    # its length is the interval.
    queue = tmp_path / "queue"
    path, lengths = _recording_sleep(tmp_path)
    extra = {"PATH": path} | ({} if setting is None else {"BROWSER_POLL_SECONDS": setting})

    with ExitStack() as hold:
        hold.enter_context(_held_queue(queue))
        with _start(f'"{BASH}" -c "exit 0"', queue, RunClass.OWN, extra) as own:
            _wait_for(lambda: bool(_log_lines(lengths)), "the own run's first sleep")
            hold.close()

    assert own.returncode == 0
    assert _log_lines(lengths)[0] == interval


def _queue_try_noting_flock(folder: Path, program_file: Path) -> tuple[str, Path]:
    """Put a flock first on a PATH that notes the program's file at each try of the queue.

    Before it hands a try of the queue, `flock --nonblock 9`, to the real flock, the stand-in
    tries the program's file in shared mode without waiting. That try fails while a run holds
    the file in exclusive mode, so the stand-in writes «held», and «free» otherwise.

    Args:
        folder: The test's own folder, which receives the stand-in and the file of notes.
        program_file: The program's file of the queue that the run uses.

    Returns:
        The PATH, and the file where the stand-in writes one note per try of the queue.
    """
    assert FLOCK is not None
    stand_ins = folder / "bin"
    stand_ins.mkdir()
    notes = folder / "program-file-at-each-try"
    stand_in = stand_ins / "flock"
    stand_in.write_text(
        f"#!{BASH}\n"
        'if [ "$*" = "--nonblock 9" ]; then\n'
        f'  if "{FLOCK}" --nonblock --shared "{program_file}" "{TRUE}"; then\n'
        f'    echo free >>"{notes}"\n'
        "  else\n"
        f'    echo held >>"{notes}"\n'
        "  fi\n"
        "fi\n"
        f'exec "{FLOCK}" "$@"\n',
        encoding="utf-8",
    )
    stand_in.chmod(0o755)
    return f"{stand_ins}{os.pathsep}{os.environ['PATH']}", notes


@needs_flock
def test_an_own_run_holds_the_program_s_file_until_its_try_of_the_queue_ends(
    tmp_path: Path,
) -> None:
    # A run of the program that starts its wait during the own run's try thus waits behind the
    # own run's turn, and never races the own run for a free queue.
    queue = tmp_path / "queue"
    path, notes = _queue_try_noting_flock(tmp_path, _program_lock(queue))

    result = _run(f'"{BASH}" -c "exit 0"', queue, SHORT_WAIT, RunClass.OWN, {"PATH": path})

    assert result.returncode == 0
    assert _log_lines(notes) == ["held"]


_OWN_RUN_OUT = "for 1 s, other runs held {queue} or a run of the program waited for it"


@needs_flock
@pytest.mark.parametrize(
    ("run", "holder", "reason"),
    [
        (RunClass.PROGRAM, _held_queue, "other runs held {queue} for 1 s"),
        (RunClass.OWN, _held_queue, _OWN_RUN_OUT),
        (RunClass.OWN, _waiting_program_run, _OWN_RUN_OUT),
    ],
    ids=["program-run-held-queue", "own-run-held-queue", "own-run-waiting-program-run"],
)
def test_a_wait_that_runs_out_fails_the_step_with_its_own_line_without_running_it(
    tmp_path: Path,
    run: RunClass,
    holder: Callable[[Path], AbstractContextManager[None]],
    reason: str,
) -> None:
    # An own run sleeps five seconds between its tries, yet its last try comes when its wait of
    # one second runs out.
    marker = tmp_path / "browsers-started"
    waits = tmp_path / "window-tests.browser-waits"

    with holder(tmp_path):
        result = _run(
            f'"{TOUCH}" "{marker}"', tmp_path, SHORT_WAIT, run, extra={"BROWSER_WAITS": str(waits)}
        )

    assert result.returncode == 1
    assert not marker.exists()
    assert result.stdout.splitlines() == [
        "the step did not start: " + reason.format(queue=_queue_lock(tmp_path))
    ]
    assert 1 <= int(waits.read_text(encoding="utf-8")) < int(OWN_POLL_DEFAULT)


@needs_flock
def test_a_run_of_the_program_waits_for_the_program_s_file_no_longer_than_its_limit(
    tmp_path: Path,
) -> None:
    # An own run holds the program's file in exclusive mode for the milliseconds of one try of
    # the queue. A hold that outlasts the wait still fails the step, as a held queue does.
    marker = tmp_path / "browsers-started"

    with flock_queues.held_lock(_program_lock(tmp_path)):
        result = _run(f'"{TOUCH}" "{marker}"', tmp_path, SHORT_WAIT, RunClass.PROGRAM)

    assert result.returncode == 1
    assert not marker.exists()
    assert result.stdout.startswith("the step did not start: ")


@needs_flock
def test_an_own_run_sleeps_no_longer_in_all_than_its_wait_allows(tmp_path: Path) -> None:
    # The setting asks for a try every 10 s, longer than the wait of 3 s, so the own run cuts
    # each sleep to the time that its wait has left and fails once that time is spent.
    queue = tmp_path / "queue"
    path, lengths = _recording_sleep(tmp_path)
    waits = tmp_path / "window-tests.browser-waits"
    extra = {"PATH": path, "BROWSER_POLL_SECONDS": "10", "BROWSER_WAITS": str(waits)}

    with _held_queue(queue):
        result = _run(f'"{BASH}" -c "exit 0"', queue, "3", RunClass.OWN, extra)

    slept = [int(length) for length in lengths.read_text(encoding="utf-8").splitlines()]
    assert result.returncode == 1
    assert 0 < sum(slept) <= 3
    assert int(waits.read_text(encoding="utf-8")) >= 3


def _at_fraction(microseconds: int) -> str:
    """Give bash commands that sleep until the wall clock next reaches a fraction of its second.

    bash prints EPOCHREALTIME with six digits after its decimal sign, such as 1797620497.952000,
    so its last six digits give the microseconds since the clock's last tick.

    Args:
        microseconds: The fraction, such as 950000 for 50 ms before a tick.

    Returns:
        The commands, each ended by a semicolon, for the argument `first` of _queued.
    """
    return (
        f"pause=$(( ({microseconds} - 10#${{EPOCHREALTIME: -6}} + 1000000) % 1000000 )); "
        f'"{SLEEP}" "0.$(printf %06d "$pause")"; '
    )


def _slow_flock(folder: Path) -> str:
    """Put a flock first on a PATH that sleeps SLOW_FLOCK_SECONDS and then hands the call on.

    Args:
        folder: The test's own folder, which receives the stand-in.

    Returns:
        The PATH.
    """
    assert FLOCK is not None
    stand_ins = folder / "bin"
    stand_ins.mkdir()
    stand_in = stand_ins / "flock"
    stand_in.write_text(
        f'#!{BASH}\n"{SLEEP}" {SLOW_FLOCK_SECONDS}\nexec "{FLOCK}" "$@"\n', encoding="utf-8"
    )
    stand_in.chmod(0o755)
    return f"{stand_ins}{os.pathsep}{os.environ['PATH']}"


@needs_flock
@pytest.mark.parametrize("run", list(RunClass))
@pytest.mark.parametrize(
    ("moment", "step"),
    [(TICK_IN_THE_WAIT, f'"{TRUE}"'), (TICK_IN_THE_RUN, f'"{SLEEP}" {TICK_STEP_SECONDS}')],
    ids=["tick-in-the-wait", "tick-in-the-run"],
)
def test_a_wait_and_a_run_shorter_than_a_second_log_0_s_when_a_tick_of_the_clock_falls_in_them(
    tmp_path: Path, run: RunClass, moment: int, step: str
) -> None:
    # On 18 December 2026 the queue read bash's SECONDS, which counts whole seconds of the wall
    # clock, so a span of a few milliseconds that a tick split logged 1 s (D-1119).
    waits = tmp_path / "journeys.browser-waits"
    extra = {"PATH": _slow_flock(tmp_path), "BROWSER_WAITS": str(waits)}

    result = _run(step, tmp_path / "queue", SHORT_WAIT, run, extra, first=_at_fraction(moment))

    assert result.stdout.splitlines() == [
        f"browser queue: the step waited 0 s for its turn, as {run.value}",
        "browser queue: the step ran 0 s in its turn",
    ]
    assert waits.read_text(encoding="utf-8") == "0\n"


def _clock_set_at_flock(start: str, end: str) -> str:
    """Give bash commands that set the queue's clock to a reading and move it at the first flock.

    Once unset, EPOCHREALTIME loses its meaning in bash and keeps whatever the test assigns, so
    the queue reads set readings at any moment of the wall clock's second. A function named flock
    runs in place of the program flock: it sets the end, then hands the call on.

    Args:
        start: The reading before the queue's first flock, such as 1797620497.000000.
        end: The reading from the first flock on.

    Returns:
        The commands, each ended by a semicolon, for the argument `first` of _queued.
    """
    return (
        f"unset EPOCHREALTIME; EPOCHREALTIME={start}; "
        f'flock() {{ EPOCHREALTIME={end}; command flock "$@"; }}; '
    )


@needs_flock
@pytest.mark.parametrize(
    ("start", "end", "waited"),
    [
        (CLOCK_START, "1797620497.999999", 0),
        (CLOCK_START, "1797620498.000000", 1),
        ("1797620497,400000", "1797620499,700000", 2),
    ],
    ids=["a-microsecond-short-of-a-second", "a-whole-second", "a-decimal-comma"],
)
def test_the_queue_logs_a_wait_in_whole_seconds_rounded_down_whatever_the_decimal_sign(
    tmp_path: Path, start: str, end: str, waited: int
) -> None:
    # bash writes EPOCHREALTIME with the locale's decimal sign. A queue that kept a comma would
    # hand 1797620499,700000 to bash's arithmetic, whose comma operator keeps only the last
    # number, so every span would log 0 s. The node offers only locales that write a dot, so the
    # test sets the comma itself.
    first = _clock_set_at_flock(start, end)

    result = _run(f'"{TRUE}"', tmp_path, SHORT_WAIT, RunClass.PROGRAM, first=first)

    assert result.stdout.splitlines()[0] == (
        f"browser queue: the step waited {waited} s for its turn, as {RunClass.PROGRAM.value}"
    )


def _clock_moved_by_flock_and_sleep(flock_microseconds: int) -> str:
    """Give bash commands that move the queue's clock only at each flock and each sleep.

    The clock starts at CLOCK_START. Each call of flock moves it by the given microseconds, then
    hands the call on to the program flock. Each sleep moves it by its length in seconds, prints
    that length on the standard error and returns at once. An own run's tries then fall at set
    moments of its wait, however loaded the computer.

    Args:
        flock_microseconds: The time that each call of flock takes on the clock.

    Returns:
        The commands, each ended by a semicolon, for the argument `first` of _queued.
    """
    return (
        f"unset EPOCHREALTIME; EPOCHREALTIME={CLOCK_START}; "
        "_move_clock() { local now=$((${EPOCHREALTIME/./} + $1)) part; "
        "part=$((now % 1000000 + 1000000)); EPOCHREALTIME=$((now / 1000000)).${part:1}; }; "
        f'flock() {{ _move_clock {flock_microseconds}; command flock "$@"; }}; '
        'sleep() { echo "$1" >&2; _move_clock "$(($1 * 1000000))"; }; '
    )


@needs_flock
@pytest.mark.parametrize(
    ("flock_microseconds", "sleeps", "waited"),
    [(200_000, ["1"], 2), (100_000, ["1"], 1), (400_000, [], 1)],
    ids=[
        "first-try-ends-past-half-the-limit",
        "second-try-ends-past-the-limit",
        "first-try-ends-past-the-limit",
    ],
)
def test_an_own_run_tries_the_queue_until_its_whole_limit_has_passed_and_then_gives_up(
    tmp_path: Path, flock_microseconds: int, sleeps: list[str], waited: int
) -> None:
    # A try of a held queue calls flock three times, and the limit is 1 s. At 200 ms a call, the
    # first try ends at 0.6 s, short of the limit, so the run sleeps 1 s and gives up after its
    # second try, at 2.2 s. At 100 ms a call, the second try ends at 1.6 s, past the limit, so the
    # run gives up there, without a sleep of 0 s. At 400 ms a call, the first try alone ends past
    # the limit, at 1.2 s, since the limit counts from the start of the wait.
    queue = tmp_path / "queue"
    waits = tmp_path / "window-tests.browser-waits"
    extra = {"BROWSER_WAITS": str(waits)}
    first = _clock_moved_by_flock_and_sleep(flock_microseconds)

    with _held_queue(queue):
        result = _run(f'"{TRUE}"', queue, SHORT_WAIT, RunClass.OWN, extra, first=first)

    assert result.returncode == 1
    assert result.stderr.split() == sleeps
    assert int(waits.read_text(encoding="utf-8")) == waited


@needs_flock
def test_a_bash_without_epochrealtime_still_ends_an_own_run_s_wait_at_its_limit(
    tmp_path: Path,
) -> None:
    # bash before 5.0 has no EPOCHREALTIME, and any bash drops that variable's meaning once it is
    # unset, so the queue then counts the wait with SECONDS.
    queue = tmp_path / "queue"
    waits = tmp_path / "window-tests.browser-waits"
    extra = {"BROWSER_WAITS": str(waits)}

    with _held_queue(queue):
        result = _run(
            f'"{TRUE}"', queue, SHORT_WAIT, RunClass.OWN, extra, first="unset EPOCHREALTIME; "
        )

    assert result.returncode == 1
    assert 1 <= int(waits.read_text(encoding="utf-8")) < int(OWN_POLL_DEFAULT)


@needs_flock
@pytest.mark.parametrize("run", list(RunClass))
def test_a_process_that_the_step_leaves_behind_keeps_neither_lock_file(
    tmp_path: Path, run: RunClass
) -> None:
    # The step starts a process in the background and ends, as a browser that outlives its
    # tests would. The step prints the process's id, so the test can end it, and the process
    # writes nowhere, so the run's output ends with the step.
    leave_one = f'"{BASH}" -c \'"{SLEEP}" 300 >/dev/null 2>&1 & echo "left $!"\''
    result = _run(leave_one, tmp_path, SHORT_WAIT, run)
    left = [int(line.split()[1]) for line in result.stdout.splitlines() if line.startswith("left")]

    try:
        free = [_is_free(_queue_lock(tmp_path)), _is_free(_program_lock(tmp_path))]
    finally:
        for pid in left:
            os.kill(pid, signal.SIGTERM)

    assert result.returncode == 0
    assert len(left) == 1
    assert free == [True, True]


@needs_flock
@pytest.mark.parametrize(
    ("setting", "wait"), [(None, "3600"), ("45", "45")], ids=["unset", "set-to-45"]
)
def test_flock_waits_as_long_as_the_setting_says_and_an_hour_when_it_is_unset(
    tmp_path: Path, setting: str | None, wait: str
) -> None:
    # The run still takes the queue's lock, through the real flock behind the stand-in, which
    # keeps the arguments of the run's last flock, the wait for the queue.
    assert FLOCK is not None
    path, arguments = flock_queues.recording_flock(tmp_path, FLOCK)

    result = _run(
        f'"{BASH}" -c "exit 0"', tmp_path / "queue", setting, RunClass.PROGRAM, {"PATH": path}
    )

    assert result.returncode == 0
    assert arguments.read_text(encoding="utf-8").splitlines() == ["--wait", wait, "9"]


@needs_flock
@pytest.mark.parametrize("run", list(RunClass))
def test_a_queue_without_its_folder_runs_the_step_at_once_and_returns_its_status(
    tmp_path: Path, run: RunClass
) -> None:
    # The folder of the lasting caches would lie below a regular file, so mkdir cannot make it.
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("", encoding="utf-8")

    result = _run(f'"{BASH}" -c "echo started; exit 4"', blocker / "caches", SHORT_WAIT, run)

    assert result.stdout.splitlines() == [
        "the browser queue has no folder, so the step starts its browsers at once",
        "started",
    ]
    assert result.returncode == 4


@pytest.mark.parametrize("run", list(RunClass))
def test_without_flock_the_step_runs_at_once_and_the_run_returns_its_status(
    tmp_path: Path, run: RunClass
) -> None:
    # Another run holds the queue, and the step still starts at once, since without flock the
    # queue cannot see that run.
    path = flock_queues.path_without_flock(tmp_path)
    with _held_queue(tmp_path):
        result = _run(
            f'"{BASH}" -c "echo started; exit 3"', tmp_path, SHORT_WAIT, run, {"PATH": path}
        )

    assert result.stdout.splitlines() == [
        "flock is missing, so the step starts its browsers without waiting for a turn",
        "started",
    ]
    assert result.returncode == 3


@needs_flock
def test_a_step_with_cores_of_its_own_starts_while_another_run_holds_the_queue(
    tmp_path: Path,
) -> None:
    step, mark = f'"{BASH}" -c "echo started; exit 3"', "STEP_HAS_OWN_CORES=yes; "

    with _held_queue(tmp_path):
        result = _run(step, tmp_path, SHORT_WAIT, RunClass.PROGRAM, first=mark)

    assert result.stdout.splitlines() == [
        "the step has cores of its own, so it starts its browsers without waiting for a turn",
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
        env=_environment(tmp_path / "queue", LONG_WAIT, RunClass.PROGRAM),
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
