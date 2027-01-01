"""The adapters that reach the cloud store through rclone's remote control (D-263, D-1050).

rclone is PACHA's single connection to the cloud store, so PACHA starts it as a daemon on the
loopback address and commands it over its local HTTP interface, one call per act (D-264).
requests makes these calls, as it makes all of PACHA's own HTTP calls (D-1051). A password made
for each start keeps other programs of the computer from driving it, as the launch key keeps
them from the local API (S9 of D-1061).
"""

# pylint: disable=too-many-lines  # The storage adapter serves every method of its port.

import contextlib
import datetime as dt
import hmac
import os
import queue
import re
import secrets
import subprocess  # nosec B404  # PACHA runs its own rclone binary, with no shell (D-263).
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from json import dumps, loads
from pathlib import Path
from types import TracebackType
from typing import IO, Final
from urllib.parse import quote
from uuid import UUID

import requests
from pydantic import ValidationError

from pacha.shared_kernel.dtos import (
    AccessReach,
    ClientCheck,
    ConnectionState,
    DiskSpace,
    SharedFolder,
    StorageAccess,
    StorageClient,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import SentFile
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.first_download import FirstDownload, RclonePace
from pacha.synchronisation.adapters.folder_access import DrivePermissions
from pacha.synchronisation.adapters.folder_lookup import (
    drive_folder_reading,
    folder_in_place,
    path_in,
)
from pacha.synchronisation.adapters.network_drives import (
    DrivePlaces,
    SystemNetworkDrives,
)
from pacha.synchronisation.adapters.rclone_replies import FolderListing, FsInfo, Listing
from pacha.synchronisation.adapters.shared_folder_search import SharedFolderSearch
from pacha.synchronisation.adapters.store_replies import error_of
from pacha.synchronisation.adapters.web_accesses import FolderAccesses
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    PEOPLE_FOLDER,
    SHARED_FOLDER,
    Bundle,
    ContactFingerprint,
    DriveFolder,
    RecordFile,
    folder_name_of,
)
from pacha.synchronisation.folder_paths import FolderPaths, WholeFolder, paths_through
from pacha.synchronisation.founder_files import commitment_in
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderFound,
    ListingOccasion,
    NetworkDrives,
    OrganisationFolderStore,
    PersonFileMatch,
    PersonFiles,
    SharedFolderReading,
    SharingLock,
    StorageProviderPort,
    StoredFile,
    StoredFileMissingError,
)


def _folder_path(place: StoragePlaceId, organisation_name: str) -> str:
    """Join the place and the organisation's folder name into a path from the store's root."""
    return path_in(place, folder_name_of(organisation_name))


def _json_bytes(content: Mapping[str, object]) -> bytes:
    """Write a small file's JSON in UTF-8, with its keys in a fixed order."""
    return dumps(content, sort_keys=True, ensure_ascii=False).encode()


def _person_file_name(folder: str, person: PersonId) -> str:
    """Name a person's file in one of the organisation's folders, such as «shared»."""
    return f"{folder}/{PEOPLE_FOLDER}/{person}.json"


def _fingerprint_fields(fingerprint: ContactFingerprint) -> dict[str, object]:
    """Write a contact's fingerprint as the fields of the shared person file.

    The salt and the setting stay beside the digest, since no other computer can recompute the
    digest without them (D-991).
    """
    return {
        "algorithm": "argon2id",
        "salt": fingerprint.salt.hex(),
        "digest": fingerprint.digest.hex(),
        "memory_kib": fingerprint.memory_kib,
        "iterations": fingerprint.iterations,
        "lanes": fingerprint.lanes,
    }


def _shared_file(files: PersonFiles) -> dict[str, object]:
    """Write what a person's file in the shared folder holds: names and a contact fingerprint."""
    fingerprint = None if files.contact is None else ContactFingerprint.create(files.contact)
    return {
        "person": str(files.person),
        "full_name": files.full_name,
        "display_name": files.display_name,
        "contact_fingerprint": None if fingerprint is None else _fingerprint_fields(fingerprint),
    }


# The errors that reading a shared person file raises when the file is not what PACHA writes. A
# file of lists nested by the thousand raises RecursionError, which is no ValueError.
_PERSON_FILE_ERRORS: Final = (KeyError, TypeError, ValueError, RecursionError)


def _person_matching(content: bytes, storage_account: StorageAccountId) -> PersonFileMatch | None:
    """Tell whom a shared person file names when its fingerprint hides the account, else None.

    Any member can write the shared folder, so a file that is not what the founding writes gives
    no match instead of stopping the sign-up of everyone who comes after it. The computation uses
    PACHA's own cost and only the file's salt, since a file that named its own memory could make
    every sign-up spend it (D-991). A blank or missing full name leaves the match unnamed (D-811).
    """
    try:
        fields = loads(content.decode())
        hidden = fields["contact_fingerprint"]
        if hidden is None:
            return None
        digest = bytes.fromhex(hidden["digest"])
        guess = ContactFingerprint.of(storage_account, bytes.fromhex(hidden["salt"]))
        person = _person_of(fields)
    except _PERSON_FILE_ERRORS:
        return None
    written = fields.get("full_name")
    full_name = written if isinstance(written, str) and written.strip() else None
    return PersonFileMatch(person, full_name) if hmac.compare_digest(guess.digest, digest) else None


