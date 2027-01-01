"""PACHA's own lock on the files that it keeps on this computer (D-880).

PACHA copies the coordinators' folder and the third folder to a computer and builds SQLite files
from their records. Neither copy may open without PACHA, whatever the disk's own encryption, so
every SQLite file goes through SQLCipher, which encrypts the whole file and its journal, and
every record file that waits to go up is encrypted with AES-GCM.

One key of 256 bits locks every file of a data folder. The operating system's secure store keeps
the key, and the start of the core hands it over once, with ``unlocked``. This module then finds
the key by the file's place, so no module that opens a file holds the key or can forget to pass
it. ``open_file`` is the only call of PACHA that opens a SQLite file.

The key never enters a log line or the text of an error (QA-0).
"""

import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NewType, Self, cast
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.record_files import save_whole

DataFolderId = NewType("DataFolderId", UUID)
"""Identifies a data folder of PACHA on this computer, wherever a person moves the folder."""

_KEY_BYTES: Final = 32
# AES-GCM takes a new number of 96 bits for each encryption, which the file carries in the clear.
_NONCE_BYTES: Final = 12
# SQLCipher decrypts a page each time that the page enters the connection's cache, so a query that
# reads more than the cache holds decrypts the same pages at every call. The look for a due check
# over 100,000 sequences took 104 ms with SQLCipher's own 8 MB and 32 ms with 32 MB, under the
# 36 ms of QA-8. SQLite fills the cache only with pages that a query read.
_CACHE_KIB: Final = 32_000
# SQLCipher's driver keeps the statements that a connection prepared, 100 of them by default, and
# gives the place of the one used least often to a new one. Once the 100 places are taken, new
# statements that take turns push one another out, and SQLite prepares each again at every run. A
# first exchange runs about 140 statements on one connection. With 100 places, each record that
# arrived paid for six preparations, up to a third of its time (QA-4). 1,000 places hold the 140
# seven times over.
_KEPT_STATEMENTS: Final = 1_000


class FolderLockedError(RuntimeError):
    """The core opened a file before it handed over the key of the file's data folder."""


class WrongKeyError(RuntimeError):
    """A file does not open with its data folder's key: another key locked it, or it is damaged.

    The message names the file and never the key (QA-0).
    """

    def __init__(self, path: Path) -> None:
        """Name the file that did not open.

        Args:
            path: The file's path.
        """
        super().__init__(f"{path} does not open with this data folder's key, or it is damaged")


@dataclass(frozen=True, slots=True)
class FileKey:
    """The key that locks every file of one data folder: 256 random bits (D-880).

    A key always has 32 bytes, because SQLCipher would treat any other length as a password and
    stretch it slowly at each opening. Its representation leaves the bytes out, so a log line or
    a traceback that shows the key object shows no secret (QA-0).

    Attributes:
        secret: The 32 bytes.
    """

    secret: bytes = field(repr=False)

    def __post_init__(self) -> None:
        """Refuse a key of another length.

        Raises:
            ValueError: When the secret does not have 32 bytes.
        """
        if len(self.secret) != _KEY_BYTES:
            message = f"the key of a data folder has {_KEY_BYTES} bytes, not {len(self.secret)}"
            raise ValueError(message)

    @classmethod
    def random(cls) -> Self:
        """Make a new key from the operating system's random source.

        Returns:
            The key.
        """
        return cls(secrets.token_bytes(_KEY_BYTES))


# The keys of the data folders that this process has unlocked. A folder that two with blocks
# unlock keeps two entries, so the end of one block leaves the other one its key.
_KEYS: Final[dict[Path, list[FileKey]]] = {}


@contextmanager
def unlocked(folder: Path, key: FileKey) -> Iterator[None]:
    """Hand over the key of a data folder for the length of a with block.

    The key opens every file of the folder and of the folders inside it, on any thread. A folder
    inside it that has a key of its own opens with its own.

    Args:
        folder: The data folder.
        key: The folder's key.

    Yields:
        Nothing; after the block, no file of the folder opens any more.
    """
    place = folder.resolve()
    _KEYS.setdefault(place, []).append(key)
    try:
        yield
    finally:
        _KEYS[place].remove(key)
        if not _KEYS[place]:
            del _KEYS[place]


def _key_of(path: Path) -> FileKey:
    """Find the key of the nearest unlocked folder that holds a file."""
    for folder in path.resolve().parents:
        if folder in _KEYS:
            return _KEYS[folder][-1]
    message = f"{path} lies in no unlocked data folder; the core unlocks the folder at its start"
    raise FolderLockedError(message)


def _key_text(key: FileKey) -> str:
    """Write a key in SQLCipher's form for raw bytes, which skips the stretching of a password."""
    return f"x'{key.secret.hex()}'"


