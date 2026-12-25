"""The key of the data folder at the start of the core, and what happens when it is gone (D-880).

PACHA locks every file that it builds on this computer with one key for each data folder, which
the operating system's secure store keeps. The folder holds only its own identifier, in
``data-folder.json``, under which the store lists the key, so a folder that moves still finds it.

When the store no longer holds the key, nothing opens the files again. PACHA then sets them aside
and starts with empty files, which the exchange fills from the record files, as an update that
changes a module's tables does (S2 of D-1061). The acts that still waited in the outbox were in
no record file, so they are lost, and the window tells the person so.
"""

import logging
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from pacha.local_api.synchronisation_parts import OUTGOING_FOLDER
from pacha.shared_kernel.files import FILE_SUFFIX
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.own_lock import DataFolderId, FileKey, unlocked
from pacha.shared_kernel.record_files import save_whole
from pacha.synchronisation.ports import SecretStore

IDENTITY_FILE: Final = "data-folder.json"
"""The file of the data folder that holds its identifier, in the clear."""
SET_ASIDE_FOLDER: Final = "set-aside"
"""The folder of the data folder that keeps the files whose key is gone, one folder per loss."""
_LOG: Final = logging.getLogger("pacha.local_api.data_folder_lock")


class _Identity(FrozenModel):
    """What ``data-folder.json`` holds.

    Attributes:
        folder: The data folder's identifier.
        loss_untold: Whether the folder lost its key and the person does not know yet. The mark
            lies on the disk, so a power cut before the window opens does not swallow the news.
    """

    folder: DataFolderId
    loss_untold: bool


class DataFolderLock:
    """The lock of the data folder while the core runs."""

    def __init__(self, folder: Path, identity: _Identity) -> None:
        """Keep the folder's identity, which says whether a loss is still to be told.

        Args:
            folder: The data folder.
            identity: What its identity file holds.
        """
        self._folder = folder
        self._identity = identity

    @property
    def loss_untold(self) -> bool:
        """Whether the folder lost its key and the window has not said so yet."""
        return self._identity.loss_untold

    def note_told(self) -> None:
        """Note that the window heard of the loss, so no later start repeats it."""
        if self._identity.loss_untold:
            self._identity = self._identity.model_copy(update={"loss_untold": False})
            _write_identity(self._folder, self._identity)


@contextmanager
def data_folder_unlocked(folder: Path, secrets: SecretStore) -> Iterator[DataFolderLock]:
    """Unlock the files of the data folder for the length of a with block.

    The first start makes the folder's key. A later start asks the store for it. When the store
    answers that it holds none, the files are set aside and the folder takes a new identifier and
    a new key.

    Args:
        folder: The data folder, which exists.
        secrets: The operating system's secure store.

    Yields:
        The folder's lock.

    Raises:
        SecretStoreError: When the secure store does not answer or keeps no new key. Every file
            stays in its place, since the key may still be there.
    """
    identity = _read_identity(folder)
    key = kept_key(folder, secrets)
    if identity is None or key is None:
        left = _locked_files(folder)
        # An identifier without its key means a loss even with no file left, since a power cut
        # may have stopped an earlier start after it set the files aside.
        lost = identity is not None or bool(left)
        identity = _Identity(folder=DataFolderId(uuid.uuid4()), loss_untold=lost)
        key = FileKey.random()
        # The store keeps the new key before any file moves, so its refusal changes nothing here.
        # The identity goes last, so a cut before it makes the next start find the loss again.
        secrets.keep_folder_key(identity.folder, key)
        if left:
            _set_aside(folder, left)
        _write_identity(folder, identity)
    with unlocked(folder, key):
        yield DataFolderLock(folder, identity)


def kept_key(folder: Path, secrets: SecretStore) -> FileKey | None:
    """Give the key of a data folder that a core already used, and change nothing.

    Args:
        folder: The data folder.
        secrets: The operating system's secure store.

    Returns:
        The key, or None when no core used the folder yet or the store holds no key for it.

    Raises:
        SecretStoreError: When the secure store does not answer.
    """
    identity = _read_identity(folder)
    return None if identity is None else secrets.folder_key_of(identity.folder)


def _read_identity(folder: Path) -> _Identity | None:
    """Read the folder's identity; None when the file is missing or its text is damaged.

    A file that the system refuses to read stops the start with that error. The store may still
    hold the folder's key, so the refusal is no loss, and no file moves.
    """
    try:
        return _Identity.model_validate_json((folder / IDENTITY_FILE).read_bytes())
    except (FileNotFoundError, ValidationError):
        return None


def _write_identity(folder: Path, identity: _Identity) -> None:
    save_whole(folder / IDENTITY_FILE, identity.model_dump_json().encode("utf-8"))


def _locked_files(folder: Path) -> list[Path]:
    """List what the folder's key locks: each SQLite file with its journal, and ``outgoing``."""
    outgoing = folder / OUTGOING_FOLDER
    waiting = [outgoing] if outgoing.is_dir() else []
    return [*sorted(folder.glob(f"*{FILE_SUFFIX}*")), *waiting]


def _set_aside(folder: Path, files: list[Path]) -> None:
    """Move files that no key opens into a new folder, where they stay for the person.

    A copy of the folder's old identity goes with them. If the key ever comes back, as with a
    secure store that a person restores from a backup, its identifier still says which files it
    opens.
    """
    kept = folder / SET_ASIDE_FOLDER
    kept.mkdir(exist_ok=True)
    # A person may have deleted an earlier folder, so a count of the folders could name one that
    # still stands. The number after the highest is always free and keeps the losses in order.
    numbers = [int(path.name) for path in kept.iterdir() if path.name.isdecimal()]
    place = kept / str(1 + max(numbers, default=0))
    place.mkdir()
    if (folder / IDENTITY_FILE).exists():
        shutil.copyfile(folder / IDENTITY_FILE, place / IDENTITY_FILE)
    for file in files:
        file.rename(place / file.name)
    _LOG.error(
        "the secure store no longer holds the key of the local files; %d of them lie in %s",
        len(files),
        place,
    )
