"""Run the queue of scripts/lib/advisories.sh with a real flock and a lock of the test's own.

cargo-deny waits only 60 s for the lock of its advisory database, which every check run on the
node shares, and three check runs failed that way within three minutes on 27 November 2026
(D-1119). The queue makes each run wait its turn on a lock of its own before cargo-deny starts.
These tests stand in an invented command for cargo-deny and a temporary folder for CARGO_HOME.
The queue's lock is held either by the test itself or by a first queued run.
"""

import fcntl
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[3]
LIBRARY = REPOSITORY / "scripts" / "lib" / "advisories.sh"
BASH = shutil.which("bash") or "bash"
FLOCK = shutil.which("flock")
TOUCH = shutil.which("touch") or "touch"
# A wait of one second lets a held queue fail the run at once; a minute leaves a run that
# waits for a holder's release far more time than it needs.
SHORT_WAIT = "1"
LONG_WAIT = "60"
# Linux lists every lock in this table, and a request that waits for a held lock carries «->».
LOCK_TABLE = Path("/proc/locks")
# bash reaches flock within milliseconds. The deadline ends only a test whose run neither waits
# nor ends, so it can match the run's own wait and leave a loaded node all the time it needs.
BLOCK_DEADLINE_SECONDS = float(LONG_WAIT)
# /proc/locks offers no event to wait on, so the test reads it again every 10 ms.
LOCK_TABLE_POLL_SECONDS = 0.01

# The program runs scripts/check.sh and scripts/nightly.sh only on the node, which runs Linux,
# and Windows lacks fcntl's locks and os.major (D-1119). mypy, which checks the code as Windows
# too, follows only a test of sys.platform, so this assertion tells it the module's systems.
# conftest.py keeps pytest on Windows from importing the module.
assert sys.platform != "win32"

needs_flock = pytest.mark.skipif(FLOCK is None, reason="flock is not on the PATH of this computer")
needs_lock_table = pytest.mark.skipif(
    not LOCK_TABLE.exists(), reason="this computer lists no locks in /proc/locks"
)


def _queue_lock(cargo_home: Path) -> Path:
    return cargo_home / "advisory-dbs" / "pacha-queue.lock"


@contextmanager
def _held_queue(cargo_home: Path) -> Iterator[None]:
    """Hold the queue's lock, as another check run of the node would, until the block ends."""
    lock = _queue_lock(cargo_home)
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _waits_for(lock: Path) -> bool:
    """Tell whether a process waits for the lock, as /proc/locks shows it.

    Args:
        lock: The lock file.

    Returns:
        True when a line of the table marks a waiting request with «->» and names the lock
        file's device and inode, such as `5: -> FLOCK ADVISORY WRITE 267 09:00:12063172 0 EOF`.
    """
    status = lock.stat()
    file_id = f"{os.major(status.st_dev):02x}:{os.minor(status.st_dev):02x}:{status.st_ino}"
    entries = (line.split() for line in LOCK_TABLE.read_text(encoding="ascii").splitlines())
    return any("->" in fields and file_id in fields for fields in entries)


def _wait_until_blocked(lock: Path, run: subprocess.Popen[bytes]) -> None:
    """Return once the run waits for the lock, and fail the test if it ends or never waits."""
    limit = time.monotonic() + BLOCK_DEADLINE_SECONDS
    while not _waits_for(lock):
        if run.poll() is not None:
            pytest.fail(f"the queued run ended with status {run.returncode} instead of waiting")
        if time.monotonic() > limit:
            pytest.fail(f"the queued run did not wait for {lock.name}")
        time.sleep(LOCK_TABLE_POLL_SECONDS)


def _queued(command: str) -> list[str]:
    """Give the bash command line that runs a command through the queue."""
    return [BASH, "-c", f'. "{LIBRARY}" && in_advisory_queue {command}']


def _environment(cargo_home: Path, wait: str | None, path: str | None = None) -> dict[str, str]:
    """Give the run's environment, without ADVISORY_QUEUE_SECONDS when the wait is None."""
    environment = {
        name: value for name, value in os.environ.items() if name != "ADVISORY_QUEUE_SECONDS"
    }
    environment["CARGO_HOME"] = str(cargo_home)
    if wait is not None:
        environment["ADVISORY_QUEUE_SECONDS"] = wait
    if path is not None:
        environment["PATH"] = path
    return environment


