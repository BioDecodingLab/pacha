"""The outside services that a test hands ``serve``, and a core that ``serve`` runs on a thread.

The pull-request checks reach no network (D-1119), so a test gives the running core its own
drive, notary and time source, or none of them.
"""

import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TextIO

from pacha.local_api import __main__ as start
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.outside import OutsideServices
from pacha.synchronisation.adapters.clock import TimeSources
from tests.support.network_drive import FakeNetworkDrives

NO_OUTSIDE: Final = OutsideServices(
    rclone=None, notaries=(), time=TimeSources(()), drives=FakeNetworkDrives()
)
"""Services that reach nothing: no rclone, no notary, no source of the time and no drive."""

STOP_SECONDS: Final = 60
"""How long a test waits for the core to stop after its input closes; rclone's quit is slow."""


@dataclass(frozen=True)
class ServedCore:
    """A core that ``serve`` runs on a thread, and the address where it answers.

    Attributes:
        origin: The core's address, such as «http://127.0.0.1:50123».
        thread: The thread that runs ``serve``.
        window: The core's input, whose end tells the core to stop.
    """

    origin: str
    thread: threading.Thread
    window: TextIO

    def stop(self) -> None:
        """Close the core's input as the window does when PACHA quits, and wait for its end.

        Raises:
            AssertionError: When the core keeps running.
        """
        if not self.window.closed:
            self.window.close()
            self.thread.join(timeout=STOP_SECONDS)
        assert not self.thread.is_alive(), "the core kept running after its input closed"


@contextmanager
def served_core(key: str, folder: Path, outside: OutsideServices) -> Iterator[ServedCore]:
    """Run ``serve`` on a thread, as ``python -m pacha.local_api`` runs it, until the block ends.

    Args:
        key: The launch key.
        folder: The core's data folder.
        outside: The services outside PACHA that the core reaches.

    Yields:
        The running core.
    """
    core_in, window = _pipe()
    port_in, port_out = _pipe()

    def run() -> None:
        # Closing the port's pipe ends the read below even when the start fails before it.
        with port_out, core_in:
            start.serve(LaunchKey(key), folder, port_out, core_in, outside)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        with port_in:
            printed = port_in.readline()
        assert printed, "the core ended before it reported its port"
        yield ServedCore(f"http://127.0.0.1:{json.loads(printed)['port']}", thread, window)
    finally:
        # A start that fails before it prints its port still leaves a thread and a pipe to end.
        ServedCore("", thread, window).stop()


def _pipe() -> tuple[TextIO, TextIO]:
    reading, writing = os.pipe()
    return os.fdopen(reading, encoding="utf-8"), os.fdopen(writing, "w", encoding="utf-8")
