"""The adapters that reach the cloud store through rclone's remote control (D-263, D-1050).

rclone is PACHA's single connection to the cloud store, so PACHA starts it as a daemon on the
loopback address and commands it over its local HTTP interface, one call per act (D-264).
requests makes these calls, as it makes all of PACHA's own HTTP calls (D-1051). A password made
for each start keeps other programs of the computer from driving it, as the launch key keeps
them from the local API (S9 of D-1061).
"""

import contextlib
import os
import queue
import re
import secrets
import subprocess  # nosec B404  # PACHA runs its own rclone binary, with no shell (D-263).
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import TracebackType
from typing import IO, Final
from urllib.parse import quote

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pacha.shared_kernel.dtos import (
    AccessReach,
    ClientCheck,
    ConnectionState,
    DiskSpace,
    SharedFolder,
    StorageAccess,
    StoragePlace,
)
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import SentFile
from pacha.synchronisation.domain import (
    Bundle,
    DriveFolder,
    RecordFile,
    StorageClient,
    StorageProvider,
)
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreUnreachableError,
    StorageProviderPort,
    StoredFile,
    StoredFileMissingError,
)

_HOST: Final = "127.0.0.1"
_USER: Final = "pacha"
# rclone logs this line once its remote control listens; the port is the one the system chose.
_LISTENING: Final = re.compile(r"Serving remote control on (http://127\.0\.0\.1:\d+/)")
_NOT_FOUND: Final = 404


class RcloneControl:
    """Calls the commands of a running rclone daemon's remote control.

    Each command answers in JSON. rclone states a failure with an HTTP status and an «error»
    text, which this class turns into the cloud store's exceptions.
    """

    def __init__(
        self,
        address: str,
        password: str,
        session: requests.Session | None = None,
        timeout: float = 300.0,
    ) -> None:
        """Point the control at a daemon.

        Args:
            address: The daemon's address, ending in «/», such as http://127.0.0.1:5572/.
            password: The password of this start of the daemon.
            session: The HTTP session to reuse; a new one by default.
            timeout: The seconds to wait for each answer; an upload of a large file needs many.
        """
        self._address = address
        self._session = session or requests.Session()
        self._session.auth = (_USER, password)
        self._timeout = timeout

    @property
    def address(self) -> str:
        """The daemon's address, ending in «/»."""
        return self._address

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Run one command of the remote control, such as «operations/list».

        Args:
            command: The command's path, as rclone's documentation names it.
            params: The command's parameters, sent as a JSON object.

        Returns:
            The command's JSON answer.

        Raises:
            CloudStoreUnreachableError: When the daemon does not answer.
            StoredFileMissingError: When rclone finds no file or folder at the path given.
            CloudStoreError: When rclone reports any other failure.
        """
        answer = self._send("POST", self._address + command, json=dict(params))
        try:
            reply: object = answer.json()
        except requests.JSONDecodeError as error:
            # A proxy or another program on rclone's port answers in its own form, which must
            # reach the caller as the cloud store's failure, as the port promises (D-263).
            message = f"rclone answered {command} with a body that is not JSON: {answer.text!r}"
            raise CloudStoreError(message) from error
        if not isinstance(reply, dict):
            message = f"rclone answered {command} with {reply!r}, not a JSON object"
            raise CloudStoreError(message)
        return reply

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Write a whole file into a folder of a remote, replacing any file of the same name.

        Args:
            fs: rclone's name of the store's root, such as «pacha-drive:Organisation».
            folder: The folder from that root; empty for the root itself.
            name: The file's name.
            content: The file's bytes.

        Raises:
            CloudStoreUnreachableError: When the daemon does not answer.
            CloudStoreError: When rclone reports a failure.
        """
        self._send(
            "POST",
            self._address + "operations/uploadfile",
            params={"fs": fs, "remote": folder},
            files={"file0": (name, content)},
        )

    def download(self, fs: str, path: str) -> bytes:
        """Read a whole file of a remote, through the files that the daemon serves.

        Args:
            fs: rclone's name of the store's root.
            path: The file's path from that root.

        Returns:
            The file's bytes.

        Raises:
            CloudStoreUnreachableError: When the daemon does not answer.
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When rclone reports another failure.
        """
        # The daemon serves a remote's files at /[fs]/path; quoting keeps a «#» or a space of a
        # name inside the path, and rclone decodes it back.
        url = f"{self._address}{quote(f'[{fs}]', safe='')}/{quote(path)}"
        return self._send("GET", url).content

    def _send(
        self,
        method: str,
        url: str,
        *,
        json: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes]] | None = None,
    ) -> requests.Response:
        try:
            answer = self._session.request(
                method, url, json=json, params=params, files=files, timeout=self._timeout
            )
        except requests.RequestException as error:
            message = f"rclone's remote control did not answer at {self._address}: {error}"
            raise CloudStoreUnreachableError(message) from error
        if answer.ok:
            return answer
        text = _error_text(answer)
        if answer.status_code == _NOT_FOUND:
            raise StoredFileMissingError(text)
        message = f"rclone refused {method} {url} with status {answer.status_code}: {text}"
        raise CloudStoreError(message)


