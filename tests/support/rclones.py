"""The rclones of a test: an address that never changes, and the handle of each one that starts.

Several sessions run rclone on one computer, so a test ends an rclone only through the handle of
the process that the test itself started, and never by its name (D-1119).
"""

import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import pytest
import requests

from pacha.synchronisation.adapters import rclone_process
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RunningRclone
from pacha.synchronisation.adapters.rclone_process import RcloneAddress

_INVENTED: Final = "an-invented-password"


def listening_at(url: str, password: str = _INVENTED) -> RunningRclone:
    """Give an rclone that always listens at one address, for a control that a test builds.

    Args:
        url: The address, ending in «/».
        password: The password that the control sends.

    Returns:
        What ``RcloneControl`` asks at each call.
    """
    address = RcloneAddress(url, password)
    return lambda: address


def rclone_on_path() -> Path:
    """Give the real rclone of this computer.

    Raises:
        AssertionError: When the PATH holds none.
    """
    program = shutil.which("rclone")
    assert program is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    return Path(program)


@dataclass
class StartedRclones:
    """Every rclone that PACHA started during a test, in order.

    Attributes:
        processes: The handle of each process.
        tries: How many starts PACHA tried, those that the system refused included.
    """

    processes: list[subprocess.Popen[str]] = field(default_factory=list)
    tries: int = 0

    def end_last(self) -> None:
        """End the rclone that started last, as a crash does, and wait until it is gone."""
        self.processes[-1].kill()
        self.processes[-1].wait()

    def running(self) -> list[int]:
        """Give the process identifier of each rclone that still runs."""
        return [process.pid for process in self.processes if process.poll() is None]


def note_rclones(monkeypatch: pytest.MonkeyPatch) -> StartedRclones:
    """Note each rclone that PACHA starts from now on, until the test ends.

    Args:
        monkeypatch: The test's own, which takes the note away again.

    Returns:
        The rclones, which grow with each start.
    """
    started = StartedRclones()

    def start(arguments: list[str], **options: Any) -> subprocess.Popen[str]:  # noqa: ANN401  # The options of Popen.
        started.tries += 1
        # pylint: disable-next=consider-using-with  # The daemon ends the process that it asked for.
        process = subprocess.Popen(arguments, **options)  # noqa: S603  # The daemon's own command.
        started.processes.append(process)
        return process

    monkeypatch.setattr(rclone_process, "Popen", start)
    return started


class EndingSession(requests.Session):
    """The HTTP session of a control, which ends rclone in the middle of one chosen call.

    A control asks where rclone listens before it sends a request. The session ends rclone between
    the two, so the request meets a closed port, as it does when rclone crashes.
    """

    def __init__(self, started: StartedRclones) -> None:
        """Keep the handles of the rclones; no request ends one until ``end_at`` names it."""
        super().__init__()
        self._started = started
        self._part: str | None = None

    def end_at(self, part: str) -> None:
        """Choose the request that rclone does not survive.

        Args:
            part: A part of the request's address or of its parameters, such as a file's path. The
                next request that holds the part ends rclone, and the later ones pass.
        """
        self._part = part

    def request(
        self,
        method: str | bytes,
        url: str | bytes,
        *args: Any,  # noqa: ANN401  # The options of requests.
        **options: Any,  # noqa: ANN401  # The options of requests.
    ) -> requests.Response:
        """Send a request, after ending rclone when the test chose this one."""
        if self._part is not None and self._part in f"{url!r} {options.get('json')}":
            self._part = None
            self._started.end_last()
        return super().request(method, url, *args, **options)


@contextmanager
def rclone_that_ends(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[RcloneControl, EndingSession]]:
    """Run the real rclone, which a test ends in the middle of a call.

    Args:
        folder: The folder of rclone's configuration file.
        monkeypatch: The test's own, which notes each rclone that PACHA starts.

    Yields:
        The control of the daemon, which starts rclone again, and the session that ends it.
    """
    session = EndingSession(note_rclones(monkeypatch))
    daemon = RcloneDaemon(rclone_on_path(), folder / "rclone.conf")
    with session, daemon:
        yield RcloneControl(daemon.ensure_running, session), session
