"""Fakes for the folder of releases, and an invented release key that signs a test's records.

The shell reads the folder through ``CloudStorePort`` and ``ReleaseFilesPort``, and checks each
record against PACHA's release key through ``ReleaseKeyPort`` (D-592; C50 of D-1075). A test has
no private half of the real key and no cloud store, so it signs with a key invented here and plugs
in a fake behind each protocol (C12 of D-1066). Nothing here is a real key: the seed is a counting
sequence.
"""

import base64
import hashlib
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from pacha.desktop_shell.domain import BackgroundTask, Version, VersionRecord
from pacha.desktop_shell.downloads import Downloads
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.desktop_shell.ports import ReleaseFilesPort, ReleaseKeyPort
from pacha.desktop_shell.releases import EVERY_PACKAGE, ReleaseFolder, Releases
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaskId
from pacha.shared_kernel.views import OutboxView, OwnerFile
from pacha.shared_kernel.work import BackgroundWork

_INVENTED_SEED: Final = bytes(range(32))
_OTHER_SEED: Final = bytes(range(32, 64))

RUNNING: Final = Version(1, 0)
"""The version of PACHA that runs in a test, unless the test sets another."""

COPY_SECONDS: Final = 10.0
"""The longest that a test waits for a copy on its thread; a copy of a few bytes takes ms."""


class InventedReleaseKey:
    """A release key that a test invents, which signs records and checks signatures.

    Attributes:
        checked: The outcome of each signature check, in order, so a test shows that PACHA
            checked a signature and what it found.
    """

    def __init__(self, seed: bytes = _INVENTED_SEED) -> None:
        """Make the key from a seed, so the same seed gives the same key in every test.

        Args:
            seed: The 32 bytes of the key's seed.
        """
        self._private = Ed25519PrivateKey.from_private_bytes(seed)
        self.checked: list[bool] = []

    def public_half(self) -> str:
        """Write the public half as the repository holds it: the base64 text of its DER form.

        Returns:
            The text that ``PUBLIC_HALF`` or the window's file holds for a key that checks this
            key's signatures.
        """
        der = self._private.public_key().public_bytes(
            Encoding.DER, PublicFormat.SubjectPublicKeyInfo
        )
        return base64.b64encode(der).decode("ascii")

    def sign(self, text: bytes) -> bytes:
        """Sign a text, as the release key signs a version record.

        Args:
            text: What to sign.

        Returns:
            The signature.
        """
        return self._private.sign(text)

    def signature_holds(self, text: bytes, signature: bytes) -> bool:
        """Check a signature against this key.

        Args:
            text: What the key signed.
            signature: The signature to check.

        Returns:
            True when this key made the signature over the text.
        """
        try:
            self._private.public_key().verify(signature, text)
        except InvalidSignature:
            self.checked.append(False)
            return False
        self.checked.append(True)
        return True


OTHER_KEY: Final = InventedReleaseKey(_OTHER_SEED)
"""A second invented key, whose signature PACHA's release key refuses."""


@dataclass(frozen=True)
class Release:
    """One version in the folder of releases: its record, the record's file and its package.

    Attributes:
        record: The version record.
        file: The record's file, as the folder holds it.
        package: The installer's bytes.
    """

    record: VersionRecord
    file: bytes
    package: bytes


def record_file(record: VersionRecord) -> bytes:
    """Write a version record as the file that the folder holds.

    Args:
        record: The record.

    Returns:
        The file's bytes, a JSON object that ``VersionRecord.read`` reads.
    """
    return record.file()


