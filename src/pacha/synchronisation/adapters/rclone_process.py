"""One run of rclone's remote control, as a child process of the core (D-263, D-264).

``RcloneDaemon`` decides when rclone starts, starts again and quits. ``RcloneProcess`` is one of
those runs: it gives rclone its command line and its variables, reads the address from rclone's log
and waits for the process once it has ended.
"""

import os
import re
import secrets
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import (  # nosec B404  # PACHA runs its own rclone binary, with no shell (D-263).
    DEVNULL,
    PIPE,
    Popen,
    TimeoutExpired,
)
from typing import IO, Final

from pacha.synchronisation.ports import CloudStoreUnreachableError

RCLONE_USER: Final = "pacha"
"""The user of rclone's remote control, whose password each run makes anew."""

_HOST: Final = "127.0.0.1"
# rclone finds its own configuration folder and its cache through these variables, which point
# into the person's home folder. The process leaves them out, so both follow the home that it
# sets (D-263).
_HOME_VARIABLES: Final = frozenset({"XDG_CONFIG_HOME", "XDG_CACHE_HOME"})
# rclone logs this line once its remote control listens; the port is the one the system chose.
_LISTENING: Final = re.compile(r"Serving remote control on (http://127\.0\.0\.1:\d+/)")


@dataclass(frozen=True, slots=True)
class RcloneAddress:
    """Where one run of rclone listens, and the password that it accepts.

    Attributes:
        url: The address, ending in «/», such as http://127.0.0.1:5572/.
        password: The password of this run; no text of this object shows it, since an error may
            reach a log (QA-0).
    """

    url: str
    password: str = field(repr=False)


class RcloneProcess:
    """One rclone, from its start until the core has waited for its end.

    The system chooses the port and each run makes its own password, so two runs never collide
    (D-1119) and a later run never answers to the address of an earlier one. A thread reads
    rclone's log for as long as rclone runs, so the pipe never fills and stops rclone. At the end
    of the log, the same thread waits for the process. An rclone that ended therefore never stays
    as a zombie, a process that its parent has not waited for (D-1114).
    """

    def __init__(self, binary: Path, config: Path, start_timeout: float) -> None:
        """Start rclone, without waiting until it listens.

        Args:
            binary: The rclone program that PACHA bundles (D-263).
            config: rclone's configuration file in PACHA's data folder; it may not exist yet.
            start_timeout: The seconds that rclone has, from now on, to listen.

        Raises:
            OSError: When the system does not run the program.
            CloudStoreUnreachableError: When the system gives no thread to follow rclone with.
        """
        password = secrets.token_urlsafe(32)
        arguments = [
            str(binary),
            "rcd",
            f"--rc-addr={_HOST}:0",
            "--rc-serve",
            f"--config={config}",
            "--log-level=NOTICE",
        ]
        self._start_timeout = start_timeout
        self._deadline = time.monotonic() + start_timeout
        # pylint: disable-next=consider-using-with  # end() and the log's thread wait for its end.
        self._process = Popen(  # noqa: S603  # nosec B603  # PACHA's own binary, no shell.
            arguments,
            env=_daemon_environment(os.environ, config.parent, password),
            stdin=DEVNULL,
            stdout=DEVNULL,
            stderr=PIPE,
            text=True,
            # A name of a file in another encoding must not end the thread that waits for rclone.
            errors="replace",
        )
        self._address: RcloneAddress | None = None
        self._listens_or_ended = threading.Event()
        self._reader = threading.Thread(
            target=self._follow, args=(self._process.stderr, password), daemon=True
        )
        try:
            self._reader.start()
        except RuntimeError as error:
            # Nobody would hold this rclone once the constructor fails, and each later call would
            # leave another one running (D-1114).
            self._process.kill()
            self._process.communicate()
            message = f"the system gave no thread to follow rclone with: {error}"
            raise CloudStoreUnreachableError(message) from error

    @property
    def ended(self) -> bool:
        """Whether the process has ended, before or after it listened."""
        return self._process.poll() is not None

    @property
    def listens(self) -> bool:
        """Whether rclone has given its address, which it keeps until it ends."""
        return self._address is not None

    def address(self) -> RcloneAddress:
        """Wait until rclone listens, and give its address.

        Any number of threads may wait for one start. An rclone that is still silent when its
        time is over ends here, so the next start meets no process that an earlier one left.

        Returns:
            The address, with the password of this run.

        Raises:
            CloudStoreUnreachableError: When rclone ends or stays silent before it listens; the
                message says which, and gives the code of an rclone that ended.
        """
        self._listens_or_ended.wait(max(self._deadline - time.monotonic(), 0.0))
        if self._address is not None:
            return self._address
        # The message leaves out rclone's own log lines, since an error in the file of sign-ins
        # could repeat a token there, and no log may hold a key (QA-0).
        if self.ended:
            message = f"rclone ended with code {self._process.returncode} before it listened"
        else:
            self.end()
            message = (
                f"rclone did not start its remote control within {self._start_timeout} s, "
                "although it kept running"
            )
        raise CloudStoreUnreachableError(message)

    def end(self, patience: float = 0.0) -> None:
        """Wait until rclone has ended, and end it when it keeps running.

        Args:
            patience: The seconds that rclone has to end by itself, such as after «core/quit».
        """
        try:
            self._process.wait(timeout=patience)
        except TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._reader.join()

    def _follow(self, log: IO[str] | None, password: str) -> None:
        """Read rclone's log to its end, note the address, and wait for the process."""
        for line in log or ():
            listening = _LISTENING.search(line)
            if listening is not None:
                self._address = RcloneAddress(listening[1], password)
                self._listens_or_ended.set()
        if log is not None:
            log.close()
        self._process.wait()
        self._listens_or_ended.set()


def _daemon_environment(parent: Mapping[str, str], home: Path, password: str) -> dict[str, str]:
    """Give rclone the computer's variables, with a home folder of its own and its sign-in.

    At every start, rclone looks in the person's home folder for a configuration file of its
    own, even when it receives PACHA's file. A home folder on a network server that stops
    answering then holds rclone back before it listens, so the folder of PACHA's file becomes
    rclone's home. On Linux and macOS, rclone's cache follows that home. The user and the
    password travel in rclone's own variables, so no other program of the computer reads them
    from the list of running processes.

    Args:
        parent: The variables of PACHA's own process.
        home: The folder of PACHA's rclone configuration file.
        password: The password of this run.

    Returns:
        The variables of rclone's process.
    """
    environment = {name: value for name, value in parent.items() if name not in _HOME_VARIABLES}
    environment.update(HOME=str(home), RCLONE_RC_USER=RCLONE_USER, RCLONE_RC_PASS=password)
    return environment
