"""Start the core: python -m pacha.local_api, as the window does at each launch (S9 of D-1061).

The window starts the core with the data folder in the environment variable PACHA_DATA_DIR and
writes the launch key as the first line of the core's standard input, where no other program on
the computer can read it, unlike the command line. The core binds the loopback address on a port
that the system chooses and writes ``{"port": <port>}`` as the first line of its standard output.
The core stops when the window closes the core's standard input, as it does when PACHA quits, or
when it receives SIGINT or SIGTERM.
"""

import json
import logging
import os
import socket
import sys
import threading
import time
from collections.abc import Mapping
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Final, TextIO

import uvicorn

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.launch_key import LaunchKey, LaunchKeyTooShortError
from pacha.local_api.loopback import bind_loopback_socket

DATA_FOLDER_VARIABLE: Final = "PACHA_DATA_DIR"
"""The environment variable that names the data folder, so each test runs in its own (D-1119)."""
LOG_FILE: Final = "pacha.log"
"""The log in the data folder, which keeps each refused act with actor, action and time (QA-5)."""
_LOG_SIZE: Final = 1_000_000
_LOG_COPIES: Final = 3
_USAGE_ERROR: Final = 2


class StartError(RuntimeError):
    """The window started the core without the data folder or the launch key."""


def data_folder(environment: Mapping[str, str]) -> Path:
    """Read the data folder from the environment.

    Args:
        environment: The core's environment variables.

    Returns:
        The data folder, which the core creates when it is missing.

    Raises:
        StartError: When the variable is unset or empty.
    """
    folder = environment.get(DATA_FOLDER_VARIABLE, "")
    if not folder:
        message = f"the window must name the data folder in {DATA_FOLDER_VARIABLE}"
        raise StartError(message)
    return Path(folder)


def read_launch_key(stream: TextIO) -> LaunchKey:
    """Read the launch key from the first line of a stream.

    Args:
        stream: The core's standard input.

    Returns:
        The key.

    Raises:
        StartError: When the stream ends before a line.
    """
    line = stream.readline()
    if not line:
        message = "the window must write the launch key on the core's standard input"
        raise StartError(message)
    return LaunchKey(line.rstrip("\r\n"))


def _keep_log(folder: Path) -> None:
    # The refused acts must outlive the window, so the log goes into the data folder; the file
    # and its three older copies, 1 MB each, bound the room it takes to 4 MB.
    handler = RotatingFileHandler(
        folder / LOG_FILE, maxBytes=_LOG_SIZE, backupCount=_LOG_COPIES, encoding="utf-8"
    )
    # Each line carries its time in UTC, so lines from computers in other time zones compare.
    formatter = logging.Formatter(
        "%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%SZ"
    )
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def serve(key: LaunchKey, folder: Path, port_out: TextIO, window_in: TextIO) -> None:
    """Compose the core, report the port and answer calls until the window lets the core go.

    Args:
        key: The launch key.
        folder: The data folder.
        port_out: Where the port goes, the core's standard output.
        window_in: The core's standard input, whose end tells the core to stop.
    """
    feed = ChangeFeed()
    with (
        bind_loopback_socket() as bound,
        CoreThread(lambda: Core.open(folder, BEFORE_SYNCHRONISATION, feed)) as core,
    ):
        # uvicorn's access log would write one line per call into the same file, and its
        # rotation would then drop the refused acts that the log exists to keep (QA-5).
        config = uvicorn.Config(
            create_app(key, core, feed),
            log_config=None,
            access_log=False,
            lifespan="off",
            ws="websockets-sansio",
        )
        server = uvicorn.Server(config)
        threading.Thread(target=_stop_at_end, args=(window_in, server), daemon=True).start()
        # The window calls as soon as it reads the port, so the socket listens first; its
        # backlog holds those calls until the server accepts them.
        bound.listen(socket.SOMAXCONN)
        port_out.write(json.dumps({"port": bound.getsockname()[1]}) + "\n")
        port_out.flush()
        server.run(sockets=[bound])


def _stop_at_end(window_in: TextIO, server: uvicorn.Server) -> None:
    # The window never writes again after the key, so the read returns only at the end.
    while window_in.read(1):
        pass
    server.should_exit = True


def main() -> int:
    """Start the core from the window's environment and standard input.

    Returns:
        0 after a clean stop, 2 when the window gave no data folder or no valid key.
    """
    try:
        folder = data_folder(os.environ)
        key = read_launch_key(sys.stdin)
    except (StartError, LaunchKeyTooShortError) as missing:
        sys.stderr.write(f"{missing}\n")
        return _USAGE_ERROR
    folder.mkdir(parents=True, exist_ok=True)
    _keep_log(folder)
    serve(key, folder, sys.stdout, sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
