"""Start the core: python -m pacha.local_api, as the window does at each launch (S9 of D-1061).

The window starts the core with the data folder in the environment variable PACHA_DATA_DIR and
its own version in PACHA_VERSION, and it writes the launch key as the first line of the core's
standard input, where no other program on the computer can read it, unlike the command line. The
core binds the loopback address on a port that the system chooses and writes
``{"port": <port>, "keyLost": <bool>}`` as the first line of its standard output. ``keyLost`` is
true when the secure store no longer held the key of the local files, so the core began them again
and the acts that had not left this computer are lost, which the window tells the person (D-880).
The core stops when the window closes the core's standard input, as it does when PACHA quits, or
when it receives SIGINT. Until then its clock starts an exchange every five minutes, and it runs
one last exchange before it stops (D-565). rclone runs for as long as the core does (D-263, D-264).
A SIGTERM ends the core at once, so no last exchange follows and rclone keeps running. When rclone
fails to start, the core logs one line and answers all the same, and the next call of the store
tries again. Once PACHA quits, nothing starts rclone again (D-1114).

With the argument ``--ready-update``, the core starts nothing. It reads the same two variables
and the public half of the release key, which the window hands it in PACHA_RELEASE_PUBLIC_HALF. It
removes the downloads that its version has caught up with, checks the others against the release
key and writes one line of JSON, the version that may install or ``{}`` (D-592).
"""

import json
import logging
import os
import socket
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Final, TextIO

import uvicorn

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.install_check import find_ready_version, remove_stale_downloads
from pacha.desktop_shell.release_key import packed_release_key, release_public_half
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core_thread import EXCHANGE_TICK, CoreThread
from pacha.local_api.data_folder_lock import data_folder_unlocked
from pacha.local_api.launch_key import LaunchKey, LaunchKeyTooShortError
from pacha.local_api.loopback import bind_loopback_socket
from pacha.local_api.outside import OutsideServices, ReplacedServicesError, outside_services
from pacha.local_api.running import open_running_core
from pacha.local_api.shell_releases import UNBUILT, UPDATES_FOLDER
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from pacha.synchronisation.adapters.rclone_sign_in import stop_open_sign_in
from pacha.synchronisation.ports import CloudStoreUnreachableError, SecretStoreError

STARTS: Final = logging.getLogger("pacha.local_api.start")
"""The log of the core's start, which names a part that did not start."""
DATA_FOLDER_VARIABLE: Final = "PACHA_DATA_DIR"
"""The environment variable that names the data folder, so each test runs in its own (D-1119)."""
VERSION_VARIABLE: Final = "PACHA_VERSION"
"""The environment variable that gives the core the version of the PACHA that the window runs."""
READY_UPDATE_FLAG: Final = "--ready-update"
"""The argument with which the window asks which downloaded version may install now (D-592)."""
LOG_FILE: Final = "pacha.log"
"""The log in the data folder, which keeps each refused act with actor, action and time (QA-5)."""
RCLONE_CONFIG: Final = "rclone.conf"
"""rclone's configuration file in the data folder, which holds each remote with its sign-in."""
_LOG_SIZE: Final = 1_000_000
_LOG_COPIES: Final = 3
_USAGE_ERROR: Final = 2
_KEY_STORE_REFUSED: Final = 3
_STOP_AGAIN_SECONDS: Final = 0.5


class StartError(RuntimeError):
    """The window started the core without the data folder, a valid version or the launch key."""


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


