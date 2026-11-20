"""Start the models worker: ``python -m pacha_worker``, with the pipes of the core as its streams.

The core starts this process when a job arrives and closes its standard input when none waits,
which ends the process (S9 of D-1061). The exit code is 0 after a clean end and 2 when the core
sent a line that is no message, whose reason goes to the standard error.
"""

import os
import sys
from collections.abc import Mapping
from typing import BinaryIO, Final

from pacha.models.worker_messages import JobKind
from pacha_worker.pipe import PipeError, serve
from pacha_worker.runners import runners
from pacha_worker.scheduler import Runner, Scheduler

_BROKEN_PIPE: Final = 2
_STANDARD_ERROR: Final = 2
"""The file descriptor of the process's standard error."""


def main(table: Mapping[JobKind, Runner] | None = None) -> int:
    """Serve the core's jobs over the standard streams until the core closes the pipe.

    Args:
        table: The runner of each kind of job; this worker's own runners when none is given,
            which only a test replaces.

    Returns:
        The exit code: 0 after a clean end, 2 after a line that is no message.
    """
    with pipe_to_core() as pipe:
        try:
            serve(sys.stdin.buffer, pipe, Scheduler(runners() if table is None else table))
        except PipeError as error:
            sys.stderr.write(f"{error}\n")
            return _BROKEN_PIPE
    return 0


def pipe_to_core() -> BinaryIO:
    """Keep the pipe to the core for the worker's messages alone.

    A library may print to the standard output, as PyTorch's exporter prints its progress, and a
    stray line there would break the pipe (D-1050). The worker therefore writes its messages to a
    copy of the standard output and points the standard output at the standard error, where such
    lines do no harm.

    Returns:
        The pipe to the core, which the caller closes.
    """
    sys.stdout.flush()
    output = sys.stdout.fileno()
    pipe = os.fdopen(os.dup(output), "wb")
    os.dup2(_STANDARD_ERROR, output)
    return pipe


if __name__ == "__main__":
    sys.exit(main())