def _person_shown_as(content: bytes, display_name: str) -> PersonId | None:
    """Tell whom a shared person file names when it holds the display name, else None.

    A file that is not what PACHA writes gives nobody, for the reason that ``_person_matching``
    states.
    """
    try:
        fields = loads(content.decode())
        return _person_of(fields) if fields["display_name"] == display_name else None
    except _PERSON_FILE_ERRORS:
        return None


def _person_of(fields: Mapping[str, object]) -> PersonId:
    """Read whom a shared person file names.

    Raises:
        KeyError: When the file names nobody.
        ValueError: When the name is no identifier. A number is read as text first, since
            ``UUID`` fails on a number with an error that no caller expects from a file.
    """
    return PersonId(UUID(str(fields["person"])))


_HOST: Final = "127.0.0.1"
_USER: Final = "pacha"
# rclone finds its own configuration folder and its cache through these variables, which point
# into the person's home folder. The daemon leaves them out, so both follow the home that it
# sets (D-263).
_HOME_VARIABLES: Final = frozenset({"XDG_CONFIG_HOME", "XDG_CACHE_HOME"})
# rclone logs this line once its remote control listens; the port is the one the system chose.
_LISTENING: Final = re.compile(r"Serving remote control on (http://127\.0\.0\.1:\d+/)")
_NOT_FOUND: Final = 404
_LEFT_OUT: Final = "an answer left out here"
# One mebibyte keeps a large file out of memory and still reports a copy's progress often.
_DOWNLOAD_CHUNK: Final = 1_048_576
# rclone's name for «editors can share» in the metadata of a Google Drive folder. A storage that
# lists the name among its writable metadata allows PACHA to switch the setting off (D-357).
_EDITORS_CAN_SHARE: Final = "writers-can-share"
_NO_WEB_STORAGE: Final = "PACHA runs no rclone on this computer, so it reaches no web storage"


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
        self._password = password
        self._session = session or requests.Session()
        self._session.auth = (_USER, password)
        self._timeout = timeout

    @property
    def address(self) -> str:
        """The daemon's address, ending in «/»."""
        return self._address

    def giving_up_after(self, seconds: float) -> "RcloneControl":
        """Give a control of the same daemon that waits less for each answer.

        An upload of a large file needs minutes, while a person who signs in waits before her
        screen.

        Args:
            seconds: The seconds to wait for each answer.

        Returns:
            The control, with an HTTP session of its own.
        """
        return RcloneControl(self._address, self._password, timeout=seconds)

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
        answer = self._send("POST", command, json=dict(params))
        try:
            reply: object = answer.json()
        except requests.JSONDecodeError as error:
            # A proxy or another program on rclone's port answers in its own form, which must
            # reach the caller as the cloud store's failure, as the port promises (D-263).
            shown = _shown(command, answer.text)
            message = f"rclone answered {command} with a body that is not JSON: {shown}"
            raise CloudStoreError(message) from error
        if not isinstance(reply, dict):
            message = f"rclone answered {command} with {_shown(command, reply)}, not a JSON object"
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
            "operations/uploadfile",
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
        return self._send("GET", _served(fs, path)).content

    @contextlib.contextmanager
    def downloading(self, fs: str, path: str) -> Iterator[Iterator[bytes]]:
        """Read a file of a remote in chunks, through the files that the daemon serves.

        An installer is too large to hold in memory, and the caller may stop the copy between
        two chunks, so the bytes come as they arrive. Leaving the with block closes the
        connection, whether the file ended or not.

        Args:
            fs: rclone's name of the store's root.
            path: The file's path from that root.

        Yields:
            The file's bytes, one chunk after another.

        Raises:
            CloudStoreUnreachableError: When the daemon does not answer, or stops answering
                between two chunks.
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When rclone reports another failure.
        """
        answer = self._send("GET", _served(fs, path), stream=True)
        with contextlib.closing(answer):
            yield self._chunks_of(answer)

    def _chunks_of(self, answer: requests.Response) -> Iterator[bytes]:
        # A connection that breaks between two chunks reaches the caller as the store's failure,
        # as a refused request does.
        try:
            yield from answer.iter_content(_DOWNLOAD_CHUNK)
        except requests.RequestException as error:
            message = f"rclone's remote control stopped answering at {self._address}: {error}"
            raise CloudStoreUnreachableError(message) from error

    def _send(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per HTTP request part.
        self,
        method: str,
        resource: str,
        *,
        json: dict[str, object] | None = None,
        params: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes]] | None = None,
        stream: bool = False,
    ) -> requests.Response:
        url = self._address + resource
        try:
            answer = self._session.request(
                method,
                url,
                json=json,
                params=params,
                files=files,
                timeout=self._timeout,
                stream=stream,
            )
        except requests.RequestException as error:
            message = f"rclone's remote control did not answer at {self._address}: {error}"
            raise CloudStoreUnreachableError(message) from error
        if answer.ok:
            return answer
        text = _error_text(resource, answer)
        if answer.status_code == _NOT_FOUND:
            raise StoredFileMissingError(text)
        message = f"rclone refused {method} {url} with status {answer.status_code}: {text}"
        raise error_of(text)(message)


