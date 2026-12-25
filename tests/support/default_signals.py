"""Start a test's script with the stop signals that a terminal would leave it.

Bash cannot trap a signal that was ignored when it started. A pytest session started in the
background of a non-interactive shell hands its children INT ignored, as nohup does HUP. A test
that stops a script with a signal would then depend on how pytest itself was started (D-1119).
"""

import sys
from collections.abc import Sequence
from typing import Final

_PROGRAM: Final = (
    "import os, signal, sys\n"
    "for stop in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):\n"
    "    signal.signal(stop, signal.SIG_DFL)\n"
    "os.execv(sys.argv[1], sys.argv[1:])\n"
)


def with_default_signals(command: Sequence[str]) -> list[str]:
    """Give a command that puts INT, TERM and HUP back to their defaults and becomes the given one.

    Args:
        command: The program, by its path, and its arguments.

    Returns:
        The command to start. The given program keeps its process id, so a signal reaches it.
    """
    return [sys.executable, "-c", _PROGRAM, *command]