def _run(
    command: str, cargo_home: Path, wait: str | None, path: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(command),
        env=_environment(cargo_home, wait, path),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


@needs_flock
def test_a_free_queue_runs_the_command_and_returns_its_status(tmp_path: Path) -> None:
    result = _run(f'"{BASH}" -c "exit 3"', tmp_path, SHORT_WAIT)

    assert result.returncode == 3
    assert _queue_lock(tmp_path).is_file()


@needs_flock
def test_a_queue_held_past_the_wait_fails_the_run_without_running_the_command(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "cargo-deny-ran"

    with _held_queue(tmp_path):
        result = _run(f'"{TOUCH}" "{marker}"', tmp_path, SHORT_WAIT)

    assert result.returncode == 1
    assert not marker.exists()
    assert f"held {_queue_lock(tmp_path)} for 1 s" in result.stdout


@needs_flock
@needs_lock_table
def test_a_waiting_run_starts_once_the_holder_releases_the_queue(tmp_path: Path) -> None:
    marker = tmp_path / "cargo-deny-ran"

    with ExitStack() as holder:
        holder.enter_context(_held_queue(tmp_path))
        with subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
            _queued(f'"{TOUCH}" "{marker}"'),
            env=_environment(tmp_path, LONG_WAIT),
            stdout=subprocess.DEVNULL,
        ) as waiting:
            _wait_until_blocked(_queue_lock(tmp_path), waiting)
            ran_while_held = marker.exists()
            # The holder lets go of the queue, as another check run does when its cargo-deny ends.
            holder.close()
            status = waiting.wait(timeout=120)

    assert not ran_while_held
    assert status == 0
    assert marker.is_file()


@needs_flock
def test_a_run_that_finds_another_run_in_the_queue_does_not_start_beside_it(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "second-cargo-deny-ran"
    # The first run's command says that it runs, which it does only while it holds the queue,
    # and then waits for a line from the test, as a slow cargo-deny keeps the queue.
    holding_command = f'"{BASH}" -c "echo holding; read -r _"'

    with subprocess.Popen(  # noqa: S603 -- the test runs bash on the repository's own library.
        _queued(holding_command),
        env=_environment(tmp_path, LONG_WAIT),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as first:
        # Popen opens a pipe for each stream that the call asks for, so stdout is never None here.
        assert first.stdout is not None
        first_says = first.stdout.readline()
        second = _run(f'"{TOUCH}" "{marker}"', tmp_path, SHORT_WAIT)
        first.communicate("done\n", timeout=120)

    assert first_says == "holding\n"
    assert second.returncode == 1
    assert not marker.exists()
    assert first.returncode == 0


@needs_flock
@pytest.mark.parametrize(
    ("setting", "wait"), [(None, "1800"), ("45", "45")], ids=["unset", "set-to-45"]
)
def test_flock_waits_as_long_as_the_setting_says_and_30_minutes_when_it_is_unset(
    tmp_path: Path, setting: str | None, wait: str
) -> None:
    # A stand-in flock, first on the PATH, writes down its arguments and hands the call to the
    # real flock, so the run still takes the queue's lock.
    stand_ins = tmp_path / "bin"
    stand_ins.mkdir()
    arguments = tmp_path / "flock-arguments"
    stand_in = stand_ins / "flock"
    stand_in.write_text(
        f'#!{BASH}\nprintf "%s\\n" "$@" >"{arguments}"\nexec "{FLOCK}" "$@"\n', encoding="utf-8"
    )
    stand_in.chmod(0o755)
    path = f"{stand_ins}{os.pathsep}{os.environ['PATH']}"

    result = _run(f'"{BASH}" -c "exit 0"', tmp_path, setting, path=path)

    assert result.returncode == 0
    assert arguments.read_text(encoding="utf-8").splitlines() == ["--wait", wait, "9"]


def test_without_flock_the_command_runs_at_once_and_the_run_returns_its_status(
    tmp_path: Path,
) -> None:
    # The PATH holds only touch, as a computer without flock, such as a Mac, would offer.
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "touch").symlink_to(TOUCH)
    marker = tmp_path / "cargo-deny-ran"

    with _held_queue(tmp_path):
        result = _run(
            f'"{BASH}" -c \'touch "{marker}"; exit 3\'', tmp_path, SHORT_WAIT, path=str(tools)
        )

    assert result.returncode == 3
    assert marker.is_file()