class RcloneDaemon:
    """Runs rclone's remote control as a child process for as long as a with block lasts.

    The daemon listens on the loopback address at a port that the system chooses, so two
    starts never collide (D-1119). The daemon reads the remotes, with their sign-ins, from
    PACHA's own rclone configuration file (D-772), and the folder of that file is rclone's home
    folder (D-263).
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
            CloudStoreUnreachableError: When rclone ends or stays silent before it listens; the
                message says which, and gives the code of an rclone that ended.
        """
        password = secrets.token_urlsafe(32)
        environment = _daemon_environment(os.environ, self._config.parent, password)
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
        process = self._process
        start = _wait_for_address(lines, self._start_timeout)
        if start.address is None:
            self._stop()
            # The message leaves out rclone's own log lines, since an error in the file of
            # sign-ins could repeat a token there, and no log may hold a key (QA-0).
            if start.ended:
                message = f"rclone ended with code {process.returncode} before it listened"
            else:
                message = (
                    f"rclone did not start its remote control within {self._start_timeout} s, "
                    "although it kept running"
                )
            raise CloudStoreUnreachableError(message)
        self._control = RcloneControl(start.address, password)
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
            listing = Listing.model_validate(reply)
        except ValidationError as error:
            message = f"rclone listed {folder} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        return sorted(
            (StoredFile(path=item.path, size=item.size) for item in listing.items),
            key=lambda stored: stored.path,
        )

    def list_folders(self, folder: str) -> list[str]:
        """Give the names of the folders directly inside a folder, in order.

        Args:
            folder: The folder's path from the store's root; empty for the root itself.

        Returns:
            The names, without the folder's path.

        Raises:
            StoredFileMissingError: When no folder lies at the path.
            CloudStoreError: When rclone answers with a listing that it does not document.
        """
        params = {"fs": self._remote, "remote": folder, "opt": {"dirsOnly": True}}
        reply = self._control.call("operations/list", params)
        try:
            listing = FolderListing.model_validate(reply)
        except ValidationError as error:
            message = (
                f"rclone listed the folders of {folder} in a form PACHA does not read: {error}"
            )
            raise CloudStoreError(message) from error
        return sorted(item.name for item in listing.items)

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Args:
            path: The file's path from the store's root.
        """
        self._control.call("operations/deletefile", {"fs": self._remote, "remote": path})

    def make_folder(self, path: str) -> None:
        """Create a folder, with the folders above it; a folder that exists stays as it is.

        Args:
            path: The folder's path from the store's root.
        """
        self._control.call("operations/mkdir", {"fs": self._remote, "remote": path})

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a folder of each name under a parent, with «editors can share» off where allowed.

        A storage that lists «writers-can-share» among its writable metadata, as Google Drive
        does, receives the folders through a copy of empty folders that sets the metadata:
        rclone's «mkdir» ignores metadata, while «copy» with its empty-folder option sets it on
        each folder that it creates (D-357). Any other storage receives plain folders. The call
        is a copy and never a sync, so a folder that exists keeps everything in it.

        Args:
            parent: The path of the folder that holds the new ones, from the store's root; it is
                created too.
            names: The names of the new folders, one level each.

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """
        if not self._allows_the_setting():
            for name in names:
                self.make_folder(f"{parent}/{name}")
            return
        with tempfile.TemporaryDirectory() as source:
            for name in names:
                (Path(source) / name).mkdir()
            self._control.call(
                "sync/copy",
                {
                    "srcFs": source,
                    "dstFs": self._remote_path(parent),
                    "createEmptySrcDirs": True,
                    "_config": {"Metadata": True, "MetadataSet": {_EDITORS_CAN_SHARE: "false"}},
                },
            )

    def _allows_the_setting(self) -> bool:
        reply = self._control.call("operations/fsinfo", {"fs": self._remote})
        try:
            info = FsInfo.model_validate(reply)
        except ValidationError as error:
            message = f"rclone described {self._remote} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        if info.metadata_info is None:
            return False
        item = info.metadata_info.system.get(_EDITORS_CAN_SHARE)
        return item is not None and not item.read_only

    def _remote_path(self, path: str) -> str:
        # rclone names a folder of a remote «remote:path» or «/folder/path». A remote name that
        # ends in a colon or a slash, such as «pacha-drive:» or «/store/», takes the path
        # directly; any other name, such as «pacha-drive:Org», takes a slash first.
        separator = "" if self._remote.endswith((":", "/")) else "/"
        return f"{self._remote}{separator}{path}"

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it; a folder that does not exist stays absent.

        Args:
            path: The folder's path from the store's root.
        """
        try:
            self._control.call("operations/purge", {"fs": self._remote, "remote": path})
        except StoredFileMissingError:
            return
        except CloudStoreError:
            # rclone answers a purge of a missing folder as a failure, in words that differ by
            # storage, so the listing of the parent decides whether the folder was ever there.
            if self._folder_exists(path):
                raise

    def _folder_exists(self, path: str) -> bool:
        parent, _, name = path.rpartition("/")
        params = {"fs": self._remote, "remote": parent, "opt": {"dirsOnly": True}}
        try:
            reply = self._control.call("operations/list", params)
        except StoredFileMissingError:
            return False
        listed = reply.get("list")
        return isinstance(listed, list) and any(
            isinstance(item, dict) and item.get("Name") == name for item in listed
        )


@dataclass(frozen=True, slots=True)
class _EnteredFolder:
    """The organisation's folder that the form of a sign-up, or the sign-up itself, entered.

    ``write_person_file`` keeps it for a later start, so a form that she leaves keeps nothing.

    Attributes:
        paths: Where this computer reaches the organisation's folders.
        storage: The storage that holds the folder.
        founder_key: The public part of the first trusted key of the folder's founding record.
    """

    paths: FolderPaths
    storage: StorageKind
    founder_key: bytes


# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The adapter serves each method of its port, each with its own part.
class RcloneStorageProvider(StorageProviderPort):
    """Serves StorageProviderPort over the cloud store's files, as its anticorruption layer.

    The port keeps the storage provider's words out of the domain classes (D-176). Each method
    translates one step of an operation into files of the cloud store, so the task that builds
    an operation gives its step's method a body; a method without one raises.
    """

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each part it serves from.
        self,
        store: CloudStore,
        folders: Sequence[str],
        *,
        organisation: FolderPaths | None = None,
        drives: NetworkDrives | None = None,
        kept: OrganisationFolderStore | None = None,
        web: WebAccounts | None = None,
        search: SharedFolderSearch | None = None,
        accesses_at: Callable[[str], FolderAccesses] | None = None,
        first_download: FirstDownload | None = None,
    ) -> None:
        """Serve the port over a store.

        Args:
            store: The cloud store's files.
            folders: The organisation's folders that this computer synchronises, each by its
                path from the store's root (D-354, D-955).
            organisation: Where this computer reaches the organisation's folders. A founding on
                this computer sets it, and the form of a sign-up and the sign-up set it through
                ``enter_shared_folder``. A person file without it has no place to go.
            drives: The network drives of this computer; the operating system's by default.
            kept: Where the folder's path and storage outlive a restart; None keeps the path in
                memory only.
            web: The accounts of Google Drive and OneDrive; None on a computer without rclone,
                where nobody signs in to them.
            search: Lists the folders that a web storage shares with a person; None on a computer
                without rclone.
            accesses_at: Gives who can open the folder at a path of a web storage; None on a
                computer without rclone.
            first_download: Sizes and times what a new computer downloads; by default, one that
                knows no measured download and times a file itself.
        """
        self._store = store
        self._folders = tuple(folders)
        self._organisation = organisation
        self._kept = kept
        self._entered: _EnteredFolder | None = None
        self._network = DrivePlaces(store, SystemNetworkDrives() if drives is None else drives)
        self._permissions = DrivePermissions()
        self._web = WebAccounts(None) if web is None else web
        self._search = search
        self._accesses_at = accesses_at
        self._first_download = first_download or FirstDownload(
            store, RclonePace(None), MonotonicStopwatch()
        )

    def files_of_key(self, this_key: ComputerKeyId) -> list[SentFile]:
        """Waits for the task of synchronise, step 2.

        UC-10 E21 takes a file's computer from its signed first line, never from its name, so
        that task reads the line through the Rust check of a record file (D-1046).
        """
        raise NotImplementedError

    def enter_shared_folder(
        self, shared: SharedFolder, storage: StorageKind, founder_key: bytes
    ) -> None:
        """Take the organisation's folder from its shared folder, for a computer that joins.

        The folder, its storage and the key stay in memory until ``write_person_file`` keeps them,
        so a form that she leaves, or a sign-up that PACHA refuses, such as one with a display
        name in use, leaves no folder for a later start (UC-44 V2, E6, D-361).

        Args:
            shared: The organisation's shared folder. Its path from the store's root ends in the
                folder's own name, as in «mnt/office/Proyectos/PACHA · X/shared», or for a lone
                folder in the storage's identifier (``paths_through``).
            storage: The storage that holds the folder.
            founder_key: The public part of the first trusted key of the folder's founding record.
        """
        self._organisation = paths_through(shared.folder)
        self._entered = _EnteredFolder(self._organisation, storage, founder_key)

    def write_person_file(self, files: PersonFiles) -> None:
        """Write the person's file in the shared folder of the organisation's folder.

        The file holds what the founding writes into it: her names and the fingerprint of her
        contact, under a salt of her own (D-770, D-933, D-991). A person who signs up writes her
        file again with her display name, and the new fingerprint matches the same contact.

        Args:
            files: What the file holds.

        Raises:
            CloudStoreError: When the store refuses or does not answer, or no organisation folder
                is known.
        """
        self._store.write_file(
            self._path_of(_person_file_name(SHARED_FOLDER, files.person)),
            _json_bytes(_shared_file(files)),
        )
        # A sign-up writes the person file before its records, so a computer that joins keeps its
        # folder here before any record waits for it, and a restart finds it (D-361). The row is
        # written even over the same path, since an earlier attempt may have read another founding
        # record there. A computer that founded, or that restarted since its sign-up, entered no
        # folder, and its row stands already.
        if self._kept is not None and self._entered is not None:
            entered = self._entered
            self._kept.keep(entered.paths, entered.storage, entered.founder_key)

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Write the person's contact into her file in the coordinators' folder.

        Args:
            person: The person whose file it is.
            contact: How to reach her.

        Raises:
            CloudStoreError: When the store refuses or does not answer, or this computer knows no
                coordinators' folder of the organisation.
        """
        self._store.write_file(
            self._path_of(_person_file_name(COORDINATORS_FOLDER, person)),
            _json_bytes({"person": str(person), "contact": contact}),
        )

    def people_of_account(self, storage_account: StorageAccountId) -> Iterator[PersonFileMatch]:
        """Yield each person whose shared file holds the fingerprint of the account.

        Each file costs one slow Argon2id computation, so the cost grows with the people of the
        organisation, a few dozen; the fingerprint is slow on purpose (D-991). The adapter reads
        the next file only when the caller asks for the next match.

        Args:
            storage_account: The storage account that signs up.

        Yields:
            Each matching person in the order of the file names, with her file's name.

        Raises:
            CloudStoreError: When the store did not answer, or no organisation folder is known.
        """
        for content in self._shared_person_files():
            person = _person_matching(content, storage_account)
            if person is not None:
                yield person

    def people_with_display_name(self, display_name: str) -> Iterator[PersonId]:
        """Yield each person whose shared file holds the display name (UC-44 E6).

        Args:
            display_name: The display name as the person who signs up wrote it.

        Yields:
            Each person whose file holds exactly that name, in the order of the file names.

        Raises:
            CloudStoreError: When the store did not answer, or no organisation folder is known.
        """
        for content in self._shared_person_files():
            person = _person_shown_as(content, display_name)
            if person is not None:
                yield person

    def _shared_person_files(self) -> Iterator[bytes]:
        """Read the shared person files one at a time, as the caller asks for the next."""
        shared = self._path_of(f"{SHARED_FOLDER}/{PEOPLE_FOLDER}")
        for stored in self._store.list_files(shared):
            yield self._store.read_file(stored.path)

    def _paths(self) -> FolderPaths:
        """Give the organisation's folders, or fail where this adapter has not learned them."""
        if self._organisation is None:
            message = "this adapter knows no folder of the organisation yet"
            raise CloudStoreError(message)
        return self._organisation

    def _path_of(self, name: str) -> str:
        """Give the path of something in the organisation's folders, such as «shared/people»."""
        path = self._paths().path_of(name)
        if path is None:
            message = f"the storage shares no folder with this person that holds {name!r}"
            raise CloudStoreError(message)
        return path

    def create_folders(self, place: StoragePlaceId, name: str) -> None:
        """Create «PACHA · name» in the place, with the shared and the coordinators' folder in it.

        The folders are the two of D-354 (D-779). Where the storage allows it, the store also
        switches off «editors can share» on both folders, so that a member with edit rights
        cannot share them (D-357, D-933). On Google Drive it sets rclone's «writers-can-share»
        metadata through a copy of the two folders. The tests check the call that the store
        sends and that rclone accepts it on a local remote; no test reaches a real Drive, so the
        effect there stays unconfirmed until a test account on Google Drive exists. This method
        tells the founder nothing about a storage that refuses the setting, since the founding
        summary reads that state (get_founding_summary).

        Args:
            place: The place that the founder picked, as the storage gives it; for this adapter a
                path from the store's root, empty for the root itself.
            name: The organisation's name.

        Raises:
            CloudStoreError: When the store refuses or does not answer.
        """
        founded = WholeFolder(_folder_path(place, name))
        self._store.make_folders(founded.path, (SHARED_FOLDER, COORDINATORS_FOLDER))
        self._found_in(founded)

    def write_person_files(
        self,
        place: StoragePlaceId,
        organisation_name: str,
        files: PersonFiles,
        storage: StorageKind,
    ) -> None:
        """Write the person's file in the shared folder and her contact in the coordinators' folder.

        The shared file holds her names and the fingerprint of her contact, so any member can
        tell that a contact was given without reading it. The fingerprint carries a salt of the
        person's own and comes from Argon2id, so that no member can test a guessed address
        against it (D-770, D-933, D-991). Each file is one unsigned version without a number,
        where D-770 asks for signed versions and D-884 for numbered ones; the task that first
        rewrites a person file builds both with the record of the file's number.

        Args:
            place: The place of the organisation's folder.
            organisation_name: The organisation's name, which names the folder.
            files: What the two files hold.
            storage: The storage that the founder chose, which a later start finds beside the
                folder's path.

        Raises:
            CloudStoreError: When the store refuses or does not answer.
        """
        founded = WholeFolder(_folder_path(place, organisation_name))
        self._store.write_file(
            founded.path_of(_person_file_name(SHARED_FOLDER, files.person)),
            _json_bytes(_shared_file(files)),
        )
        coordinators = {"person": str(files.person), "contact": files.contact}
        self._store.write_file(
            founded.path_of(_person_file_name(COORDINATORS_FOLDER, files.person)),
            _json_bytes(coordinators),
        )
        self._found_in(founded)
        # The files reached the folder, so a later start finds it (D-361).
        if self._kept is not None:
            self._kept.keep(founded, storage)

    def _found_in(self, founded: WholeFolder) -> None:
        """Take the folder of a founding, in place of one that a form or a sign-up had entered."""
        self._organisation = founded
        self._entered = None

    def holds_only_files_of(
        self, place: StoragePlaceId, organisation_name: str, person: PersonId
    ) -> bool:
        """Tell whether the organisation's folder holds nothing beyond one founder's two files.

        A folder that holds only the founder's two person files, or no file at all, is a folder of
        a founding that failed, which PACHA may remove. Any other file shows that another computer
        founded an organisation there since, and its folder must stay. A founding that has made
        its folders and not yet written its files looks like a failed one, so the check cannot
        tell that moment apart.

        Args:
            place: The place of the organisation's folder.
            organisation_name: The organisation's name, which names the folder.
            person: The founder, whose two person files may stand in the folder.

        Returns:
            True when no file lies in the folder except the founder's two person files, which
            includes a folder that does not exist.

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """
        founded = WholeFolder(_folder_path(place, organisation_name))
        founders = {
            founded.path_of(_person_file_name(folder, person))
            for folder in (SHARED_FOLDER, COORDINATORS_FOLDER)
        }
        return {stored.path for stored in self._store.list_files(founded.path)} <= founders

    def remove_folders(self, place: StoragePlaceId, organisation_name: str) -> None:
        """Remove «PACHA · name» with everything in it, as a failed founding requires (UC-46 E4).

        Args:
            place: The place of the organisation's folder.
            organisation_name: The organisation's name, which names the folder.

        Raises:
            CloudStoreError: When the store refuses or does not answer.
        """
        failed = WholeFolder(_folder_path(place, organisation_name))
        # The kept path goes first, so a store that never answers leaves no later start with it.
        if self._kept is not None and self._kept.last() == failed:
            self._kept.forget()
        self._store.remove_folder(failed.path)

    def send(self, file: RecordFile) -> None:
        """Waits for the task of synchronise, step 9."""
        raise NotImplementedError

    def receive_files(self) -> list[Record]:
        """Waits for the task of synchronise, step 11."""
        raise NotImplementedError

    def write_bundle(self, bundle: Bundle) -> None:
        """Unused: ``Bundling.pack`` writes each bundle through ``CloudStore.write_file``."""
        raise NotImplementedError

    def folders_shared_with(
        self, storage_account: StorageAccountId, occasion: ListingOccasion
    ) -> list[SharedFolderReading]:
        """List the folders that may hold an organisation through ``SharedFolderSearch``.

        Raises:
            CloudStoreError: When the storage did not answer, or this computer runs no rclone.
        """
        if self._search is None:
            message = "PACHA runs no rclone on this computer, so no storage lists its folders"
            raise CloudStoreError(message)
        kept = None if self._kept is None else self._kept.last()
        return self._search.folders_shared_with(storage_account, occasion, kept)

    def folder_at(self, drive_folder: DriveFolder) -> SharedFolderReading | None:
        """Open the organisation's folder on a network drive through ``drive_folder_reading``."""
        return drive_folder_reading(self._store, self._network, drive_folder)

    def commitment_text_in(
        self, shared: SharedFolder, organisation: OrganisationId, founder_key: bytes
    ) -> str:
        """Read the commitment from the founder's first record files through ``commitment_in``."""
        return commitment_in(self._store, shared.folder, organisation, founder_key)

    def check_client(self, storage: StorageKind, client: StorageClient) -> ClientCheck:
        """Ask Google or Microsoft about the client, as ``WebAccounts`` does.

        Args:
            storage: The storage; a network drive has no client (TC-9).
            client: The client that the founder pasted (D-772).

        Returns:
            The problems found, and the console page that mends the first (UC-46 E11.1).

        Raises:
            CloudStoreError: When the storage did not answer, or with something that PACHA does not
                know.
        """
        return self._web.client_check(storage, client)

    def signed_in_account(self, storage: StorageKind, client: StorageClient) -> StorageAccountId:
        """Sign the person in to Google Drive or OneDrive, as ``WebAccounts`` does.

        Args:
            storage: The storage; a network drive has no accounts (TC-9).
            client: The organisation's own client (D-772).

        Returns:
            The account, as the storage reports it (D-361).

        Raises:
            SignInRefusedError: When the storage gives no account (UC-46 E9).
            ClientNotRecognisedError: When the storage does not accept the client (UC-46 E11).
            ProgramInterfaceNotSwitchedOnError: When nobody switched the storage's interface for
                programs on for the client (UC-46 E11).
            CloudStoreError: When the storage did not answer, or refuses the sign-in for another
                reason.
        """
        return self._web.signed_in_account(storage, client)

    def forget_account(self, storage: StorageKind, account: StorageAccountId) -> None:
        """Remove the account's sign-in from this computer, as ``WebAccounts`` does.

        Args:
            storage: The storage.
            account: The account whose sign-in PACHA refused (UC-46 E13).

        Raises:
            CloudStoreError: When rclone did not answer.
        """
        self._web.forget_account(storage, account)

    def places_for(self, access: StorageAccess) -> list[StoragePlace]:
        """List the drives of a signed-in account, or the folders inside each network drive.

        The login of the access is PACHA's own user name and password for a storage without
        accounts (TC-9). The drive never asks for it, so it reaches no call of rclone, no log and
        no file (D-812).

        Args:
            access: The storage, with the account or the login that the founder gave.

        Returns:
            Each drive of the account, as ``WebAccounts`` lists it, or each folder inside a
            network drive by its path, as ``DrivePlaces`` reads it.

        Raises:
            CloudStoreError: When the storage did not answer, nobody signed in with the account,
                or the computer has network drives and none answers (UC-46 E3).
        """
        if access.storage is StorageKind.NETWORK_DRIVE:
            return self._network.places()
        return self._web.places_for(access.storage, access.account)

    def access_reach(self, storage: StorageKind) -> AccessReach:
        """Give the storage's own words for the access that PACHA asks (UC-46 E9.1).

        Args:
            storage: Google Drive or OneDrive.

        Returns:
            The words, whether an administrator blocked the last sign-in, and whether a full
            Google client may have ended it (UC-44 E14).

        Raises:
            CloudStoreError: When the storage is a network drive, which asks for no access.
        """
        return self._web.access_reach(storage)

    def connection_state(self, storage: StorageKind) -> ConnectionState:
        """Test the network and the storage's service (UC-46 E3).

        Args:
            storage: The storage to test.

        Returns:
            Each of the two apart for a web storage, as ``WebAccounts`` tests them. For a network
            drive, the same answer for both, as ``DrivePlaces`` reads it.
        """
        if storage is StorageKind.NETWORK_DRIVE:
            return self._network.connection_state()
        return self._web.connection_state(storage)

    def folder_named(self, place: StoragePlaceId, organisation_name: str) -> FolderFound | None:
        """Find «PACHA · name» in the place and read the founding record of its shared folder.

        ``folder_in_place`` holds the rule, which serves every storage through the cloud store.

        Args:
            place: The place that the founder picked, as ``places_for`` gives it.
            organisation_name: The organisation's name, which names the folder (D-779).

        Returns:
            The folder, with the organisation and founder of the first founding record whose
            signature checks, or with none (UC-46 V1, E12; D-268); None when no folder has the
            name.

        Raises:
            CloudStoreError: When the store did not answer or the place does not exist.
        """
        return folder_in_place(self._store, place, organisation_name)

    def sharing_lock_of(self, organisation: OrganisationId) -> SharingLock:
        """Tell whether «editors can share» is off on the shared and the coordinators' folders.

        ``WebAccounts`` reads the setting of a web storage. A network drive has none: only its own
        permissions close a folder, and the access check reads them (UC-46 E2.1, D-357). The
        adapter holds the folders of this computer's one organisation, and a computer that knows
        the shared folder alone answers for that folder.

        Args:
            organisation: The organisation, whose folder this adapter holds.

        Returns:
            Off, On, or NotAllowed where the storage has no such setting.

        Raises:
            CloudStoreError: When the adapter knows no folder of the organisation, no storage of
                this computer holds it, or the storage did not answer.
        """
        del organisation  # The adapter's folder already names the organisation.
        paths = self._paths()
        if self._web.holds(paths.path_in_storage):
            named = (paths.path_of(name) for name in (SHARED_FOLDER, COORDINATORS_FOLDER))
            return self._web.sharing_lock_of([path for path in named if path is not None])
        if self._on_a_drive(paths.path_in_storage):
            return SharingLock.NOT_ALLOWED
        message = "no storage of this computer holds the organisation's folders"
        raise CloudStoreError(message)

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Read who can open a folder, from the storage's own API or the drive's permissions.

        On a network drive, ``DrivePermissions`` reports the permission for everyone else, the one
        access that a drive's mode adds beyond the office's network account (D-812).

        Raises:
            CloudStoreRefusedError: When the storage keeps the accesses from this account.
            CloudStoreError: When the storage does not answer.
        """
        if self._on_a_drive(folder):
            return self._permissions.accesses_of(folder)
        return self._on_the_web(folder).read()

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove an access through the storage's own API, or from a network drive's permissions.

        Raises:
            CloudStoreError: When the storage does not answer.
        """
        if self._on_a_drive(folder):
            return self._permissions.remove(folder, access)
        return self._on_the_web(folder).remove(access)

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Take an account out of the members of the shared drive of Google that holds the folder.

        A network drive has no members apart from its folders' own permissions.

        Raises:
            CloudStoreError: When the storage does not answer.
        """
        return self._on_a_drive(folder) or self._on_the_web(folder).remove_from_drive(access)

    def lock_sharing(self, folder: str) -> bool:
        """Turn «editors can share» off, a setting that a network drive does not have.

        Raises:
            CloudStoreError: When the storage does not answer, or keeps the setting on.
        """
        return not self._on_a_drive(folder) and self._on_the_web(folder).lock_sharing()

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Share a folder of a web storage with an account; share nothing on a network drive.

        Every computer reaches a network drive with the office's network account, so no account of
        a person opens its folders (D-812).

        Raises:
            CloudStoreRefusedError: When the storage refuses to share the folder.
            CloudStoreError: When the storage does not answer.
        """
        return not self._on_a_drive(folder) and self._on_the_web(folder).share(account)

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Make an account a manager of the shared drive of Google that holds the folder, if any.

        Raises:
            CloudStoreRefusedError: When the storage refuses.
            CloudStoreError: When the storage does not answer.
        """
        on_the_web = not self._on_a_drive(folder)
        return on_the_web and self._on_the_web(folder).add_drive_member(account)

    def _on_a_drive(self, folder: str) -> bool:
        """Tell whether a network drive holds a folder, and no web storage.

        A drive mounted at the root of the file system holds every path, those of a web storage
        included, so the web storages come first.
        """
        return not self._web.holds(folder) and self._network.holds(folder)

    def _on_the_web(self, folder: str) -> FolderAccesses:
        """Give who can open a folder of a web storage, or fail on a computer without rclone."""
        if self._accesses_at is None:
            raise CloudStoreError(_NO_WEB_STORAGE)
        return self._accesses_at(folder)

    def size_to_receive(self, member: PersonId) -> DiskSpace:
        """Sum the bundles and record files of each folder that the storage lets her open (D-596).

        Args:
            member: The person of this computer. The store answers under her sign-in, so it
                refuses each folder that is not shared with her.

        Returns:
            The size.

        Raises:
            CloudStoreError: When the adapter knows no folder of the organisation, or when the
                store did not answer.
        """
        del member  # The store's sign-in already names her account.
        return self._first_download.size(self._paths())

    def time_to_receive(self, member: PersonId) -> dt.timedelta:
        """Give the time that the files of ``size_to_receive`` take to download (UC-10 V2.1).

        Args:
            member: The person of this computer.

        Returns:
            The time at the pace that this computer measured.

        Raises:
            CloudStoreError: When the adapter knows no folder of the organisation, or when the
                store or rclone did not answer.
        """
        del member  # The store's sign-in already names her account.
        return self._first_download.time(self._paths())


def _daemon_environment(parent: Mapping[str, str], home: Path, password: str) -> dict[str, str]:
    """Give rclone the computer's variables, with a home folder of its own and its sign-in.

    At every start, rclone looks in the person's home folder for a configuration file of its
    own, even when it receives PACHA's file. A home folder on a network server that stops
    answering then holds rclone back before it listens, so the folder of PACHA's file becomes
    rclone's home. On Linux and macOS, rclone's cache follows that home. The user and the
    password travel in rclone's own variables, so no other program of the computer reads them
    from the list of running processes.

    Args:
        parent: The variables of PACHA's own process.
        home: The folder of PACHA's rclone configuration file.
        password: The password of this start of the daemon.

    Returns:
        The variables of rclone's process.
    """
    environment = {name: value for name, value in parent.items() if name not in _HOME_VARIABLES}
    environment.update(HOME=str(home), RCLONE_RC_USER=_USER, RCLONE_RC_PASS=password)
    return environment


@dataclass(frozen=True)
class _Start:
    """How the wait for rclone's remote control ended: its address, or whether rclone ended."""

    address: str | None
    ended: bool


