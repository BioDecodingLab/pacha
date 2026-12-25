"""A core for the journeys of the window, with every outside service of a journey in place.

A journey that drives the window against a running core starts ``python -m
tests.support.journey_core <folder>`` where the window would start the packed core. The program
gives the core what a pull-request check lacks: a network drive in the journey's own folder, two
notaries that OpenSSL runs, a time server that states the present, and a keyring that keeps keys
in memory, because the node's keyring refuses every key (D-1119). Then it runs the core's own
entry, so the journey reads the launch key from the standard input and the port from the
standard output, as ``serve`` defines them (S9 of D-1061).

The seam is safe for an installation. Only a core that runs from the source reads the file of
replaced services that ``PACHA_TEST_SERVICES`` names, and the packed core of an installer ignores
it (C46 to C48 of D-1075).

A journey that restarts its core sets ``PACHA_JOURNEY_KEYRING`` to a file, because a computer
keeps its key over a restart and the keyring of memory would forget it.
"""

import datetime as dt
import json
import os
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final

from cryptography.hazmat.primitives.serialization import Encoding

from pacha.local_api import __main__ as start
from pacha.local_api.__main__ import DATA_FOLDER_VARIABLE
from pacha.local_api.outside import (
    REPLACED_SERVICES_VARIABLE,
    ReplacedNotary,
    ReplacedServices,
)
from pacha.synchronisation.adapters.network_drives import NETWORK_DRIVES_VARIABLE
from tests.support.synchronisation import InMemoryKeyring, NtpReply, local_notary, ntp_server

SERVICES_FILE: Final = "services.json"
"""The file of replaced services, which the journey's folder holds."""

KEYRING_VARIABLE: Final = "PYTHON_KEYRING_BACKEND"
"""The variable by which the keyring library loads a backend that a program names."""

KEYRING_BACKEND: Final = "tests.support.synchronisation.InMemoryKeyring"
"""The backend that keeps keys in the core's memory and forgets them when the core stops."""

KEYRING_FILE_VARIABLE: Final = "PACHA_JOURNEY_KEYRING"
"""The variable that names a file for the core's keys, so that they outlive a restart."""

FILE_KEYRING_BACKEND: Final = "tests.support.journey_core.FileKeyring"
"""The backend that keeps keys in the file that ``KEYRING_FILE_VARIABLE`` names."""

PLACE_NAME: Final = "Proyectos"
"""The folder of the journey's drive that a founder picks as the organisation's place."""

_NOTARIES: Final = ("Invented notary A", "Invented notary B")
_USAGE_ERROR: Final = 2
_ARGUMENTS: Final = 2


class FileKeyring(InMemoryKeyring):
    """A test keyring that keeps its passwords in a file, as a computer keeps them over a restart.

    A core that starts again without the computer's key knows nobody (UC-46), and the node's own
    keyring refuses every key (D-1119).

    The keyring library builds every backend that a process imported, to pick the best one. The
    class therefore builds without a file, and its rank keeps the library from picking it: only a
    program that names it gets it.
    """

    priority = -1.0

    def __init__(self) -> None:
        """Read the passwords that an earlier core of the journey kept."""
        super().__init__()
        named = os.environ.get(KEYRING_FILE_VARIABLE)
        self._file = None if named is None else Path(named)
        if self._file is not None and self._file.exists():
            for service, username, password in json.loads(self._file.read_text(encoding="utf-8")):
                super().set_password(service, username, password)

    def set_password(self, service: str, username: str, password: str) -> None:
        """Keep a password in memory and in the file.

        Args:
            service: The service's name.
            username: The user name.
            password: The password.
        """
        super().set_password(service, username, password)
        self._write()

    def delete_password(self, service: str, username: str) -> None:
        """Forget a password in memory and in the file.

        Args:
            service: The service's name.
            username: The user name.
        """
        super().delete_password(service, username)
        self._write()

    def _write(self) -> None:
        if self._file is None:
            return
        kept = [(*name, password) for name, password in self.passwords.items()]
        self._file.write_text(json.dumps(kept), encoding="utf-8")


