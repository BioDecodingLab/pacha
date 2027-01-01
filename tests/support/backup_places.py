"""A fake of the backup places, behind Media's port (C12 of D-1066).

The fake destination keeps each place's copies in memory, by part: the plain part, and the
coordinators' part under the password that locks it. A test spoils a copy, takes room away or
makes a check fail, and reads back what each place holds. The fake cloud store serves the media
that the local store lacks, or stops answering.

The fakes compute the digests of media files with SHA-256 from hashlib, apart from the Rust digests
that PACHA uses (D-1046), so the tests check PACHA's digests against an independent reference. The
fake destination protects a password with PBKDF2, never with a bare SHA-256.
"""

import dataclasses
import hashlib
import socket
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Final

from pacha.media.card_files import CardFile
from pacha.media.domain import BackupPlace, CardMedium, ProtectedPassword
from pacha.media.store_paths import MediumPaths
from pacha.media.store_ports import StoredFile
from pacha.shared_kernel.enumerations import BackupPlaceProblemReason, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.rclone import RcloneControl
from tests.support.rclones import listening_at

PLENTY: Final = 10**12
"""The room free on a fake place unless a test sets less."""

# A password is sensitive data with a small input space, so a fast hash such as SHA-256 would let
# anyone who reads a record guess it, and CodeQL, GitHub's code scanning, reports that pattern in
# tests too. PBKDF2 is a key-derivation function made for passwords. The fake needs the same form
# for the same password and another form for another password, so the salt is fixed and the
# rounds stay few, which costs each test under a millisecond. The real destination hands the
# password to rclone, which obscures it, so no real password takes this form (D-1050).
_PROTECTION_SALT: Final = b"fake backup places"
_PROTECTION_ROUNDS: Final = 1_000

_RECORDED_PATHS: Final[Mapping[MediaId, PurePosixPath]] = MappingProxyType({})
"""The path that an import recorded for each medium of a card: none in these tests."""