def _wait_for_address(lines: "queue.Queue[str | None]", timeout: float) -> _Start:
    deadline = time.monotonic() + timeout
    while True:
        try:
            line = lines.get(timeout=max(deadline - time.monotonic(), 0.0))
        except queue.Empty:
            return _Start(address=None, ended=False)
        if line is None:
            return _Start(address=None, ended=True)
        match = _LISTENING.search(line)
        if match is not None:
            return _Start(address=match.group(1), ended=False)


def _read_lines(stream: IO[str] | None, lines: "queue.Queue[str | None]") -> None:
    for line in stream or ():
        lines.put(line)
    lines.put(None)


def _served(fs: str, path: str) -> str:
    """Name a remote's file among the resources that the daemon serves, at «[fs]/path».

    Quoting keeps a «#» or a space of a name inside the path, and rclone decodes it back.
    """
    return f"{quote(f'[{fs}]', safe='')}/{quote(path)}"


def _may_hold_token(resource: str) -> bool:
    """Tell whether an answer may hold a remote's token, which no error repeats (QA-0)."""
    return resource.startswith("config/")


def _shown(command: str, answer: object) -> str:
    """Write an answer for an error's text, unless it may hold a remote's token."""
    return _LEFT_OUT if _may_hold_token(command) else repr(answer)


def _error_text(resource: str, answer: requests.Response) -> str:
    """Give rclone's own words for a refusal, or else the answer's body.

    rclone repeats the command's input beside its words, and the input of «config/create» holds the
    token, so only the words of a refused configuration command reach an error.
    """
    body = _LEFT_OUT if _may_hold_token(resource) else answer.text
    try:
        reply: object = answer.json()
    except requests.JSONDecodeError:
        return body
    if isinstance(reply, dict) and isinstance(reply.get("error"), str):
        return str(reply["error"])
    return body
