"""Guards that refuse, during every test, a SQLite opening or a port that breaks a boundary.

Each module writes only its own SQLite file, and another module reads that file only through
the shared kernel's views, which open it read-only (D-1057, D-1038). The suites also run in
parallel, so no test may bind a fixed port (D-1119). Python's audit hooks report every socket
bind and every opening through Python's own sqlite3 module, Peewee's included, so these guards
check the rule on the real calls of every test. DuckDB and APSW open files without that module,
so no guard sees their openings; the static scan of the views in test_database_openings.py
checks the views' openings with them instead. tests/conftest.py loads this file as a plugin.

The guards raise PermissionError inside the refused call, so the test that made it fails at
the line that broke the rule:

- The views, or a kernel helper that they call, open a SQLite file without ``mode=ro`` or
  ``immutable=1`` in its URI.
- Within one test, a module opens for writing a file that another module opened for writing.
- Within one test, a module's own code reads a file that another module opened for writing,
  instead of reading it through the views.
- Any code binds an Internet socket to a port other than 0.
"""

import inspect
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.contracts.architecture.boundaries import MODULES

VIEWS: Final = "pacha.shared_kernel.views"
_KERNEL: Final = "pacha.shared_kernel"
_CORE: Final = "pacha."
# SQLite keeps these databases in memory, so no module owns them and no rule applies.
_IN_MEMORY: Final = frozenset({"", ":memory:"})
_URI_SCHEME: Final = "file:"
_ANY_FREE_PORT: Final = 0
# An Internet address is a host and a port, and IPv6 adds two numbers after them.
_HOST_AND_PORT: Final = 2


@dataclass
class _Writers:
    """The SQLite files that a module opened for writing during the running test.

    Attributes:
        by_file: The module that first opened each file for writing.
    """

    by_file: dict[Path, str] = field(default_factory=dict)


_WRITERS: Final = _Writers()


def forget_writers() -> None:
    """Forget the writers of the last test, so that each test starts with no owner known."""
    _WRITERS.by_file.clear()


def _in_package(name: str, package: str) -> bool:
    return name == package or name.startswith(f"{package}.")


def _caller() -> str | None:
    """Name the module of the core that answers for the audited call, if any.

    The core's code nearest to the call answers for it. Kernel code is the exception: when the
    views called it, the views answer, so that a view cannot open a file for writing through a
    kernel helper. Kernel code that a module calls, such as the record outbox, keeps its own
    name, which no rule judges.
    """
    kernel: str | None = None
    frame = inspect.currentframe()
    while frame is not None:
        name = frame.f_globals.get("__name__", "")
        if isinstance(name, str) and name.startswith(_CORE):
            if _in_package(name, VIEWS):
                return name
            if not _in_package(name, _KERNEL):
                return kernel or name
            kernel = kernel or name
        frame = frame.f_back
    return kernel


def _opened(database: object) -> tuple[Path, bool] | None:
    """Read the file and the read-only flag of a SQLite opening, or None for memory."""
    text = os.fsdecode(database) if isinstance(database, str | bytes | os.PathLike) else ""
    if text in _IN_MEMORY:
        return None
    if not text.startswith(_URI_SCHEME):
        return Path(text).resolve(), False
    uri = urlsplit(text)
    query = parse_qs(uri.query)
    if query.get("mode") == ["memory"]:
        return None
    read_only = query.get("mode") == ["ro"] or query.get("immutable") == ["1"]
    return Path(uri.path).resolve(), read_only


def check_sqlite_opening(database: object) -> None:
    """Refuse an opening that writes another module's file, or reads it outside the views.

    The guard judges the code nearest to the call, so a view that a module's service calls is
    judged as the view, and so is a kernel helper that a view calls.

    Args:
        database: The first argument of ``sqlite3.connect``: a path or a ``file:`` URI.

    Raises:
        PermissionError: When the views open a file that they could write, or when a module
            opens a file that another module opened for writing in this test, unless the views
            make the opening.
    """
    caller = _caller()
    opened = _opened(database)
    if caller is None or opened is None:
        return
    path, read_only = opened
    if _in_package(caller, VIEWS):
        if read_only:
            return
        message = (
            f"{caller} opened {path} so that it could write it; a view opens its module's file "
            "read-only, as a file:…?mode=ro URI with uri=True (D-1057, D-1038)"
        )
        raise PermissionError(message)
    package = caller.split(".")[1]
    if package not in MODULES:
        return
    if read_only:
        _check_read(caller, package, path)
        return
    owner = _WRITERS.by_file.setdefault(path, package)
    if owner != package:
        message = (
            f"{caller} opened {path} for writing, but {owner} writes that file; a module "
            "reads another module's file only through the views (D-1057, D-1038)"
        )
        raise PermissionError(message)


def _check_read(caller: str, package: str, path: Path) -> None:
    # A read-only opening makes no module the file's writer. A file whose writer is still
    # unknown passes, since the guard cannot tell whose file it is.
    owner = _WRITERS.by_file.get(path, package)
    if owner != package:
        message = (
            f"{caller} read {path}, which {owner} writes; a module reads another module's file "
            "only through that module's views (D-1057, D-1038)"
        )
        raise PermissionError(message)


def check_bind(address: object) -> None:
    """Refuse a bind to a fixed port, since two parallel tests could both want it.

    Args:
        address: The address given to ``socket.bind``; a Unix socket's path passes.

    Raises:
        PermissionError: When an Internet address names a port other than 0.
    """
    if not isinstance(address, tuple) or len(address) < _HOST_AND_PORT:
        return
    port = address[1]
    if isinstance(port, int) and port != _ANY_FREE_PORT:
        message = (
            f"a test bound port {port}; bind port 0, then read the port that the system chose "
            "with getsockname() (D-1119)"
        )
        raise PermissionError(message)


def _audit(event: str, arguments: tuple[object, ...]) -> None:
    if event == "sqlite3.connect":
        check_sqlite_opening(arguments[0])
    elif event == "socket.bind":
        check_bind(arguments[1])


# An audit hook stays for the life of the process, so the plugin adds it once, when pytest
# loads the plugin in each worker process.
sys.addaudithook(_audit)


@pytest.fixture(autouse=True)
def _one_writer_per_file() -> Iterator[None]:
    """Start and end every test with no writer known, since each test owns its files."""
    forget_writers()
    yield
    forget_writers()
