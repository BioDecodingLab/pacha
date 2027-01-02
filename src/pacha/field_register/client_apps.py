"""Where PACHA keeps the client app of the organisation's Epicollect5 project (D-677).

A coordinator gives the client ID and the client secret of the project's client app once, and
PACHA keeps both in this computer's secure store and in the coordinators' folder, because the
entries hold coordinates (D-363, D-354). ``KeyringClientApp`` serves the register's port
``SecretStore``, and ``FolderClientApp`` serves ``CoordinatorsFolder``.
``CurrentClientApp`` gives the Epicollect adapter the app it signs in with: the folder's copy,
which the last coordinator who connected or replaced the app wrote, and this computer's copy
when the folder cannot be reached (row FR7-9 of docs/design/field-register.md).
``follow_folder_app`` keeps that copy current after each update, without a read of the project.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, NoReturn, Protocol

import keyring
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError, PasswordDeleteError

from pacha.field_register.ports import CoordinatorsFolder, SecretStore, SecureStoreError
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.work import ThreadApart, WorkApart

SERVICE: Final = "PACHA"
"""The name under which the secure store lists PACHA's secrets, as for the computer keys."""

STORE_ENTRY: Final = "epicollect-client-app"
"""The name of the client app's entry in the secure store; no computer key takes this name."""

CLIENT_APP_FILE: Final = "epicollect-client-app.json"
"""The file of the coordinators' folder that holds the client app, which only coordinators read."""

_LOG: Final = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClientApp:
    """The client app that a manager of the Epicollect5 project created on its page (D-677).

    Attributes:
        client_id: The app's client ID, «ID del cliente».
        client_secret: The app's client secret, «Secreto del cliente»; no log, reply or text
            of this object shows it (QA-0).
    """

    client_id: str
    client_secret: str = field(repr=False)

    def to_bytes(self) -> bytes:
        """Give the app as the JSON text that the secure store and the folder keep."""
        plain = {"client_id": self.client_id, "client_secret": self.client_secret}
        return json.dumps(plain, sort_keys=True).encode("utf-8")

    @classmethod
    def from_bytes(cls, content: bytes) -> "ClientApp | None":
        """Read an app back from its JSON text.

        Args:
            content: The text that ``to_bytes`` gave.

        Returns:
            The app, or None for a text that holds no client ID and secret, as a damaged file.
        """
        try:
            plain = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(plain, dict):
            return None
        client_id, secret = plain.get("client_id"), plain.get("client_secret")
        if not isinstance(client_id, str) or not isinstance(secret, str):
            return None
        return cls(client_id, secret)


class FolderFiles(Protocol):
    """The files of the coordinators' folder, which the core reaches through the cloud store."""

    def read(self, name: str) -> bytes | None:
        """Give a file's bytes.

        Args:
            name: The file's name inside the coordinators' folder.

        Returns:
            The bytes, or None when the folder holds no such file.

        Raises:
            ConnectionError: When the store does not answer or refuses this computer.
        """

    def write(self, name: str, content: bytes) -> None:
        """Put a whole file in the folder, in place of any file of that name.

        Args:
            name: The file's name inside the coordinators' folder.
            content: The file's bytes.

        Raises:
            ConnectionError: When the store does not keep the file.
        """

    def remove(self, name: str) -> None:
        """Remove a file; a file that the folder lacks stays absent.

        Args:
            name: The file's name inside the coordinators' folder.

        Raises:
            ConnectionError: When the store does not answer.
        """


