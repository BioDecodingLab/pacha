"""Start the models worker: ``python -m pacha_worker``, with the pipes of the core as its streams.

The core starts this process when a job arrives and closes its standard input when none waits,
which ends the process (S9 of D-1061). The exit code is 0 after a clean end and 2 when the core
sent a line that is no message, whose reason goes to the standard error.
"""

import sys
from typing import Final

from pacha_worker.pipe import PipeError, serve
from pacha_worker.runners import runners
from pacha_worker.scheduler import Scheduler

_BROKEN_PIPE: Final = 2


def main() -> int:
    """Serve the core's jobs over the standard streams until the core closes the pipe.

    Returns:
        The exit code: 0 after a clean end, 2 after a line that is no message.
    """
    try:
        serve(sys.stdin.buffer, sys.stdout.buffer, Scheduler(runners()))
    except PipeError as error:
        sys.stderr.write(f"{error}\n")
        return _BROKEN_PIPE
    return 0


if __name__ == "__main__":
    sys.exit(main())
