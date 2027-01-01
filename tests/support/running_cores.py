"""Computers that a test plays: each one a running core with its own folder, key and port.

A journey that needs several people at several computers starts one core for each. Every core
runs ``python -m pacha.local_api`` as the window starts it: its data folder in the environment,
its launch key on the standard input and its port on the standard output (S9 of D-1061). The
cores share the outside services of ``shared_services``, one drive that rclone serves as a local
remote, two notaries and one time server, so the files that one computer sends are the files
another receives (D-263, D-1119).

A test calls an operation by its catalog name and passes the arguments as the service's own
types, as a task of the window would send them. The helper builds the request from the local
API's route table, so every call is checked at the boundary as it is in PACHA, and it reads the
answer with the operation's declared result. The helper keeps no state of a test: a journey that
needs a fixture of records calls the operations that make them (D-1047).
"""

import json
import os
import secrets
import subprocess  # nosec B404 # The helper starts the core as the window does.
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, Final, Protocol

import requests

from pacha.local_api.__main__ import DATA_FOLDER_VARIABLE
from pacha.local_api.operations import Operation, catalog_operations
from pacha.shared_kernel.dtos import BackgroundTask
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile
from tests.support.core_lock import core_files_unlocked
from tests.support.derived_state import derived_digest
from tests.support.journey_core import shared_services

ROOT: Final = Path(__file__).resolve().parents[2]
"""The repository's root, from which the core's package and the test helpers import."""

_CORE: Final = "pacha.local_api"
"""The module that runs the core, as the window starts it."""

_CORE_WITHOUT_TICKS: Final = "tests.support.core_without_ticks"
"""The module that runs the same core with a clock that starts no exchange."""

_WAIT: Final = 300
"""The seconds that a call may take: an exchange waits for the notaries and for rclone."""
_LAUNCH_KEY_BYTES: Final = 32
_NO_CONTENT: Final = 204
_OK: Final = 200
_BETWEEN_LOOKS: Final = 0.05
"""The seconds between two looks at the background work."""
_ENDED: Final = frozenset({TaskState.FINISHED, TaskState.FAILED, TaskState.CANCELLED})


class Refused(Exception):  # noqa: N818  # The name states what happened to the call, as the table of statuses does.
    """The local API answered a call with a refusal.

    Attributes:
        operation: The catalog's name of the operation.
        status: The HTTP status of the answer.
        exception: The name that the answer's body gives, such as ``ActOutsideRole``, or the
            body's text when it names none.
    """

    def __init__(self, operation: str, status: int, exception: str) -> None:
        """Name the refused operation and the refusal.

        Args:
            operation: The catalog's name of the operation.
            status: The HTTP status of the answer.
            exception: The name that the body gives.
        """
        super().__init__(f"{operation} was refused with {status} {exception}")
        self.operation = operation
        self.status = status
        self.exception = exception


@cache
def _operations() -> Mapping[str, Operation]:
    """Read the route table once for the process, since it reads every service's signatures."""
    return {operation.name: operation for operation in catalog_operations()}


class HttpAnswer(Protocol):
    """The answer to one call over HTTP, as ``requests`` and a test client both give it."""

    @property
    def status_code(self) -> int:
        """The HTTP status."""

    @property
    def content(self) -> bytes:
        """The body as it came."""

    @property
    def text(self) -> str:
        """The body as text."""

    def json(self) -> Any:  # noqa: ANN401  # The body may hold any JSON value.
        """Read the body as JSON."""


def call_operation(
    operation: str, arguments: Mapping[str, object], post: Callable[[str, object], HttpAnswer]
) -> object:
    """Call an operation of the catalog through a client of the test's choice and read its result.

    Args:
        operation: The catalog's name of the operation, such as ``take_batch``.
        arguments: Each parameter of the operation, as the service's own type.
        post: Posts a JSON body to an address of the local API with the launch key.

    Returns:
        The operation's result as its declared type, or None for a command.

    Raises:
        Refused: When the local API answers with a status other than 200 and 204.
    """
    found = _operations()[operation]
    answer = post(found.path, found.inputs(**arguments).model_dump(mode="json"))
    if answer.status_code == _NO_CONTENT:
        return None
    if answer.status_code != _OK:
        named = answer.json() if answer.content else {}
        raise Refused(operation, answer.status_code, str(named.get("exception", answer.text)))
    return found.result.validate_json(answer.content)


def ended_tasks(
    listed: Callable[[], object], *, core: str, awaited: TaskKind | None = None
) -> list[BackgroundTask]:
    """Look at the background work of a core until every task of it ended (D-1059).

    Args:
        listed: Calls ``list_background_tasks`` on the core.
        core: The test's name for the core, which the error gives.
        awaited: A kind of task that the list must hold before the wait ends; None waits for the
            tasks listed already.

    Returns:
        The tasks, each finished, failed or cancelled.

    Raises:
        TimeoutError: When a task still runs after the longest time a call may take.
    """
    pause = threading.Event()
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        tasks = listed()
        assert isinstance(tasks, list)
        holds_it = awaited is None or any(task.kind is awaited for task in tasks)
        if holds_it and all(task.state in _ENDED for task in tasks):
            return tasks
        pause.wait(_BETWEEN_LOOKS)
    message = f"a task of {core} still runs after {_WAIT} s"
    raise TimeoutError(message)