class KeyringClientApp(SecretStore):
    """Keeps the client app in this computer's secure store, through keyring (D-677, D-1050).

    keyring reaches the Credential Manager on Windows, the Keychain on macOS and the Secret
    Service on Linux. The store keeps one app, since a project has one client app (UC-13 V8.1).
    Every refusal of the store, such as a computer whose keyring has no backend, raises
    SecureStoreError, which the local API answers as a secure store that cannot serve.
    """

    def __init__(self, backend: KeyringBackend | None = None) -> None:
        """Choose the secure store.

        Args:
            backend: The keyring backend; the system's own by default. A test passes one that
                keeps its entries in memory, so no test writes into the computer's store.
        """
        self._backend = backend or keyring.get_keyring()

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Keep the client app that a coordinator connected (UC-13 V8.2).

        Args:
            client_id: The app's client ID.
            client_secret: The app's client secret.

        Raises:
            SecureStoreError: When the secure store refuses to keep the app.
        """
        app = ClientApp(client_id, client_secret)
        try:
            self._backend.set_password(SERVICE, STORE_ENTRY, app.to_bytes().decode("utf-8"))
        except KeyringError as error:
            _refuse("keep", error)

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Keep a new client app in place of the old one, which leaves the store (UC-13 V13.2).

        Args:
            client_id: The new app's client ID.
            client_secret: The new app's client secret.

        Raises:
            SecureStoreError: When the secure store refuses to keep the app.
        """
        self.keep_secret(client_id, client_secret)

    def remove_secret(self) -> None:
        """Forget the client app; a store that keeps none stays empty (UC-13 V13.2).

        Raises:
            SecureStoreError: When the secure store refuses to remove the app, or still gives
                it after a removal that it reports as failed.
        """
        try:
            self._backend.delete_password(SERVICE, STORE_ENTRY)
        except PasswordDeleteError as error:
            # keyring reports a missing entry this way, and a missing app is already forgotten.
            # macOS's backend reports every refusal of the Keychain the same way, so only an app
            # that the store no longer gives counts as forgotten.
            if self.client_app() is not None:
                _refuse("remove", error)
        except KeyringError as error:
            _refuse("remove", error)

    def client_app(self) -> ClientApp | None:
        """Give the client app that this computer keeps.

        Returns:
            The app, or None when the store keeps none.

        Raises:
            SecureStoreError: When the secure store refuses to give the app.
        """
        try:
            kept = self._backend.get_password(SERVICE, STORE_ENTRY)
        except KeyringError as error:
            _refuse("give", error)
        return None if kept is None else ClientApp.from_bytes(kept.encode("utf-8"))


def follow_folder_app(
    store: KeyringClientApp, folder_now: Callable[[], "FolderClientApp"], apart: WorkApart
) -> bool:
    """Start taking the folder's client app into a secure store that keeps one (UC-13 V13.2).

    Another coordinator replaces or disconnects the app, and this computer's secure store must
    drop the old secret at its next update, before any read of the project. A computer that
    keeps no app, such as a volunteer's, reads no folder. The folder lies in the cloud store,
    so the read runs on a thread apart (D-1059).

    Args:
        store: This computer's secure store.
        folder_now: Gives the coordinators' folder's app over the folders that this computer
            reaches now. The core's thread calls it, since those folders follow from a file that
            only it reads (D-1057).
        apart: Runs the read on a thread of its own.

    Returns:
        Whether the read started.

    Raises:
        SecureStoreError: When this computer's secure store refuses to give the app.
    """
    if store.client_app() is None:
        return False
    apps = CurrentClientApp(store, folder_now())

    def follow(_: ThreadApart) -> None:
        apps.current()

    return apart.run_apart("client app of the Epicollect5 project", follow)


def _refuse(act: str, error: KeyringError) -> NoReturn:
    """Raise a refusal of the secure store, named by its act and keyring's error type only.

    keyring's message may quote what PACHA handed the store, so the error leaves it out (QA-0).

    Raises:
        SecureStoreError: Always.
    """
    message = f"the secure store refused to {act} the client app: {type(error).__name__}"
    raise SecureStoreError(message) from error