def release(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per field a test sets.
    version: str = "1.1",
    *,
    store_needs: str | None = None,
    notes: str = "The batch screen shows the sequences that wait.",
    package: bytes | None = None,
    package_name: str | None = None,
    signed_by: InventedReleaseKey | None = None,
) -> Release:
    """Make a signed version record with the installer that it names.

    Args:
        version: The version that the record offers.
        store_needs: The oldest version that reads the folder's files; the offered version by
            default.
        notes: The release notes.
        package: The installer's bytes; a short text naming the version by default.
        package_name: The installer's file name in the folder; «pacha-<version>.installer» by
            default.
        signed_by: The key that signs the record; the invented release key by default.

    Returns:
        The release.
    """
    content = f"installer of PACHA {version}".encode() if package is None else package
    unsigned = VersionRecord(
        Version.parse(version),
        Version.parse(version if store_needs is None else store_needs),
        notes,
        f"pacha-{version}.installer" if package_name is None else package_name,
        len(content),
        hashlib.sha256(content).hexdigest(),
        b"",
    )
    key = InventedReleaseKey() if signed_by is None else signed_by
    record = VersionRecord(
        unsigned.version,
        unsigned.store_needs,
        unsigned.release_notes,
        unsigned.package,
        unsigned.size,
        unsigned.digest,
        key.sign(unsigned.signed_text()),
    )
    return Release(record, record_file(record), content)


@dataclass
class FakeReleaseFiles:  # pylint: disable=too-many-instance-attributes  # A test sets or reads each one.
    """The files of a folder of releases, in memory, as ``ReleaseFilesPort`` serves them.

    Attributes:
        records: The version records of the organisation's own folder.
        accounts: The version records of the folder that each storage account shares.
        packages: Each package's bytes by its file name.
        unreachable: Whether the cloud store answers nothing.
        stops_after: The bytes after which the copy of a package loses the connection, or None.
        chunk: How many bytes the copy writes before it reports.
        reads: How many times the folder's records were read.
        copies: The package names copied, in order.
        copied_bytes: The bytes written across every copy.
        copy_threads: The thread that ran each copy, as ``threading.get_ident`` names it.
        began: Set once a copy has written and reported its first chunk.
        hold: A test that sets an event here keeps each copy waiting after its first chunk, until
            the test sets the event.
    """

    records: list[bytes] = field(default_factory=list)
    accounts: dict[StorageAccountId, list[bytes]] = field(default_factory=dict)
    packages: dict[str, bytes] = field(default_factory=dict)
    unreachable: bool = False
    stops_after: int | None = None
    chunk: int = 8
    reads: int = 0
    copies: list[str] = field(default_factory=list)
    copied_bytes: int = 0
    copy_threads: list[int] = field(default_factory=list)
    began: threading.Event = field(default_factory=threading.Event)
    hold: threading.Event | None = None

    def add(self, made: Release) -> None:
        """Put a release in the organisation's own folder."""
        self.records.append(made.file)
        self.packages[made.record.package] = made.package

    def version_records(self, account: StorageAccountId | None) -> list[bytes]:
        """Give the records of the account's folder, or of the organisation's own."""
        self.reads += 1
        if self.unreachable:
            message = "the fake cloud store answers nothing"
            raise ReleaseFolderUnreachableError(message)
        return list(self.records if account is None else self.accounts.get(account, []))

    def copy_package(self, package: str, destination: Path, report: Callable[[int], bool]) -> bool:
        """Copy a package chunk by chunk, reporting the bytes copied after each chunk."""
        self.copies.append(package)
        self.copy_threads.append(threading.get_ident())
        # The port promises a destination that holds nothing, so a copy never appends to a file
        # that an earlier run left (ReleaseFilesPort.copy_package).
        if destination.exists():
            message = f"{destination} exists, which the port promises it does not"
            raise AssertionError(message)
        content = self.packages[package]
        done = 0
        with destination.open("wb") as copy:
            while done < len(content):
                if self.stops_after is not None and done >= self.stops_after:
                    message = "the fake cloud store stopped answering"
                    raise ReleaseFolderUnreachableError(message)
                piece = content[done : done + self.chunk]
                copy.write(piece)
                done += len(piece)
                self.copied_bytes += len(piece)
                if not report(done):
                    return False
                self.began.set()
                if self.hold is not None and not self.hold.wait(COPY_SECONDS):
                    message = "the test never let the held copy go on"
                    raise AssertionError(message)
        return True


