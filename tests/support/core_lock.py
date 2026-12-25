"""The files of a core that a test starts, opened by the test beside it.

A started core takes the key of its data folder from the secure store that the test gave it. A
test that arranges rows before the core starts, or that reads the core's files afterwards, takes
the same key from the same store (D-880).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from keyring.backend import KeyringBackend

from pacha.local_api.data_folder_lock import data_folder_unlocked
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from tests.support.file_keyring import FileKeyring, keyring_file


@contextmanager
def core_files_unlocked(data_folder: Path, backend: KeyringBackend | None = None) -> Iterator[None]:
    """Unlock the files of a core for the length of a with block, as its own start does.

    Args:
        data_folder: The core's data folder. A folder that no core used yet gets its key here,
            and the core that starts on it later finds that key.
        backend: The keyring of a core that runs in this process; without one, the file of a core
            that runs as a process of its own.

    Yields:
        Nothing.
    """
    data_folder.mkdir(parents=True, exist_ok=True)
    kept = FileKeyring(keyring_file(data_folder)) if backend is None else backend
    with data_folder_unlocked(data_folder, KeyringSecretStore(kept)):
        yield