class FolderClientApp(CoordinatorsFolder):
    """Keeps the client app in the coordinators' folder, which only coordinators open (D-354).

    The app is no record: a record file never changes once sent, while a replaced or removed
    secret must leave the folder at once (UC-13 V13.2). The folder therefore keeps it as one
    plain file, which the next replacement overwrites and a disconnection removes.
    """

    def __init__(self, files: FolderFiles) -> None:
        """Keep the files of the coordinators' folder.

        Args:
            files: The coordinators' folder of this computer's organisation.
        """
        self._files = files

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Keep the client app that a coordinator connected (UC-13 V8.2).

        Args:
            client_id: The app's client ID.
            client_secret: The app's client secret.

        Raises:
            ConnectionError: When the store does not keep the file.
        """
        self._files.write(CLIENT_APP_FILE, ClientApp(client_id, client_secret).to_bytes())

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Keep a new client app in place of the old one (UC-13 V13.2).

        Args:
            client_id: The new app's client ID.
            client_secret: The new app's client secret.

        Raises:
            ConnectionError: When the store does not keep the file.
        """
        self.keep_secret(client_id, client_secret)

    def remove_secret(self) -> None:
        """Remove the client app from the folder (UC-13 V13.2).

        Raises:
            ConnectionError: When the store does not answer.
        """
        self._files.remove(CLIENT_APP_FILE)

    def keep_private_values(
        self,
        gps_reading: Position | None,
        station_name_and_altitude: tuple[str, float | None],
        team_names: list[str],
        answers_kept_as_written: list[str],
    ) -> None:
        """Keep an import's private values, which reach the folder already, so write nothing.

        The act's records for coordinators, such as ``StationForCoordinators`` and
        ``EpicollectEntryForCoordinators``, carry all four values to the coordinators' folder
        (rows FR1-7, FR2-5 and FR6-9 of docs/design/field-register.md). A second copy as a
        plain file would hold the same values twice, so the method only accepts them (point
        FREPI-6; the planner may reopen it under D-1114).

        Args:
            gps_reading: The visit's GPS reading, or None.
            station_name_and_altitude: The station's typed name and its altitude, or None.
            team_names: The names of the field team.
            answers_kept_as_written: The answers that PACHA keeps as written.
        """
        # The records for coordinators already carry these values, so nothing is written here.
        del gps_reading, station_name_and_altitude, team_names, answers_kept_as_written

    def client_app(self) -> ClientApp | None:
        """Give the client app that the folder keeps.

        Returns:
            The app, or None when the folder keeps none or a file that holds no app.

        Raises:
            ConnectionError: When the store does not answer or refuses this computer.
        """
        content = self._files.read(CLIENT_APP_FILE)
        return None if content is None else ClientApp.from_bytes(content)


class CurrentClientApp:
    """Gives the client app to sign in with, and brings this computer's copy up to date.

    The coordinators' folder holds the current app, since every connection and replacement
    writes it there (UC-13 V8.2, V13.2). When this computer keeps another app or none, the
    secure store takes the folder's, and a folder that keeps none leaves the store empty, so
    another coordinator's computer drops an old secret at its next read (row FR7-9). While the
    folder cannot be reached, this computer's own copy serves, so a read works offline from the
    store.
    """

    def __init__(self, store: KeyringClientApp, folder: FolderClientApp) -> None:
        """Keep both places of the client app.

        Args:
            store: This computer's secure store.
            folder: The coordinators' folder.
        """
        self._store = store
        self._folder = folder

    def current(self) -> ClientApp | None:
        """Give the client app that PACHA signs in with now.

        The store takes the folder's app only while it still keeps the app of the moment the read
        began. A coordinator may replace or disconnect the app while ``follow_folder_app`` reads
        the folder, and the app she removed must not come back (UC-13 V13.2).

        Returns:
            The current app, or None when neither place keeps one.

        Raises:
            SecureStoreError: When this computer's secure store refuses to give, keep or remove
                the app; the local API answers it with 503 (row FREPI-14).
        """
        before = self._store.client_app()
        try:
            shared = self._folder.client_app()
        except ConnectionError:
            return self._store.client_app()
        kept = self._store.client_app()
        # Her change of the app during the read is newer than the folder's answer.
        if shared == kept or kept != before:
            return kept
        if shared is None:
            self._store.remove_secret()
            _LOG.info(
                "this computer no longer keeps a client app, since the coordinators' folder keeps"
                " none"
            )
        else:
            self._store.replace_secret(shared.client_id, shared.client_secret)
            # The log names the client ID only, never its secret (QA-0).
            _LOG.info("this computer now keeps the client app %s", shared.client_id)
        return shared
