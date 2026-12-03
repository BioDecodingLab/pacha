"""Stop a check run with a signal and find no check left behind (D-1119).

On 17 November 2026 a «pkill -f scripts/check.sh» from another shell killed main's check
script and its subshells at once. The log stayed empty, and the check «pre-commit» ran on
alone without its parent. Each test here runs a small run of its own that sources
scripts/lib/stop.sh, as scripts/check.sh does, and starts one check: a subshell that waits on
a `sleep`. The node runs check.sh on Linux, so the tests skip where `ps` is missing.
"""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

# The node runs check.sh on Linux, and Windows's signal module lacks SIGHUP and SIGKILL
# (D-1119). mypy, which checks the code as Windows too, follows only a test of sys.platform, so
# this assertion tells it the module's systems. conftest.py keeps pytest on Windows from
# importing the module.
assert sys.platform != "win32"

REPOSITORY = Path(__file__).resolve().parents[3]
STOP_LIBRARY = REPOSITORY / "scripts" / "lib" / "stop.sh"
BASH = shutil.which("bash") or "bash"
PS = shutil.which("ps") or "ps"
# The run's check is a subshell that records its own id and then waits on a sleep, the
# check's command, as a check of scripts/check.sh waits on its tool. The subshell reads its id
# as the parent of a child sh, because macOS's bash 3.2 has no BASHPID.
RUN_SCRIPT = """set -uo pipefail
. "$1"
stop_on_signal
( sh -c 'echo "$PPID"' >"$2/check.pid"; sleep 300 & echo "$!" >"$2/command.pid"; wait ) &
wait
echo "the run ended without a signal"
"""
# Bash cannot trap a signal that was ignored when it started, and a pytest session started in
# the background of a non-interactive shell hands its children INT ignored, as nohup does HUP.
# This small program puts INT, TERM and HUP back to their defaults and then becomes the run's
# bash, so each test gives the same verdict wherever pytest runs (D-1119).
DEFAULT_SIGNALS = (
    "import os, signal, sys\n"
    "for stop in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):\n"
    "    signal.signal(stop, signal.SIG_DFL)\n"
    "os.execv(sys.argv[1], sys.argv[1:])\n"
)
# Each wait below polls a condition and gives up after this many seconds (D-1119).
DEADLINE_SECONDS = 20.0

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("ps") is None,
    reason="the node runs scripts/check.sh on Linux, where ps exists",
)


@dataclass(frozen=True)
class Run:
    """A started run and the processes of its one check.

    Attributes:
        process: The bash process that runs the run's script.
        check: The id of the subshell that runs the check.
        command: The id of the check's command, the sleep.
        log: The file that holds the run's output.
    """

    process: subprocess.Popen[bytes]
    check: int
    command: int
    log: Path


def _read_id(file: Path) -> int | None:
    """Give the process id that the run wrote into the file, or None while the file lacks it."""
    if file.exists() and (text := file.read_text(encoding="utf-8").strip()):
        return int(text)
    return None


def _wait_for_id(file: Path) -> int:
    """Give the process id that the run writes into the file, once the file holds it."""
    limit = time.monotonic() + DEADLINE_SECONDS
    while (process_id := _read_id(file)) is None:
        if time.monotonic() > limit:
            pytest.fail(f"the run wrote no process id into {file.name}")
        time.sleep(0.02)
    return process_id


def _is_running(process_id: int) -> bool:
    """Tell whether the process runs, since a stopped child that no parent reaped stays a zombie."""
    state = subprocess.run(  # noqa: S603 -- the test reads the state of its own run's process.
        [PS, "-o", "stat=", "-p", str(process_id)], capture_output=True, text=True, check=False
    ).stdout.strip()
    return state != "" and not state.startswith("Z")


def _wait_until_stopped(process_id: int) -> bool:
    """Tell whether the process stops before the deadline."""
    limit = time.monotonic() + DEADLINE_SECONDS
    while time.monotonic() < limit:
        if not _is_running(process_id):
            return True
        time.sleep(0.02)
    return False


def _start(folder: Path, *, leads_its_group: bool) -> Iterator[Run]:
    """Start a run in the folder, hand it to the test, then stop whatever the test left running.

    Args:
        folder: The test's own folder, which receives the script, the ids and the log.
        leads_its_group: True to start the run in a process group of its own, as the program
            on the node starts scripts/check.sh.

    Yields:
        The started run, once its check's command runs.
    """
    script = folder / "run.sh"
    script.write_text(RUN_SCRIPT, encoding="utf-8")
    log = folder / "run.log"
    # The log is a file, because a command that outlives its run would hold a pipe open.
    with (
        log.open("wb") as output,
        subprocess.Popen(  # noqa: S603 -- the test runs its own script with bash.
            [
                sys.executable,
                "-c",
                DEFAULT_SIGNALS,
                BASH,
                str(script),
                str(STOP_LIBRARY),
                str(folder),
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=leads_its_group,
        ) as process,
    ):
        try:
            yield Run(
                process=process,
                check=_wait_for_id(folder / "check.pid"),
                command=_wait_for_id(folder / "command.pid"),
                log=log,
            )
        finally:
            # A failed test may leave the sleep running for minutes, and leaving the with
            # block waits for the run, so whatever still runs stops here first. A process may
            # end between the check and the kill, so a missing one is no fault.
            for name in ("command.pid", "check.pid"):
                if (process_id := _read_id(folder / name)) is not None and _is_running(process_id):
                    with contextlib.suppress(ProcessLookupError):
                        os.kill(process_id, signal.SIGKILL)
            if process.poll() is None:
                process.kill()


@pytest.fixture
def group_run(tmp_path: Path) -> Iterator[Run]:
    yield from _start(tmp_path, leads_its_group=True)


@pytest.fixture
def shell_run(tmp_path: Path) -> Iterator[Run]:
    yield from _start(tmp_path, leads_its_group=False)


def test_a_pkill_of_the_run_and_its_check_leaves_no_command_running(group_run: Run) -> None:
    # pkill -f scripts/check.sh matches the script and its subshells, never the tools they run.
    # The run's trap may stop and reap the subshell before the second kill, which then finds
    # no process, as a pkill finds a process that ended after its scan.
    for process_id in (group_run.process.pid, group_run.check):
        with contextlib.suppress(ProcessLookupError):
            os.kill(process_id, signal.SIGTERM)

    status = group_run.process.wait(timeout=DEADLINE_SECONDS)

    assert status == 128 + signal.SIGTERM
    assert _wait_until_stopped(group_run.command)


@pytest.mark.parametrize(
    "stop_signal", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP], ids=lambda stop: stop.name
)
def test_a_signal_to_the_run_alone_stops_its_check_and_names_the_signal(
    shell_run: Run, stop_signal: signal.Signals
) -> None:
    os.kill(shell_run.process.pid, stop_signal)

    status = shell_run.process.wait(timeout=DEADLINE_SECONDS)

    assert status == 128 + stop_signal
    assert shell_run.log.read_text(encoding="utf-8") == (
        f"check.sh stopped on {stop_signal.name} before its checks ended, "
        "so this run gives no verdict.\n"
    )
    assert _wait_until_stopped(shell_run.check)
    assert _wait_until_stopped(shell_run.command)
