"""The daemon starts rclone again once it has ended, and never after PACHA quits (D-1114).

rclone may crash, and an antivirus may hold its program for a while, although PACHA stays open for
days (D-1060). Each test runs the real rclone over a folder of its own, or a program that stays
silent where a start must last. A test ends an rclone through the handle of the process that it
started, because other sessions run rclone on the same computer (D-1119).
"""

import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final

import pytest

from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.rclones import StartedRclones, note_rclones, rclone_on_path

_CALLERS: Final = 8
# Only a fault takes this long, since each wait ends at an event of another thread or process.
_PATIENCE: Final = 60.0
_LONGER_THAN_THE_TEST: Final = 120.0


@pytest.fixture
def rclones(monkeypatch: pytest.MonkeyPatch) -> StartedRclones:
    return note_rclones(monkeypatch)


def _daemon(folder: Path, program: Path | None = None, start_timeout: float = 30.0) -> RcloneDaemon:
    chosen = rclone_on_path() if program is None else program
    return RcloneDaemon(chosen, folder / "rclone.conf", start_timeout=start_timeout)


def _wait_until(reached: Callable[[], bool], failure: str) -> None:
    deadline = time.monotonic() + _PATIENCE
    while not reached():
        assert time.monotonic() < deadline, failure
        time.sleep(0.01)


def _silent(folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give a program that runs on and never listens."""
    # Python runs the folder's file «rcd», since the daemon's first argument names it.
    (folder / "rcd").write_text("import time\ntime.sleep(120)\n", encoding="utf-8")
    monkeypatch.chdir(folder)
    return Path(sys.executable)


@pytest.mark.parametrize(
    "control_of",
    [lambda control: control, lambda control: control.giving_up_after(_PATIENCE)],
    ids=["the exchange's control", "the control of a person who waits"],
)
def test_the_next_call_reaches_a_new_rclone_with_a_password_of_its_own(
    tmp_path: Path,
    rclones: StartedRclones,
    control_of: Callable[[RcloneControl], RcloneControl],
) -> None:
    daemon = _daemon(tmp_path)
    with daemon as control:
        store = RcloneStore(control_of(control), str(tmp_path / "store"))
        store.write_file("shared/a.jsonl", b"one")
        first = daemon.ensure_running()
        rclones.end_last()

        read = store.read_file("shared/a.jsonl")
        second = daemon.ensure_running()

    assert read == b"one"
    assert first.password != second.password
    assert len(rclones.processes) == 2


def test_threads_that_call_at_once_after_the_end_share_one_new_rclone(
    tmp_path: Path, rclones: StartedRclones
) -> None:
    with _daemon(tmp_path) as control, ThreadPoolExecutor(_CALLERS) as callers:
        rclones.end_last()
        together = threading.Barrier(_CALLERS)

        def version(_: int) -> object:
            together.wait(_PATIENCE)
            return control.call("core/version", {})["version"]

        versions = list(callers.map(version, range(_CALLERS)))

    assert len(versions) == _CALLERS
    assert len(rclones.processes) == 2


def test_a_program_that_was_missing_starts_at_the_first_call_after_it_is_back(
    tmp_path: Path, rclones: StartedRclones
) -> None:
    program = tmp_path / "bundled-rclone"
    daemon = _daemon(tmp_path, program)
    with pytest.raises(CloudStoreUnreachableError, match="the system did not run rclone"):
        daemon.control.call("core/version", {})
    tries = rclones.tries
    program.symlink_to(rclone_on_path())

    with daemon as control:
        version = control.call("core/version", {})

    assert tries == 1
    assert "version" in version
    assert len(rclones.processes) == 1


def test_the_core_waits_for_an_ended_rclone_before_the_next_call(
    tmp_path: Path, rclones: StartedRclones
) -> None:
    with _daemon(tmp_path):
        (process,) = rclones.processes
        process.kill()

        # Only the thread that waited for the process sets its return code, and the test never
        # waits for it. Without that wait, Linux keeps the process as a zombie.
        _wait_until(lambda: process.returncode is not None, "nobody waited for the ended rclone")


def test_a_log_line_in_another_encoding_leaves_rclone_running_and_waited_for(
    tmp_path: Path, rclones: StartedRclones, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = (
        "import sys",
        r"sys.stderr.buffer.write(b'NOTICE: \xff\xfe\n')",
        "print('Serving remote control on http://127.0.0.1:9/', file=sys.stderr)",
    )
    (tmp_path / "rcd").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    address = _daemon(tmp_path, Path(sys.executable)).ensure_running()

    assert address.url == "http://127.0.0.1:9/"
    (process,) = rclones.processes
    _wait_until(lambda: process.returncode == 0, "nobody waited for the ended program")


def test_an_rclone_that_listens_serves_the_last_calls_and_starts_no_more_once_it_ended(
    tmp_path: Path, rclones: StartedRclones
) -> None:
    daemon = _daemon(tmp_path)
    with daemon as control:
        daemon.start_no_more()
        last = control.call("core/version", {})
        rclones.end_last()

        with pytest.raises(CloudStoreUnreachableError, match="PACHA quits"):
            control.call("core/version", {})

    assert "version" in last
    assert rclones.tries == 1


def test_the_end_of_the_block_lets_rclone_quit_by_itself(
    tmp_path: Path, rclones: StartedRclones
) -> None:
    with _daemon(tmp_path):
        pass

    # rclone closes what it has open before it quits, while the system's kill gives a code below 0.
    assert [process.returncode for process in rclones.processes] == [0]


def test_a_call_after_the_block_starts_no_rclone(tmp_path: Path, rclones: StartedRclones) -> None:
    with _daemon(tmp_path) as control:
        pass

    with pytest.raises(CloudStoreUnreachableError, match="PACHA quits"):
        control.call("core/version", {})

    assert rclones.tries == 1
    assert rclones.running() == []


def test_a_quit_ends_an_rclone_that_still_starts_and_frees_the_call_that_waits(
    tmp_path: Path, rclones: StartedRclones, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = _silent(tmp_path, monkeypatch)
    daemon = _daemon(tmp_path, program, start_timeout=_LONGER_THAN_THE_TEST)
    with ThreadPoolExecutor(1) as caller:
        waiting = caller.submit(daemon.control.call, "core/version", {})
        _wait_until(lambda: bool(rclones.running()), "the call started no rclone")

        daemon.start_no_more()

        with pytest.raises(CloudStoreUnreachableError, match="before it listened"):
            waiting.result(_PATIENCE)

    assert rclones.running() == []