def running_version(environment: Mapping[str, str]) -> Version:
    """Read the version of PACHA that runs from the environment.

    The window runs the version that the installer was built with, which a version tag names
    (C24 of D-1066), so the window hands that version to the core at each launch, as it hands the
    launch key (S9 of D-1061). The core's own package carries no release version, since its
    metadata stays at the version of the source tree. A tag with a pre-release part, such as
    «1.0.0-rc.1», names a candidate. Its numbers before the hyphen count, so a candidate sees the
    releases after them and not the release that it may become.

    Args:
        environment: The core's environment variables.

    Returns:
        The version; 0.0 when the variable is unset or empty, as in a core that runs from the
        source, which then counts as the first and offers every release.

    Raises:
        StartError: When the variable holds no version.
    """
    text = environment.get(VERSION_VARIABLE, "")
    if not text:
        return UNBUILT
    try:
        return Version.parse(text.split("-", 1)[0])
    except ValueError as unreadable:
        message = f"{VERSION_VARIABLE} must hold a version such as 1.1 or 1.1.0-rc.1: {unreadable}"
        raise StartError(message) from unreadable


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


def serve(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One per part that ``main`` reads or opens.
    key: LaunchKey,
    folder: Path,
    port_out: TextIO,
    window_in: TextIO,
    outside: OutsideServices,
    version: Version = UNBUILT,
) -> None:
    """Start rclone, compose the core, report the port and answer calls until the window stops.

    Args:
        key: The launch key.
        folder: The data folder.
        port_out: Where the port goes, the core's standard output.
        window_in: The core's standard input, whose end tells the core to stop.
        outside: The services outside PACHA, those of a release unless a test gives its own.
        version: The version of PACHA that runs, which the window handed the core.

    Raises:
        SecretStoreError: When the secure store does not answer for the key of the local files.
            Nothing has started then, and every file stays as it was (D-880).
    """
    feed = ChangeFeed()
    # rclone's home is the data folder, so the folder exists before rclone starts (D-263).
    folder.mkdir(parents=True, exist_ok=True)
    with ExitStack() as running:
        # The files stay unlocked until the core has closed them, so the key comes first (D-880).
        lock = running.enter_context(data_folder_unlocked(folder, ADAPTERS.secret_store()))
        # rclone starts before the core opens and stops after it closes, so no act of the core
        # meets a store that has gone (D-264). The with block closes in the reverse order.
        rclone = _start_rclone(running, outside.rclone, folder / RCLONE_CONFIG)
        bound = running.enter_context(bind_loopback_socket())
        core = running.enter_context(
            CoreThread(
                lambda: open_running_core(
                    folder, outside, feed, None if rclone is None else rclone.control, version
                ),
                EXCHANGE_TICK,
            )
        )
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
        ended = threading.Event()
        running.callback(ended.set)
        if rclone is not None:
            # A SIGINT ends the server without the end of the window's input, and the last exchange
            # follows, so this callback covers that way of quitting too (D-1114). A SIGTERM runs no
            # callback: uvicorn raises it again once the server has stopped, which ends the core.
            running.callback(rclone.start_no_more)
        threading.Thread(
            target=_stop_at_end, args=(window_in, core, server, rclone, ended), daemon=True
        ).start()
        # The window calls as soon as it reads the port, so the socket listens first; its
        # backlog holds those calls until the server accepts them.
        bound.listen(socket.SOMAXCONN)
        port_out.write(
            json.dumps({"port": bound.getsockname()[1], "keyLost": lock.loss_untold}) + "\n"
        )
        port_out.flush()
        lock.note_told()
        server.run(sockets=[bound])


def _start_rclone(running: ExitStack, program: Path | None, config: Path) -> RcloneDaemon | None:
    """Start rclone, and keep it running for as long as the with block of ``running`` lasts.

    Only the store's calls need rclone, so a core whose rclone fails to start still opens. Each
    act on the store then tries again and answers 503 when rclone still does not start, and the
    records wait in the outbox (UC-10 E1, D-591, D-1114).
    """
    if program is None:
        return None
    daemon = RcloneDaemon(program, config)
    # The daemon stops an rclone that only a later call started, so its end waits on the stack even
    # when this first start fails.
    running.push(daemon)
    try:
        daemon.ensure_running()
    except CloudStoreUnreachableError as failure:
        # The line holds PACHA's own message and never rclone's log, where an error in the file of
        # sign-ins could repeat a token (QA-0).
        STARTS.error("rclone did not start, so the next call of the store tries again: %s", failure)
    return daemon