@dataclass(frozen=True)
class HandedOver:
    """What the shell gave to ``fetch_version``, as it stood at that instant.

    Attributes:
        offer: The record to download.
        task: The task's identifier.
        kind: The task's kind.
        state: The task's state when the shell handed it over.
        person: The person who owns the task.
    """

    offer: VersionRecord
    task: TaskId
    kind: TaskKind
    state: TaskState
    person: PersonId


@dataclass
class FakeCloudStore:
    """A ``CloudStorePort`` that gives the records a test sets and notes what it was handed.

    Attributes:
        offer: The newer version record that the folder offers, or None.
        required: The version that the folder requires, in text.
        unreachable: Whether the cloud store answers nothing.
        handed: Each download that the shell handed to the port.
        asked_for: The accounts whose required version the shell asked.
    """

    offer: VersionRecord | None = None
    required: str = "1.0"
    unreachable: bool = False
    handed: list[HandedOver] = field(default_factory=list)
    asked_for: list[StorageAccountId] = field(default_factory=list)

    def newer_version(self) -> VersionRecord | None:
        """Give the offer that the test set."""
        self._answer()
        return self.offer

    def fetch_version(self, offer: VersionRecord, task: BackgroundTask) -> None:
        """Note the download with the state that the task showed when it was handed over."""
        self.handed.append(HandedOver(offer, task.task, task.kind, task.state, task.person))

    def required_version(self, storage_account: StorageAccountId) -> str:
        """Give the required version that the test set."""
        self._answer()
        self.asked_for.append(storage_account)
        return self.required

    def _answer(self) -> None:
        if self.unreachable:
            message = "the fake cloud store answers nothing"
            raise ReleaseFolderUnreachableError(message)


class FakeOutbox(OutboxView):
    """The view of the outbox, with the count of waiting records that a test sets.

    Attributes:
        waiting: How many records wait to be sent.
    """

    def __init__(self, waiting: int = 0) -> None:
        """Keep the count; no file is read, since the fake answers from memory."""
        super().__init__(OwnerFile(Path("outbox.sqlite3")))
        self.waiting = waiting

    def size(self) -> int:
        """Give the count that the test set."""
        return self.waiting


@dataclass
class FakeReleases:
    """The parts that the shell needs to offer and download a version, as fakes a test fills.

    Attributes:
        cloud: The folder of releases at the port the design names.
        key: The invented release key.
        outbox: The view of the outbox.
        version: The version that runs.
    """

    cloud: FakeCloudStore = field(default_factory=FakeCloudStore)
    key: InventedReleaseKey = field(default_factory=InventedReleaseKey)
    outbox: FakeOutbox = field(default_factory=FakeOutbox)
    version: Version = RUNNING

    def parts(self) -> Releases:
        """Give the shell's parts, with these fakes in them."""
        return Releases(self.cloud, self.key, self.outbox, self.version, Downloads())


def real_parts(
    files: ReleaseFilesPort,
    key: ReleaseKeyPort,
    work: BackgroundWork,
    updates: Path,
    outbox: OutboxView,
) -> Releases:
    """Make the shell's parts over the real folder reader, with fakes behind its ports.

    Args:
        files: The files of the folder of releases, a test's fake or PACHA's own adapter.
        key: The release key that checks each record; a test's invented key or the real check.
        work: The shell's side of the kernel's background work.
        updates: The folder that holds each downloaded package.
        outbox: The view of the outbox.

    Returns:
        The parts, which run version ``RUNNING``. Their folder reader shares its copies with the
        shell, as PACHA's start does.
    """
    folder = ReleaseFolder(files, key, work, updates, RUNNING, package_suffix=EVERY_PACKAGE)
    return Releases(folder, key, outbox, RUNNING, folder.downloads)


def let_the_copies_end(parts: Releases) -> None:
    """Wait until every copy on its thread has ended; the shell delivers the ends at its next read.

    Args:
        parts: The shell's parts, whose copies to wait for.
    """
    if not parts.downloads.wait(COPY_SECONDS):
        message = "a copy did not end in time"
        raise AssertionError(message)