class RcloneDaemon:
    """Runs rclone's remote control as a child process for as long as a with block lasts.

    The daemon listens on the loopback address at a port that the system chooses, so two
    starts never collide (D-1119). The daemon reads the remotes, with their sign-ins, from
    PACHA's own rclone configuration file (D-772).
    """

    def __init__(
        self,
        binary: Path,
        config: Path,
        start_timeout: float = 30.0,
        stop_timeout: float = 10.0,
    ) -> None:
        """Prepare a start of the daemon.

        Args:
            binary: The rclone program that PACHA bundles (D-263).
            config: rclone's configuration file in PACHA's data folder; it may not exist yet.
            start_timeout: The seconds to wait for the daemon to listen.
            stop_timeout: The seconds to wait for the daemon to quit before it is ended.
        """
        self._binary = binary
        self._config = config
        self._start_timeout = start_timeout
        self._stop_timeout = stop_timeout
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._control: RcloneControl | None = None

    def __enter__(self) -> RcloneControl:
        """Start the daemon and wait until its remote control listens.

        Returns:
            The control of this start of the daemon.

        Raises:
            CloudStoreUnreachableError: When rclone ends or stays silent before it listens.
        """
        password = secrets.token_urlsafe(32)
        # The user and the password travel in rclone's own variables, so no other program of
        # the computer reads them from the list of running processes.
        environment = {**os.environ, "RCLONE_RC_USER": _USER, "RCLONE_RC_PASS": password}
        arguments = [
            str(self._binary),
            "rcd",
            f"--rc-addr={_HOST}:0",
            "--rc-serve",
            f"--config={self._config}",
            "--log-level=NOTICE",
        ]
        self._process = subprocess.Popen(  # noqa: S603  # nosec B603  # PACHA's own binary, no shell.
            arguments,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        lines: queue.Queue[str | None] = queue.Queue()
        # A thread reads rclone's log for as long as rclone runs, so the pipe never fills and
        # stops rclone; the queue lets the start wait for the listening line until a deadline.
        self._reader = threading.Thread(
            target=_read_lines, args=(self._process.stderr, lines), daemon=True
        )
        self._reader.start()
        address = _wait_for_address(lines, self._start_timeout)
        if address is None:
            self._stop()
            message = f"rclone did not start its remote control within {self._start_timeout} s"
            raise CloudStoreUnreachableError(message)
        self._control = RcloneControl(address, password)
        return self._control

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Ask the daemon to quit, and end it when it does not."""
        self._stop()

    def _stop(self) -> None:
        process = self._process
        if process is None:
            return
        if self._control is not None:
            # A daemon that cannot answer is ended below all the same.
            with contextlib.suppress(CloudStoreError):
                self._control.call("core/quit", {})
        try:
            process.wait(timeout=self._stop_timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        # The reader ends at the end of rclone's log, and only then may the pipe close.
        if self._reader is not None:
            self._reader.join()
        if process.stderr is not None:
            process.stderr.close()
        self._process = None
        self._reader = None
        self._control = None


class RcloneStore(CloudStore):
    """The cloud store's files, read and written through rclone's remote control (D-263)."""

    def __init__(self, control: RcloneControl, remote: str) -> None:
        """Point the store at a remote.

        Args:
            control: The control of a running daemon.
            remote: rclone's name of the store's root: a configured remote with its folder,
                such as «pacha-drive:Organisation», or a local folder in the tests.
        """
        self._control = control
        self._remote = remote

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Args:
            path: The file's path from the store's root.
            content: The file's bytes.
        """
        folder, _, name = path.rpartition("/")
        self._control.upload(self._remote, folder, name, content)

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Args:
            path: The file's path from the store's root.

        Returns:
            The file's bytes.
        """
        return self._control.download(self._remote, path)

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, at any depth, ordered by path.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            Each file with its path and size; none when the folder is missing.

        Raises:
            CloudStoreError: When rclone answers with a listing that it does not document.
        """
        params = {
            "fs": self._remote,
            "remote": folder,
            "opt": {"recurse": True, "filesOnly": True},
        }
        try:
            reply = self._control.call("operations/list", params)
        except StoredFileMissingError:
            return []
        try:
            listing = _Listing.model_validate(reply)
        except ValidationError as error:
            message = f"rclone listed {folder} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        return sorted(
            (StoredFile(path=item.path, size=item.size) for item in listing.items),
            key=lambda stored: stored.path,
        )

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Args:
            path: The file's path from the store's root.
        """
        self._control.call("operations/deletefile", {"fs": self._remote, "remote": path})


class RcloneStorageProvider(StorageProviderPort):
    """Serves StorageProviderPort over the cloud store's files, as its anticorruption layer.

    The port keeps the storage provider's words out of the domain classes (D-176). Each method
    translates one step of an operation into files of the cloud store, so the task that builds
    an operation gives its step's method a body; a method without one raises.
    """

    def __init__(self, store: CloudStore, folders: Sequence[str]) -> None:
        """Serve the port over a store.

        Args:
            store: The cloud store's files.
            folders: The organisation's folders that this computer synchronises, each by the
                text that the storage gives it (D-354, D-955).
        """
        self._store = store
        self._folders = tuple(folders)

    def files_of_key(self, this_key: ComputerKeyId) -> list[SentFile]:
        """Waits for the task of synchronise, step 2.

        UC-10 E21 takes a file's computer from its signed first line, never from its name, so
        that task reads the line through the Rust check of a record file (D-1046).
        """
        raise NotImplementedError

    def write_person_file(self, person: PersonId, full_name: str, display_name: str) -> None:
        """Waits for the task of sign_up, step 10."""
        raise NotImplementedError

    def create_folders(self, place: StoragePlaceId, name: str) -> None:
        """Waits for the task of found_organisation, step 10."""
        raise NotImplementedError

    def write_person_files(self, person: PersonId) -> None:
        """Waits for the task of found_organisation, step 11."""
        raise NotImplementedError

    def send(self, file: RecordFile) -> None:
        """Waits for the task of synchronise, step 9."""
        raise NotImplementedError

    def receive_files(self) -> list[Record]:
        """Waits for the task of synchronise, step 11."""
        raise NotImplementedError

    def write_bundle(self, bundle: Bundle) -> None:
        """Waits for the task of pack_bundles, step 5."""
        raise NotImplementedError

    def folders_shared_with(self, storage_account: StorageAccountId) -> list[SharedFolder]:
        """Waits for the task of list_organisations_found, step 2."""
        raise NotImplementedError

    def folder_at(self, drive_folder: DriveFolder) -> SharedFolder | None:
        """Waits for the task of get_organisation_in_folder, step 2."""
        raise NotImplementedError

    def check_client(self, storage: StorageProvider, client: StorageClient) -> ClientCheck:
        """Waits for the task of get_client_check, step 2."""
        raise NotImplementedError

    def signed_in_account(
        self, storage: StorageProvider, client: StorageClient
    ) -> StorageAccountId:
        """Waits for the task of get_storage_account, step 2."""
        raise NotImplementedError

    def places_for(self, access: StorageAccess) -> list[StoragePlace]:
        """Waits for the task of list_storage_places, step 2."""
        raise NotImplementedError

    def access_reach(self, storage: StorageProvider) -> AccessReach:
        """Waits for the task of get_access_reach, step 2."""
        raise NotImplementedError

    def connection_state(self, storage: StorageProvider) -> ConnectionState:
        """Waits for the task of get_connection_state, step 2."""
        raise NotImplementedError

    def folder_named(self, place: StoragePlaceId, organisation_name: str) -> SharedFolder | None:
        """Waits for the task of get_folder_check, step 2."""
        raise NotImplementedError

    def sharing_lock_of(self, organisation: OrganisationId) -> str:
        """Waits for the task of get_founding_summary, step 3."""
        raise NotImplementedError

    def size_to_receive(self, member: PersonId) -> DiskSpace:
        """Waits for the task of get_first_synchronisation_plan, step 3."""
        raise NotImplementedError


class _ListedItem(BaseModel):
    """One file of rclone's listing; rclone adds fields that PACHA does not read."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    path: str = Field(alias="Path")
    size: int = Field(alias="Size")


class _Listing(BaseModel):
    """The answer of rclone's «operations/list»."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[_ListedItem] = Field(alias="list")


def _wait_for_address(lines: "queue.Queue[str | None]", timeout: float) -> str | None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            line = lines.get(timeout=max(deadline - time.monotonic(), 0.0))
        except queue.Empty:
            return None
        if line is None:
            return None
        match = _LISTENING.search(line)
        if match is not None:
            return match.group(1)


def _read_lines(stream: IO[str] | None, lines: "queue.Queue[str | None]") -> None:
    for line in stream or ():
        lines.put(line)
    lines.put(None)


def _error_text(answer: requests.Response) -> str:
    try:
        reply: object = answer.json()
    except requests.JSONDecodeError:
        return answer.text
    if isinstance(reply, dict) and isinstance(reply.get("error"), str):
        return str(reply["error"])
    return answer.text