@contextmanager
def _naming_a_wrong_key(path: Path) -> Iterator[None]:
    """Name the file when SQLCipher cannot read it with the key that it got.

    SQLCipher then says only that the file is no database. Every other error passes as it is, so a
    file that another connection holds is never taken for a damaged one.
    """
    try:
        yield
    except sqlcipher.DatabaseError as error:
        if error.sqlite_errorcode == sqlcipher.SQLITE_NOTADB:
            raise WrongKeyError(path) from error
        raise


def open_file(
    path: Path,
    *,
    read_only: bool = False,
    isolation_level: str | None = "",
    check_same_thread: bool = True,
) -> sqlite3.Connection:
    """Open a SQLite file under PACHA's own lock, and create it locked if it does not exist.

    The settings carry the names and the defaults of ``sqlite3.connect``.

    Args:
        path: The file, in an unlocked data folder.
        read_only: Whether SQLite refuses every write through the connection; the file must then
            exist.
        isolation_level: When the connection opens a transaction by itself; None for never.
        check_same_thread: Whether only the opening thread may use the connection.

    Returns:
        The connection. SQLCipher's connection copies the interface of Python's ``sqlite3``, so
        the callers read it under that type. Its errors are SQLCipher's own classes, which no
        ``except`` clause of ``sqlite3`` catches.

    Raises:
        FolderLockedError: When no unlocked folder holds the file.
        WrongKeyError: When another key locked the file, or the file is damaged. Any other error
            of the opening, such as that of a file which another connection holds, keeps
            SQLCipher's own class.
    """
    key = _key_of(path)
    # A URI escapes the characters that a plain path may hold, such as «?» and «#».
    database = f"{path.resolve().as_uri()}?mode=ro" if read_only else str(path)
    connection = sqlcipher.connect(
        database,
        isolation_level=isolation_level,
        check_same_thread=check_same_thread,
        uri=read_only,
        cached_statements=_KEPT_STATEMENTS,
    )
    with ExitStack() as opening:
        # Windows neither moves nor deletes a file that a connection holds, so an opening that
        # fails closes its connection, and whoever sets the file aside can move it.
        opening.callback(connection.close)
        with _naming_a_wrong_key(path):
            # PRAGMA takes no parameter. The text holds hexadecimal digits only, so it escapes
            # nothing.
            connection.execute(f'PRAGMA key = "{_key_text(key)}"')
            # SQLCipher tests the key at the first read. This setting reads the file's schema
            # first, so a wrong key fails here, where the error can name the file, and not at the
            # caller's first statement.
            connection.execute(f"PRAGMA cache_size = -{_CACHE_KIB}")
            # A large sort or a temporary table would otherwise go to a file of its own, in the
            # clear, if a later build of SQLCipher chose the disk for them (D-880).
            connection.execute("PRAGMA temp_store = MEMORY")
        opening.pop_all()
    return cast("sqlite3.Connection", connection)


def attach_file(connection: sqlite3.Connection, path: Path, schema: str) -> None:
    """Open a second file on a connection, locked with the key of its own data folder.

    SQLCipher would lock an attached file with the first file's key and salt when no key is
    named. The attached file would then not open after its neighbour was built again with another
    salt, so this call names the key.

    Args:
        connection: A connection that ``open_file`` gave.
        path: The second file, in an unlocked data folder; it is created if it does not exist.
        schema: The name of its tables' schema on the connection.

    Raises:
        FolderLockedError: When no unlocked folder holds the file.
        WrongKeyError: When another key locked the file, or the file is damaged.
    """
    with _naming_a_wrong_key(path):
        connection.execute(
            "ATTACH DATABASE ? AS ? KEY ?", (str(path), schema, _key_text(_key_of(path)))
        )


def save_locked(path: Path, content: bytes) -> None:
    """Put a file on disk whole and encrypted, for a record file that waits to go up (D-577).

    Args:
        path: Where the file goes, in an unlocked data folder.
        content: The file's bytes in the clear.

    Raises:
        FolderLockedError: When no unlocked folder holds the file.
    """
    nonce = secrets.token_bytes(_NONCE_BYTES)
    save_whole(path, nonce + AESGCM(_key_of(path).secret).encrypt(nonce, content, None))


def read_locked(path: Path) -> bytes:
    """Read a file that ``save_locked`` wrote.

    Args:
        path: The file, in an unlocked data folder.

    Returns:
        The file's bytes in the clear.

    Raises:
        FolderLockedError: When no unlocked folder holds the file.
        WrongKeyError: When another key locked the file, or one of its bytes changed.
    """
    locked = path.read_bytes()
    nonce, sealed = locked[:_NONCE_BYTES], locked[_NONCE_BYTES:]
    try:
        return AESGCM(_key_of(path).secret).decrypt(nonce, sealed, None)
    except (InvalidTag, ValueError) as error:
        # A file shorter than its number raises ValueError in place of InvalidTag.
        raise WrongKeyError(path) from error