class _Present:
    """A time server's reply that states the present at each query.

    A reply with a fixed instant would fall behind the core's clock while a journey runs, and
    the core would report an error of its own clock that no computer has. The class holds no
    reply of its own: it builds a plain ``NtpReply`` for each query, which ``ntp_server``
    accepts through ``NtpReplyWriter`` (C11 of D-1066).
    """

    def to_bytes(self, query: bytes) -> bytes:
        """Write the reply to one query, with the instant of the query's arrival.

        Args:
            query: The client's query, whose transmit stamp the reply returns.

        Returns:
            The reply's bytes.
        """
        return NtpReply(instant=dt.datetime.now(dt.UTC)).to_bytes(query)


@contextmanager
def shared_services(folder: Path, *, listings: int = 1) -> Iterator[Mapping[str, str]]:
    """Start the outside services that every computer of a journey shares.

    Computers of one organisation reach the same drive, the same two notaries and the same time
    server, so a journey with several cores starts them once (D-1119).

    Args:
        folder: The folder that receives the drive, the notaries' files and the file of replaced
            services.
        listings: How many times the file lists each notary, each time under another name. A core
            rests each listed notary for 15 seconds after it asks it, so a test that sends files
            faster than that needs more listings than one.

    Yields:
        The environment variables that make a core use these services. The services stop when the
        block ends.
    """
    drive = folder / "drive"
    (drive / PLACE_NAME).mkdir(parents=True, exist_ok=True)
    with ExitStack() as running:
        running_notaries = []
        for name in _NOTARIES:
            notary = running.enter_context(local_notary(folder / name.replace(" ", "-")))
            root = folder / f"{name.replace(' ', '-')}-root.pem"
            root.write_bytes(notary.root.public_bytes(Encoding.PEM))
            running_notaries.append((name, notary.address, str(root)))
        # The two servers alternate in the list, so the two stamps of a file come from two servers
        # (UC-10 E11.2, D-597).
        notaries = [
            ReplacedNotary(
                name=name if listings == 1 else f"{name} {turn}", address=address, root=root
            )
            for turn in range(1, listings + 1)
            for name, address, root in running_notaries
        ]
        port = running.enter_context(ntp_server(_Present()))
        replaced = ReplacedServices(notaries=tuple(notaries), time_servers=(f"127.0.0.1:{port}",))
        services = folder / SERVICES_FILE
        services.write_text(replaced.model_dump_json(), encoding="utf-8")
        yield {
            NETWORK_DRIVES_VARIABLE: str(drive),
            REPLACED_SERVICES_VARIABLE: str(services),
            KEYRING_VARIABLE: KEYRING_BACKEND,
        }


@contextmanager
def journey_services(folder: Path) -> Iterator[Mapping[str, str]]:
    """Start the outside services of a journey and name them in the core's environment.

    Args:
        folder: The journey's own folder, which receives the drive, the notaries' files, the
            file of replaced services and the core's data folder.

    Yields:
        The environment variables that make the core use these services. The services stop when
        the block ends.
    """
    with shared_services(folder) as shared:
        yield {**shared, DATA_FOLDER_VARIABLE: str(folder / "core")}


def main(arguments: Sequence[str]) -> int:
    """Run the core of a journey in the folder that the first argument names.

    Args:
        arguments: The program's name and the journey's folder.

    Returns:
        The core's exit status, or 2 when the call names no folder.
    """
    if len(arguments) != _ARGUMENTS:
        sys.stderr.write("usage: python -m tests.support.journey_core <folder>\n")
        return _USAGE_ERROR
    with journey_services(Path(arguments[1])) as environment:
        os.environ.update(environment)
        if KEYRING_FILE_VARIABLE in os.environ:
            os.environ[KEYRING_VARIABLE] = FILE_KEYRING_BACKEND
        return start.main()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