def no_recorded_path(medium: MediaId) -> PurePosixPath | None:
    """Give the cloud store no path, as for a photo of no card, whose identifier names its file.

    Args:
        medium: The medium.

    Returns:
        None, since no import recorded any medium of the test.
    """
    return _RECORDED_PATHS.get(medium)


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # A test reads each part and list apart.
class FakeBackupDestination:
    """Backup places in memory.

    Attributes:
        locations: Each place's location, as keep_location kept it.
        copies: Each place's plain part: the copy of each medium, by medium.
        locked_copies: Each place's coordinators' part: each copy with the password that locks it.
        free: The room free on each place; PLENTY when a test sets none.
        failing: The media whose next copy fails its check on the place.
        locked: The passwords with which each place's coordinators' part was prepared.
        removed: The media whose copies remove_listed_files took away.
        passwords: Every password that keep_password protected, in clear text.
        unplugged: The places that are not connected to this computer (UC-15 E1).
        problems: The reason each location cannot be a place, such as the local store's disk
            (UC-15 E4); any other location that no place keeps is not recorded (UC-15 E5).
        read: Each copy that a restore read, with the password that opened it, in order.
        read_from: The place of each copy in «read», in the same order.
    """

    locations: dict[BackupPlaceId, str] = dataclasses.field(default_factory=dict)
    copies: dict[BackupPlaceId, dict[MediaId, bytes]] = dataclasses.field(default_factory=dict)
    locked_copies: dict[BackupPlaceId, dict[MediaId, tuple[bytes, ProtectedPassword]]] = (
        dataclasses.field(default_factory=dict)
    )
    free: dict[BackupPlaceId, int] = dataclasses.field(default_factory=dict)
    failing: set[MediaId] = dataclasses.field(default_factory=set)
    locked: dict[BackupPlaceId, list[ProtectedPassword]] = dataclasses.field(default_factory=dict)
    removed: set[MediaId] = dataclasses.field(default_factory=set)
    passwords: list[str] = dataclasses.field(default_factory=list)
    unplugged: set[BackupPlaceId] = dataclasses.field(default_factory=set)
    problems: dict[str, BackupPlaceProblemReason] = dataclasses.field(default_factory=dict)
    read: list[tuple[MediaId, ProtectedPassword | None]] = dataclasses.field(default_factory=list)
    read_from: list[BackupPlaceId] = dataclasses.field(default_factory=list)

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Keep the place's location."""
        self.locations[place.id] = location

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Protect the password as a derived key, which no record shows in clear text."""
        self.passwords.append(backup_password)
        return _protected(backup_password)

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Give the room free on the place."""
        return PLENTY if isinstance(place, str) else self.free.get(place, PLENTY)

    def copy_and_check(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        content: bytes,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Keep the copy in its part, spoiled when the medium is failing, and check it."""
        written = content + b"spoiled" if medium in self.failing else content
        if locked is None:
            self.copies.setdefault(place, {})[medium] = written
        else:
            self.locked_copies.setdefault(place, {})[medium] = (written, locked)
        return written == content

    def check_copy(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        fingerprint: Fingerprint,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Check the copy in its part against the fingerprint."""
        if medium in self.failing:
            return False
        if locked is None:
            held = self.copies.get(place, {}).get(medium)
        else:
            kept = self.locked_copies.get(place, {}).get(medium)
            held = None if kept is None or kept[1] != locked else kept[0]
        return held is not None and hashlib.sha256(held).hexdigest() == fingerprint

    def lock_coordinators_part(self, place: BackupPlaceId, password: ProtectedPassword) -> None:
        """Note the password that locks the place's coordinators' part."""
        self.locked.setdefault(place, []).append(password)

    def remove_listed_files(
        self,
        place: BackupPlaceId,
        media: set[MediaId],
        passwords: Sequence[ProtectedPassword],
    ) -> None:
        """Remove the copies of the media from both parts.

        A locked copy leaves only under the password that locks it, as rclone's crypt layer
        finds a file only by the name that its password gives.
        """
        locked = self.locked_copies.get(place, {})
        for medium in media:
            self.copies.get(place, {}).pop(medium, None)
            if medium in locked and locked[medium][1] in passwords:
                del locked[medium]
        self.removed |= media

    def restore_record_files(
        self, place: BackupPlaceId | None, backup_password: str | None
    ) -> None:
        """Unused by the backup's tests."""
        raise NotImplementedError

    def connected(self, place: BackupPlaceId) -> bool:
        """Tell whether the place is plugged in."""
        return place not in self.unplugged

    def problem(self, location: str) -> BackupPlaceProblemReason | None:
        """Give the reason a test set, else refuse a location that no place keeps."""
        if location in self.problems:
            return self.problems[location]
        if location in self.locations.values():
            return None
        return BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE

    def opens_coordinators_part(self, place: BackupPlaceId, backup_password: str) -> bool:
        """Tell whether the password locked an original on the place, as rclone's crypt would.

        A place with no locked original has no coordinators' part, which any password opens. A
        place that is unplugged is out of reach, so the part can be neither opened nor found
        missing.

        Raises:
            ConnectionError: The place is unplugged.
        """
        if place in self.unplugged:
            message = f"the place {place} is unplugged"
            raise ConnectionError(message)
        locks = {lock for _, lock in self.locked_copies.get(place, {}).values()}
        return not locks or _protected(backup_password) in locks

    def read_file(
        self, place: BackupPlaceId, medium: MediaId, locked: ProtectedPassword | None
    ) -> bytes:
        """Give the copy in its part, which a locked copy gives only under its own password.

        An unplugged place lists no folder, so it holds no such copy either.

        Raises:
            FileNotFoundError: The part holds no such copy, as rclone finds no file.
        """
        if place in self.unplugged:
            raise FileNotFoundError(medium)
        if locked is None:
            held = self.copies.get(place, {}).get(medium)
        else:
            kept = self.locked_copies.get(place, {}).get(medium)
            held = None if kept is None or kept[1] != locked else kept[0]
        if held is None:
            raise FileNotFoundError(medium)
        self.read.append((medium, locked))
        self.read_from.append(place)
        return held


def _protected(backup_password: str) -> ProtectedPassword:
    """Derive the protected form of a password, as the destination keeps it (D-861)."""
    key = hashlib.pbkdf2_hmac(
        "sha256", backup_password.encode(), _PROTECTION_SALT, _PROTECTION_ROUNDS
    )
    return ProtectedPassword("protected:" + key.hex())


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per thing that a test arranges.
class FakeMediaCloud:
    """The cloud store in memory, which holds the media of every computer («sin copia local»).

    Attributes:
        files: The file of each medium that the cloud store holds.
        paths: Gives the path that the import of each card's medium recorded, by which the
            listing names its file as the adapter's folders do; None for each medium by default.
        answers: Whether the cloud store answers this computer (UC-15 E7).
        fetched: The media that a run downloaded, in order.
        free: The room free in the cloud store.
        restored: Each file that a restore wrote, by its medium and its folder.
        written: Each medium and folder that a restore wrote, in order, once per write.
        refusing: The media whose restored file fails its check in the cloud store.
        planted: Each file that no import names, by its folder and its name, as someone dropped it.
        deleted: Each file that a run deleted, by its folder and its name, in order.
        refuses_deletes: Whether the cloud store refuses to delete a file.
        fails_listing: Whether the cloud store answers every call but the listing of a folder,
            as a rate limit or a timeout of a long listing does.
    """

    files: dict[MediaId, bytes] = dataclasses.field(default_factory=dict)
    paths: MediumPaths = no_recorded_path
    answers: bool = True
    fetched: list[MediaId] = dataclasses.field(default_factory=list)
    free: int = PLENTY
    restored: dict[tuple[MediaId, FolderKind], bytes] = dataclasses.field(default_factory=dict)
    written: list[tuple[MediaId, FolderKind]] = dataclasses.field(default_factory=list)
    refusing: set[MediaId] = dataclasses.field(default_factory=set)
    planted: dict[tuple[FolderKind, str], bytes] = dataclasses.field(default_factory=dict)
    deleted: list[tuple[FolderKind, str]] = dataclasses.field(default_factory=list)
    refuses_deletes: bool = False
    fails_listing: bool = False

    def reachable(self) -> bool:
        """Tell whether the cloud store answers."""
        return self.answers

    def fetch(self, medium: MediaId) -> bytes:
        """Give the medium's file, or raise FileNotFoundError when the cloud store lacks it."""
        if not self.answers:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        self.fetched.append(medium)
        # A file that a restore or a copy wrote answers as the adapter's folders do: the
        # coordinators' folder first, then the shared folder (D-354).
        for folder in (FolderKind.COORDINATORS_FOLDER, FolderKind.SHARED_FOLDER):
            if (medium, folder) in self.restored:
                return self.restored[medium, folder]
        if medium not in self.files:
            raise FileNotFoundError(medium)
        return self.files[medium]

    def fetch_from(self, medium: MediaId, folder: FolderKind) -> bytes:
        """Give the file that a write left in a folder.

        Raises:
            ConnectionError: The cloud store does not answer.
            FileNotFoundError: No write left the medium's file in the folder.
        """
        if not self.answers:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        if (medium, folder) not in self.restored:
            raise FileNotFoundError(medium)
        return self.restored[medium, folder]

    def copy_file(
        self, file: CardFile, card_folder: str, path: PurePosixPath, folder: FolderKind
    ) -> bool:
        """Keep a card file's bytes in a folder, under its medium.

        The adapter reads the card folder and writes the file at the path given. The fake
        reads no card folder, so it keeps the bytes whose fingerprint the file carries: those of
        ``files`` under the file's medium, or nothing when ``files`` lacks them.
        """
        del card_folder, path  # The fake keeps no card folders and names each file by its medium.
        medium = CardMedium.id_of(file.fingerprint)
        content = self.files.get(medium)
        if content is None:
            return False
        return self.restore_file(medium, content, folder)

    def free_space(self) -> int:
        """Give the room free in the cloud store."""
        return self.free

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Keep the file in its folder, spoiled when the medium is refusing, and check it.

        Raises:
            ConnectionError: The cloud store does not answer, so it keeps nothing.
        """
        if not self.answers:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        written = content + b"spoiled" if medium in self.refusing else content
        self.restored[medium, folder] = written
        self.written.append((medium, folder))
        return written == content

    def hash_of(self, medium: MediaId, folder: FolderKind) -> str:
        """Give the SHA-256 of the file that a restore left in the folder.

        Raises:
            ConnectionError: The cloud store does not answer.
            FileNotFoundError: No restore wrote the medium's file into the folder.
        """
        if not self.answers:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        if (medium, folder) not in self.restored:
            raise FileNotFoundError(medium)
        return hashlib.sha256(self.restored[medium, folder]).hexdigest()

    def listing(self, folder: FolderKind) -> list[StoredFile]:
        """List the files of a folder: those that a write left there, and the planted ones.

        Raises:
            ConnectionError: The cloud store does not answer, or fails to list.
        """
        if not self.answers or self.fails_listing:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        return self._files_in(folder)

    def sha256_of(self, folder: FolderKind, name: str) -> str | None:
        """Give the SHA-256 of the file at a name of a folder, or None when none lies there.

        Raises:
            ConnectionError: The cloud store does not answer.
        """
        if not self.answers:
            message = "the cloud store does not answer"
            raise ConnectionError(message)
        return {found.name: found.sha256 for found in self._files_in(folder)}.get(name)

    def _files_in(self, folder: FolderKind) -> list[StoredFile]:
        found = [
            StoredFile(self._name_of(medium), hashlib.sha256(content).hexdigest())
            for (medium, where), content in self.restored.items()
            if where is folder
        ]
        found.extend(
            StoredFile(name, hashlib.sha256(content).hexdigest())
            for (where, name), content in self.planted.items()
            if where is folder
        )
        return sorted(found, key=lambda stored: stored.name)

    def delete_file(self, folder: FolderKind, name: str) -> None:
        """Delete a file of a folder, whether a write left it or someone planted it.

        Raises:
            ConnectionError: The cloud store does not answer or refuses to delete.
        """
        if not self.answers or self.refuses_deletes:
            message = "the cloud store did not delete the file"
            raise ConnectionError(message)
        self.planted.pop((folder, name), None)
        for medium, where in list(self.restored):
            if where is folder and self._name_of(medium) == name:
                del self.restored[medium, where]
        self.deleted.append((folder, name))

    def _name_of(self, medium: MediaId) -> str:
        """Name a medium's file as the adapter does: by its recorded path or its identifier."""
        recorded = self.paths(medium)
        return str(medium if recorded is None else recorded)


def silent_rclone_control() -> RcloneControl:
    """Point a remote control at a port where nothing listens, as a lost connection leaves it.

    The system picks the port, which closes again at once, so each test gets one of its own and
    every call meets a refused connection without waiting for an rclone daemon (UC-01 E9).

    Returns:
        The remote control, whose every call raises the cloud store's unreachable error.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return RcloneControl(listening_at(f"http://127.0.0.1:{port}/"), timeout=5.0)
