"""A keyring in a file, for the cores that a test starts as processes of their own.

The core asks the secure store for the key of its data folder at every start (D-880), so a core
that stops and starts again needs a store that outlives it, and no test may touch the computer's
own (D-1119). Each core therefore gets a store in a file beside its data folder. PACHA's packed
core loads this module too, from the repository, so it imports the standard library and keyring
only: the packed core carries nothing else of the tests.
"""

import json
import os
from pathlib import Path
from typing import Final

from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

BACKEND: Final = "tests.support.file_keyring.FileKeyring"
"""The name by which keyring loads the backend, from its variable or its configuration file."""
_DATA_FOLDER_VARIABLE: Final = "PACHA_DATA_DIR"


def keyring_file(data_folder: Path) -> Path:
    """Name the file that keeps the keys of a core.

    Args:
        data_folder: The core's data folder.

    Returns:
        A file beside the folder, so a search of the folder's bytes never meets the key.
    """
    return data_folder.with_name(f"{data_folder.name}-keyring.json")


class FileKeyring(KeyringBackend):
    """A keyring backend that keeps its passwords in one JSON file, for one test only."""

    # keyring lists every backend that a process has loaded and takes the one of highest priority
    # when none is named, so this one stays below the other fake, which needs no file.
    priority = 0.5

    def __init__(self, file: Path | None = None) -> None:
        """Name the file, which the first password creates.

        Args:
            file: The file; without one, the file of the core that runs in this process, beside
                the data folder that PACHA_DATA_DIR names.
        """
        super().__init__()  # type: ignore[no-untyped-call]  # keyring gives this constructor no types.
        self._named = file

    def get_password(self, service: str, username: str) -> str | None:
        """Give the password kept for a service and a user name.

        Args:
            service: The service's name.
            username: The user name.

        Returns:
            The password, or None when none is kept.
        """
        return self._read().get(f"{service} {username}")

    def set_password(self, service: str, username: str, password: str) -> None:
        """Keep a password for a service and a user name.

        Args:
            service: The service's name.
            username: The user name.
            password: The password.
        """
        self._write({**self._read(), f"{service} {username}": password})

    def delete_password(self, service: str, username: str) -> None:
        """Remove a password, as keyring's backends do.

        Args:
            service: The service's name.
            username: The user name.

        Raises:
            PasswordDeleteError: When no password is kept, as every backend of keyring raises.
        """
        kept = self._read()
        if kept.pop(f"{service} {username}", None) is None:
            message = f"no password for {username} at {service}"
            raise PasswordDeleteError(message)
        self._write(kept)

    @property
    def _file(self) -> Path:
        if self._named is not None:
            return self._named
        return keyring_file(Path(os.environ[_DATA_FOLDER_VARIABLE]))

    def _read(self) -> dict[str, str]:
        if not self._file.exists():
            return {}
        kept = json.loads(self._file.read_text(encoding="utf-8"))
        return {str(name): str(password) for name, password in kept.items()}

    def _write(self, kept: dict[str, str]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._file.write_text(json.dumps(kept), encoding="utf-8")