@dataclass(frozen=True, slots=True)
class Computer:
    """One running core, which a test calls through the local API with the launch key.

    Attributes:
        name: The test's name for the computer, such as ``office`` or ``nadia``.
        folder: The core's data folder, which holds one SQLite file for each module.
        origin: The core's address, such as ``http://127.0.0.1:41823``.
        key: The launch key that the computer's calls carry (S9 of D-1061).
    """

    name: str
    folder: Path
    origin: str
    key: str = field(repr=False)

    def call(self, operation: str, **arguments: object) -> object:
        """Call an operation of the catalog and read its result.

        Args:
            operation: The catalog's name of the operation, such as ``take_batch``.
            **arguments: Each parameter of the operation, as the service's own type.

        Returns:
            The operation's result as its declared type, or None for a command.

        Raises:
            Refused: When the local API answers with a status other than 200 and 204.
        """

        def post(path: str, body: object) -> requests.Response:
            return requests.post(
                f"{self.origin}{path}",
                json=body,
                headers={"Authorization": f"Bearer {self.key}"},
                timeout=_WAIT,
            )

        return call_operation(operation, arguments, post)

    def finished_work(
        self, member: PersonId, *, awaited: TaskKind | None = None
    ) -> list[BackgroundTask]:
        """Wait until every task of the computer's background work ended (D-1059).

        A long operation, such as an export, returns once its thread starts, so a journey reads
        the list of tasks until none of them still runs.

        Args:
            member: The person signed in on the computer.
            awaited: A kind of task that the list must hold before the wait ends, for work whose
                own thread lists it a moment after the call that started it, as the upload of a
                card does; None waits for the tasks listed already.

        Returns:
            The tasks, each finished, failed or cancelled.

        Raises:
            TimeoutError: When a task still runs after the longest time a call may take.
        """

        def listed() -> object:
            return self.call("list_background_tasks", member=member)

        return ended_tasks(listed, core=self.name, awaited=awaited)

    def derived_digest_of(self, module: Module) -> Fingerprint:
        """Digest what the record files gave this computer in one module's file (QA-4).

        Args:
            module: The module whose file the digest covers.

        Returns:
            The digest, as ``derived_digest`` gives it.
        """
        with core_files_unlocked(self.folder):
            return derived_digest(OwnerFile.of(self.folder, module), module)


@dataclass
class Computers:
    """The computers of one test, which share a drive, two notaries and a time server.

    Attributes:
        folder: The test's own folder, which holds the shared services and each computer's data.
    """

    folder: Path
    _environment: Mapping[str, str]
    _running: ExitStack
    _program: str
    _started: dict[str, Computer] = field(default_factory=dict)

    def start(self, name: str) -> Computer:
        """Start the core of a new computer, which stops when the test ends.

        Args:
            name: The computer's name, which also names its data folder.

        Returns:
            The computer, ready to answer calls.

        Raises:
            ValueError: When a computer of that name already runs.
        """
        if name in self._started:
            message = f"a computer named {name} already runs"
            raise ValueError(message)
        computer = self._running.enter_context(
            _running_core(name, self.folder / name, self._environment, self._program)
        )
        self._started[name] = computer
        return computer

    def __getitem__(self, name: str) -> Computer:
        """Give a computer that ``start`` made.

        Args:
            name: The computer's name.

        Returns:
            The computer.
        """
        return self._started[name]


@contextmanager
def playing(folder: Path, *, listings: int = 1, ticks: bool = True) -> Iterator[Computers]:
    """Open the shared services of a test, so that it starts the computers it needs.

    Args:
        folder: The test's own folder, such as pytest's ``tmp_path``.
        listings: How many times each notary is listed, as ``shared_services`` takes it.
        ticks: Whether each core's clock starts exchanges; False for a test that decides itself
            when each exchange runs.

    Yields:
        The test's computers. Every core stops, then the services stop, when the block ends.
    """
    with shared_services(folder, listings=listings) as environment, ExitStack() as running:
        yield Computers(folder, environment, running, _CORE if ticks else _CORE_WITHOUT_TICKS)


@contextmanager
def _running_core(
    name: str, data: Path, shared: Mapping[str, str], program: str
) -> Iterator[Computer]:
    """Start the core of one computer as the window does, and stop it when the block ends."""
    key = secrets.token_urlsafe(_LAUNCH_KEY_BYTES)
    environment = {**os.environ, **shared, DATA_FOLDER_VARIABLE: str(data)}
    data.mkdir(parents=True, exist_ok=True)
    with (data.parent / f"{name}.err").open("wb") as errors:
        core = subprocess.Popen(  # noqa: S603  # The command is this Python and one of the two modules above.
            [sys.executable, "-m", program],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
            env=environment,
            cwd=ROOT,
        )
        assert core.stdin is not None
        assert core.stdout is not None
        try:
            core.stdin.write(f"{key}\n")
            core.stdin.flush()
            port = _port_of(core.stdout.readline())
            yield Computer(name, data, f"http://127.0.0.1:{port}", key)
        finally:
            core.stdin.close()
            core.wait(timeout=_WAIT)
            core.stdout.close()


def _port_of(line: str) -> int:
    """Read the port from the core's first line of standard output."""
    return int(json.loads(line)["port"])
