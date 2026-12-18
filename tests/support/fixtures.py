"""The fixtures that keep each test's data, ports, random draws and time its own.

The suites run in parallel worker processes, so a test that shared a folder, a port, a random
stream or the real clock with another test could pass alone and fail beside it (D-1119; Full
Stack Testing, Ch. 3). tests/conftest.py loads this file as a plugin, so every test can ask
for these fixtures by name.
"""

import logging
import os
import random
import socket
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.loopback import bind_loopback_socket
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.secret_stores import FakeClientSecretStore, FakeComputerKeyStore
from tools.duckdb_extensions import extension_file

# The window and the core read their data folder from this variable in tests, so each test
# and each journey runs PACHA in a folder of its own (D-1119).
DATA_FOLDER_VARIABLE: Final = "PACHA_DATA_DIR"
# DuckDB's sqlite extension waits in this folder, which scripts/check.sh fills before the tests
# start, so no test downloads it (D-1119); the variable names another folder.
DUCKDB_EXTENSIONS_VARIABLE: Final = "PACHA_DUCKDB_EXTENSIONS"
_DUCKDB_EXTENSIONS: Final = Path(__file__).resolve().parents[2] / "build" / "duckdb-extensions"
# pytest-randomly stores its seed under this option. A run without the plugin falls back to
# seed 0, so the draws still repeat.
_SEED_OPTION: Final = "randomly_seed"

# The loggers of PACHA's own code sit under this name, such as pacha.local_api.refusals.
_PACHA_LOGGERS: Final = "pacha"

type SqliteFileMaker = Callable[[str], Path]


@pytest.fixture(autouse=True)
def pacha_logs_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let each test read PACHA's logs, whatever an earlier test of its worker configured.

    The architecture contract test runs import-linter's command in the worker's process, and
    the command configures logging with ``dictConfig``, which disables every logger made
    before it. A later test that reads the refusal log of the local API would find no line
    (QA-5), so each test starts with PACHA's loggers enabled.

    Args:
        monkeypatch: Restores each logger's state after the test.
    """
    for name, logger in list(logging.root.manager.loggerDict.items()):
        if name.startswith(_PACHA_LOGGERS) and isinstance(logger, logging.Logger):
            monkeypatch.setattr(logger, "disabled", False)


@pytest.fixture
def data_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give the test an empty data folder of its own, and point PACHA to it.

    Args:
        tmp_path: The test's own temporary folder.
        monkeypatch: pytest's helper, which restores the variable after the test.

    Returns:
        The data folder, which pytest removes with the rest of the test's folder.
    """
    folder = tmp_path / "pacha-data"
    folder.mkdir()
    monkeypatch.setenv(DATA_FOLDER_VARIABLE, str(folder))
    return folder


@pytest.fixture
def sqlite_file(tmp_path: Path) -> SqliteFileMaker:
    """Give the test a maker of empty SQLite files in its own folder.

    Each file starts in WAL mode, as every module's file does, so that a committed write
    survives a power cut (QA-4, D-577).

    Args:
        tmp_path: The test's own temporary folder.

    Returns:
        A function that takes a name and returns the path of a new file ``<name>.sqlite3``.
    """
    folder = tmp_path / "sqlite"
    folder.mkdir()

    def make(name: str) -> Path:
        path = folder / f"{name}.sqlite3"
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
        return path

    return make


@pytest.fixture
def module_files(data_folder: Path) -> ModuleFiles:
    """Give the test the files of every module in its own data folder, to arrange rows in.

    Args:
        data_folder: The test's own data folder.

    Returns:
        The helper that creates each module's file and writes rows into it.
    """
    return ModuleFiles(data_folder)


def extensions_folder() -> Path:
    """Give the folder that holds DuckDB's sqlite extension, which every test only reads.

    A world that composes an export outside a fixture, such as a contract binding, reads it here.

    Returns:
        The folder that PACHA_DUCKDB_EXTENSIONS names, or build/duckdb-extensions.

    Raises:
        pytest.fail.Exception: The folder lacks the extension.
    """
    folder = Path(os.environ.get(DUCKDB_EXTENSIONS_VARIABLE, _DUCKDB_EXTENSIONS))
    if extension_file(folder) is None:
        pytest.fail(
            f"{folder} lacks DuckDB's sqlite extension; run "
            f"python -m tools.duckdb_extensions {folder}, as scripts/check.sh does"
        )
    return folder


@pytest.fixture(scope="session")
def duckdb_extensions() -> Path:
    """Give the folder that holds DuckDB's sqlite extension, which every test only reads.

    Returns:
        The folder that PACHA_DUCKDB_EXTENSIONS names, or build/duckdb-extensions.
    """
    return extensions_folder()


@pytest.fixture
def loopback_socket() -> Iterator[socket.socket]:
    """Give the test a socket bound on the loopback address, on a port the system chose.

    A fixed port would let two parallel tests collide, so a fake service takes this socket and
    reports its port with ``getsockname()`` (D-1119).

    Yields:
        The bound socket, which the fixture closes after the test.
    """
    with bind_loopback_socket() as bound:
        yield bound


@pytest.fixture
def seeded_random(request: pytest.FixtureRequest) -> random.Random:
    """Give the test a random stream that repeats with the run's seed.

    The stream mixes pytest-randomly's seed with the test's identifier, so two tests draw
    different values, and a failing run repeats with ``pytest --randomly-seed=<seed>``.

    Args:
        request: pytest's description of the test that asks for the stream.

    Returns:
        A private random generator; Python's shared ``random`` stays untouched.
    """
    seed = request.config.getoption(_SEED_OPTION, default=0)
    test = request.node.nodeid
    return random.Random(f"{seed}:{test}")  # noqa: S311  # A test needs draws that repeat.


@pytest.fixture
def fake_clock() -> FakeClock:
    """Give the test a trusted clock that moves only when the test moves it.

    Returns:
        A clock set at an invented instant in UTC.
    """
    return FakeClock()


@pytest.fixture
def computer_key_store() -> FakeComputerKeyStore:
    """Give the test an empty secure store for computer keys.

    Returns:
        A store that keeps everything in memory.
    """
    return FakeComputerKeyStore()


@pytest.fixture
def client_secret_store() -> FakeClientSecretStore:
    """Give the test an empty secure store for the field register's client secret.

    Returns:
        A store that keeps everything in memory.
    """
    return FakeClientSecretStore()