def _stop_at_end(
    window_in: TextIO,
    core: CoreThread,
    server: uvicorn.Server,
    rclone: RcloneDaemon | None,
    ended: threading.Event,
) -> None:
    # The window never writes again after the key, so the read returns only at the end.
    while window_in.read(1):
        pass
    # The server waits for the calls that it took, and an exchange that she asked for may wait for
    # a silent store, so its wait shortens before the server starts to end (D-565).
    core.note_quitting()
    server.should_exit = True
    if rclone is None:
        return
    # The calls below would start an rclone that has ended, and a call that the server took may wait
    # for one that starts, so the daemon hears of the end first (D-1114).
    rclone.start_no_more()
    # The server lets the calls that it took finish, and a sign-in would wait up to four minutes
    # for a person who has quit. The window ends the core after ten seconds. A sign-in that waits
    # behind another call, or whose page rclone still prepares, has nothing to stop yet, so the
    # stop repeats until the server has ended.
    stop_open_sign_in(rclone.control)
    while not ended.wait(_STOP_AGAIN_SECONDS):
        stop_open_sign_in(rclone.control)


def ready_update(environment: Mapping[str, str], out: TextIO) -> int:
    """Say which downloaded version may install now, and start nothing.

    The window asks at each launch, before it starts the core. The answer comes from the core's
    own check, so the release key's rule lives in one place (D-592; C50 of D-1075).

    Args:
        environment: The core's environment variables: the data folder, the running version and
            the public half that the window hands the core.
        out: Where the one line of JSON goes.

    Returns:
        0 after the answer, 2 when the window gave no data folder or no valid version.
    """
    try:
        folder = data_folder(environment)
        running = running_version(environment)
    except StartError as missing:
        sys.stderr.write(f"{missing}\n")
        return _USAGE_ERROR
    folder.mkdir(parents=True, exist_ok=True)
    _keep_log(folder)
    key = packed_release_key(release_public_half(environment))
    updates = folder / UPDATES_FOLDER
    remove_stale_downloads(updates, running)
    ready = find_ready_version(updates, key, running)
    answer: dict[str, str | int] = (
        {}
        if ready is None
        else {
            "version": str(ready.version),
            "package": str(ready.package),
            "size": ready.size,
            "sha512": ready.sha512,
        }
    )
    out.write(json.dumps(answer) + "\n")
    out.flush()
    return 0


def main(arguments: Sequence[str] = ()) -> int:
    """Start the core from the window's environment and standard input.

    Args:
        arguments: The command line after the program's name: none, or ``--ready-update``.

    Returns:
        0 after a clean stop, 2 when the window gave no data folder, no valid version, no valid
        key, a file of replaced services that PACHA cannot read or an argument that PACHA does
        not know, 3 when the secure store does not answer for the key of the local files.
    """
    if list(arguments) == [READY_UPDATE_FLAG]:
        return ready_update(os.environ, sys.stdout)
    if arguments:
        sys.stderr.write(f"unknown arguments: {' '.join(arguments)}\n")
        return _USAGE_ERROR
    try:
        folder = data_folder(os.environ)
        running = running_version(os.environ)
        key = read_launch_key(sys.stdin)
        # PyInstaller marks the packed program as frozen, so an installed core never reads a
        # journey's replaced notaries or time sources.
        outside = outside_services(os.environ, packed=bool(getattr(sys, "frozen", False)))
    except (StartError, LaunchKeyTooShortError, ReplacedServicesError) as missing:
        sys.stderr.write(f"{missing}\n")
        return _USAGE_ERROR
    folder.mkdir(parents=True, exist_ok=True)
    _keep_log(folder)
    STARTS.info("PACHA %s starts its core", running)
    try:
        serve(key, folder, sys.stdout, sys.stdin, outside, running)
    except SecretStoreError as refused:
        # The log and the window's error output name the store's refusal and never a key (QA-0).
        STARTS.error("the core did not start: %s", refused)
        sys.stderr.write(f"{refused}\n")
        return _KEY_STORE_REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
