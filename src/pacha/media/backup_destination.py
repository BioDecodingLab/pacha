"""The backup places of this computer, reached through rclone's remote control (D-1050).

A place is a disk folder or a cloud account that rclone names, such as «/media/backup/pacha» or
«backup-account:pacha». Each place holds a plain folder «media», with the photos without GPS and
the members' copies of the photos with GPS, and a coordinators' part with the originals that
carry GPS, which rclone's crypt layer locks with the coordinators' backup password (D-861). The
password reaches rclone in rclone's obscured form, which rclone turns back into the password
without any key, so only coordinators may read that form (D-354; UC-15 V8.4).

Media may not import Synchronisation's adapter (C14 of D-1066), so the remote control enters
through the protocol RemoteControl, which that adapter's RcloneControl serves.
"""

# pylint: disable=duplicate-code  # The unfilled methods raise alike until their tasks fill them.

import os
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from pacha.media.card_files import MediaDigests
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.enumerations import BackupPlaceKind, BackupPlaceProblemReason
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId
from pacha.shared_kernel.values import Fingerprint

MEDIA_FOLDER: Final = "media"
"""The folder of a place that holds the copies of the files without GPS."""

COORDINATORS_FOLDER: Final = "coordinators"
"""The folder of a place that rclone's crypt layer locks for the coordinators (D-861)."""

# The provider hashes that a cloud copy is checked by, best first, each with its digest among
# the Rust digests (D-584, D-1046). Google Drive offers SHA-256, SHA-1 and MD5, and OneDrive
# offers QuickXorHash alone.
_PROVIDER_HASHES: Final[tuple[tuple[str, Callable[[MediaDigests], bytes]], ...]] = (
    ("sha256", lambda digests: digests.sha256),
    ("quickxor", lambda digests: digests.quick_xor),
    ("sha1", lambda digests: digests.sha1),
    ("md5", lambda digests: digests.md5),
)


_WINDOWS_DRIVE: Final = re.compile(r"^[A-Za-z]:[\\/]")
"""A location that starts with a drive letter, which rclone reads as a folder on Windows."""

_ROOTED_WINDOWS_DRIVE: Final = re.compile(r"^/[A-Za-z]:/")
"""A drive's folder named from the root of the file system, such as «/Z:/Proyectos».

rclone reads a name that starts at the root as a folder of this computer, never as a remote,
even when a colon follows. Media therefore reads a location in this form as a folder too, the
folder «Z:/Proyectos» of drive Z:, and never takes «/Z» for a remote's name (MB24).
"""


class RemoteControl(Protocol):
    """The calls of a running rclone daemon that a backup needs."""

    @property
    def address(self) -> str:
        """Where the rclone that runs now listens; an rclone that starts again listens elsewhere."""

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Run one command of the remote control, such as «operations/about».

        Args:
            command: The command's path, as rclone's documentation names it.
            params: The command's parameters.

        Returns:
            The command's JSON answer.
        """

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Write a whole file into a folder of a remote, replacing a file of the same name.

        Args:
            fs: rclone's name of the root.
            folder: The folder from that root.
            name: The file's name.
            content: The file's bytes.
        """

    def download(self, fs: str, path: str) -> bytes:
        """Read a whole file of a remote.

        Args:
            fs: rclone's name of the root.
            path: The file's path from that root.

        Returns:
            The file's bytes.
        """


def ask_rclone[Answer](control: RemoteControl, question: Callable[[], Answer]) -> Answer | None:
    """Ask rclone one question, and give None when the storage behind it failed.

    Only an rclone that runs on can blame its storage. An rclone that ended during the question
    tells nothing about a copy, a password or a place, and the next call starts another one, which
    answers. An answer after the failure therefore proves nothing unless the same rclone gave it.

    Args:
        control: The remote control that the question uses.
        question: The question, such as the listing of a folder.

    Returns:
        The answer, or None when rclone ran on and the storage failed.

    Raises:
        Exception: The remote control's own error, when rclone ended or stopped answering.
    """
    asked = control.address
    try:
        return question()
    # The remote control raises Synchronisation's errors, which Media may not import (C14 of
    # D-1066). Their type would not tell either: a damaged locked copy breaks its transfer with the
    # error of an rclone that ended.
    # pylint: disable-next=broad-exception-caught  # Raised again when rclone ended.
    except Exception:
        # An rclone that stopped answering raises here. One that was killed closes its port before
        # the system reports its end, so its address counts only after this second question.
        control.call("core/version", {})
        if control.address != asked:
            raise
        return None


class _Location(BaseModel):
    """Where one place lies, as this computer keeps it."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    location: str
    kind: BackupPlaceKind


_LOCATIONS: Final = TypeAdapter(dict[str, _Location])
"""The file of locations: each place's identifier with its location and kind."""


class _Free(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    free: int


class _HashSum(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    hashsum: list[str]


class _Stat(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    item: dict[str, object] | None


def _joined(root: str, *parts: str) -> str:
    """Join a remote's root and a path, keeping «remote:» without a slash after it."""
    path = "/".join(parts)
    if root.endswith((":", "/")):
        return root + path
    return f"{root}/{path}"


def _remote_of(location: str) -> str | None:
    """Give the rclone remote that a location names, or None for a folder of this computer.

    rclone reads «name:path» as a remote, except a Windows drive such as «C:/Backups» or
    «/Z:/Proyectos», which is a folder of this computer. A folder of the cloud store carries its
    options between the name and the colon, as «pacha-drive-…,root_folder_id=1AbC:» does. They say
    where in the account the folder lies, so the name alone tells the account.
    """
    if _WINDOWS_DRIVE.match(location) or _ROOTED_WINDOWS_DRIVE.match(location):
        return None
    if ":" not in location:
        return None
    return location.split(":", 1)[0].split(",", 1)[0]


def _folder_of(location: str) -> Path:
    """Give the folder of this computer that a location names.

    Windows reads a path that starts with «/» on the current drive, where «/Z:/Proyectos» would
    name a folder «Z:». A drive's folder named from the root therefore loses that root first.
    """
    if _ROOTED_WINDOWS_DRIVE.match(location):
        return Path(location.removeprefix("/"))
    return Path(location)


def _disk_of(folder: Path, *, walk_up: bool) -> int | None:
    """Give the device that holds a folder, or None when no disk of this computer holds it.

    A new place's folder may not exist yet, and it will lie on the disk of the folder above it,
    so ``walk_up`` reads the nearest existing folder. A drive that is not plugged in, such as a
    missing drive «E:», leaves no folder to read, and Windows refuses to read its root.
    """
    existing = folder.absolute()
    while walk_up and not existing.exists() and existing != existing.parent:
        existing = existing.parent
    try:
        return existing.stat().st_dev
    except OSError:
        return None


def _quoted(value: str) -> str:
    """Quote a value of an rclone connection string, doubling the quotes inside it."""
    return '"' + value.replace('"', '""') + '"'


class RcloneBackupDestination:
    """Copies, checks and removes the files of the backup places that this computer reaches.

    Each computer keeps the locations of the places it reaches in a file of its own, since the
    model gives a place no location (UC-15 V2.1); a place that another computer recorded is
    unknown here until its coordinator records its location on this computer too.
    """

    def __init__(
        self, control: RemoteControl, locations: Path, *, local_store: Path, cloud_store: str
    ) -> None:
        """Point the destination at a daemon and at this computer's file of locations.

        Args:
            control: The remote control of a running rclone daemon.
            locations: The JSON file that keeps each place's location; it may not exist yet.
            local_store: The folder of the local store, whose disk no place may share (UC-15 E4).
            cloud_store: rclone's name of the cloud store's folder, such as «drive:PACHA», whose
                account no place may share (UC-15 E4).
        """
        self._control = control
        self._locations = locations
        self._local_store = local_store
        self._cloud_store = cloud_store

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Keep where a new place lies, and create its folder there when it lacks one.

        The file of locations is replaced whole, so a crash leaves the earlier file.

        Args:
            place: The new place.
            location: rclone's name of the place's folder.
        """
        self._control.call("operations/mkdir", {"fs": location, "remote": ""})
        kept = self._read()
        kept[str(place.id)] = _Location(location=location, kind=place.kind)
        self._locations.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self._locations.parent, delete=False, suffix=".tmp"
        ) as draft:
            draft.write(_LOCATIONS.dump_json(kept, indent=2).decode())
            draft.flush()
            os.fsync(draft.fileno())
        Path(draft.name).replace(self._locations)

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Give the password in rclone's obscured form, which rclone's crypt layer reads.

        Args:
            backup_password: The password in clear text.

        Returns:
            The obscured form.
        """
        answer = self._control.call("core/obscure", {"clear": backup_password})
        return ProtectedPassword(str(answer["obscured"]))

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Give the bytes free at a place, or at a location not yet recorded.

        Args:
            place: The place, or a location as rclone names it.

        Returns:
            The free bytes that the provider reports.
        """
        root = self._location(place).location if not isinstance(place, str) else place
        return _Free.model_validate(self._control.call("operations/about", {"fs": root})).free

    def copy_and_check(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        content: bytes,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Write a medium's file to a place, then check the copy there.

        Args:
            place: The place.
            medium: The medium, whose identifier names the copy.
            content: The file's bytes.
            locked: The coordinators' password for an original that carries GPS.

        Returns:
            True when the copy equals the content.
        """
        fs = self._root(place, locked)
        self._control.upload(fs, MEDIA_FOLDER, str(medium), content)
        return self._matches(place, fs, str(medium), MediaDigests.of(content), locked=locked)

    def check_copy(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        fingerprint: Fingerprint,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Check a copy already on a place against its medium's fingerprint (UC-15 V1.3).

        A provider hash other than SHA-256 cannot be compared with the fingerprint alone, so a
        cloud copy without a SHA-256 is read back.

        Args:
            place: The place.
            medium: The medium.
            fingerprint: The SHA-256 that the import recorded.
            locked: The coordinators' password when the copy lies in the coordinators' part.

        Returns:
            True when the place holds the copy, rclone reads it and it matches.
        """
        fs = self._root(place, locked)
        if not self._holds(fs, str(medium)):
            return False
        if "sha256" in self._provider_hashes(place, fs, locked=locked):
            return self._provider_hash(fs, str(medium), "sha256") == fingerprint
        content = self._read_back(fs, str(medium))
        return content is not None and MediaDigests.of(content).fingerprint == fingerprint

    def lock_coordinators_part(self, place: BackupPlaceId, password: ProtectedPassword) -> None:
        """Create the place's coordinators' part, which rclone's crypt layer locks.

        Args:
            place: The place.
            password: The password that locks this run.
        """
        self._control.call("operations/mkdir", {"fs": self._root(place, password), "remote": ""})

    def remove_listed_files(
        self,
        place: BackupPlaceId,
        media: set[MediaId],
        passwords: Sequence[ProtectedPassword],
    ) -> None:
        """Remove the copies of erased files from both parts of a place (D-956).

        rclone's crypt layer derives each file's name from the password, so an original locked
        under an older password is found only under that password (UC-15 V8.4).

        Args:
            place: The place.
            media: The erased media.
            passwords: The passwords that may lock the coordinators' part.
        """
        roots = [self._root(place, None)] + [self._root(place, password) for password in passwords]
        for fs in roots:
            for medium in sorted(str(medium) for medium in media):
                if self._holds(fs, medium):
                    path = f"{MEDIA_FOLDER}/{medium}"
                    self._control.call("operations/deletefile", {"fs": fs, "remote": path})

    def restore_record_files(
        self, place: BackupPlaceId | None, backup_password: str | None
    ) -> None:
        """Restore the record files of a backup; the restore task fills it (UC-15 V5).

        Raises:
            NotImplementedError: Always, until the task of restore_from_backup.
        """
        raise NotImplementedError

    def connected(self, place: BackupPlaceId) -> bool:
        """Tell whether this computer reaches a place now (UC-15 E1.1).

        A disk that is not plugged in, or an account that refuses access, fails to list the
        place's folder, which keep_location created. A place whose location this computer never
        kept is out of its reach too.

        Args:
            place: The place.

        Returns:
            True when the place's folder lists.

        Raises:
            Exception: The remote control's own error, when rclone ended or stopped answering.
        """
        found = self._read().get(str(place))
        return found is not None and self._listed(found.location) is not None

    def problem(self, location: str) -> BackupPlaceProblemReason | None:
        """Tell why a location cannot hold the organisation's backup, if it cannot.

        The following rules apply, in this order. A failed disk would take both the local store
        and a folder on its disk, and closing the cloud store's account would take both the
        cloud store and a folder in that account, so neither location keeps a second copy
        (UC-15 E4.1). A cloud store on a network drive counts the drive as its account. Any
        other location must be one that a coordinator recorded as a place on this computer
        (UC-15 E5.1; D-862).

        Args:
            location: A disk folder or a cloud account as rclone names it, such as «E:/PACHA»
                or «backup-account:pacha».

        Returns:
            The reason, or None when the location is a recorded place.
        """
        recorded = location in {kept.location for kept in self._read().values()}
        remote = _remote_of(location)
        if remote is None:
            # A recorded place's folder is missing only while its disk is not plugged in, and
            # the folder above its mount point lies on another disk, such as the system disk
            # under «/media», so only a new place's folder is judged by the folder above it
            # (UC-15 E1.1, E4.1).
            disk = _disk_of(_folder_of(location), walk_up=not recorded)
            if disk == _disk_of(self._local_store, walk_up=True):
                return BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE
            # A cloud store on a network drive is a folder of this computer, and the loss of the
            # drive takes both the store and any folder on it (UC-15 E4.1, D-812). A disk that
            # is not plugged in has no device to compare, so it shares nothing.
            if disk is not None and disk == self._cloud_store_disk():
                return BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT
        elif remote == _remote_of(self._cloud_store):
            return BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT
        if not recorded:
            return BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE
        return None

    def opens_coordinators_part(self, place: BackupPlaceId, backup_password: str) -> bool:
        """Tell whether a password opens the coordinators' part of a place, and change nothing.

        rclone's crypt layer lists only the names that its password decrypts. The part therefore
        opens when the crypt listing under the password shows an entry, and a part that lists
        entries to rclone's plain view but none under the password stays shut. A place with no
        coordinators' part has nothing to open, so any password opens it (UC-15 E6.1; RQ3 in
        docs/design/media.md). A disk that is unplugged lists no folder either, so a place out of
        reach is refused first: otherwise its missing folder would read as a part with nothing to
        open, and any password would pass (UC-15 E1).

        Args:
            place: The place.
            backup_password: The password in clear text.

        Returns:
            True when the part opens or does not exist.

        Raises:
            LookupError: When this computer keeps no location of the place.
            ConnectionError: When this computer does not reach the place, so the part can be
                neither opened nor found missing.
        """
        location = self._location(place).location
        if not self.connected(place):
            message = f"the place {place} is not connected, so its coordinators' part is unknown"
            raise ConnectionError(message)
        if not self._lists_entries(_joined(location, COORDINATORS_FOLDER)):
            return True
        locked = self.keep_password(backup_password)
        return self._lists_entries(self._root(place, locked))

    def _lists_entries(self, fs: str) -> bool:
        """Tell whether rclone lists at least one entry at the root of a remote.

        A remote that does not exist lists none, as a crypt layer under another password does.
        """
        answer = self._listed(fs)
        return answer is not None and bool(answer.get("list"))

    def _listed(self, fs: str) -> dict[str, object] | None:
        """List the root of a remote, or give None when the remote does not list."""
        params = {"fs": fs, "remote": ""}
        return ask_rclone(self._control, lambda: self._control.call("operations/list", params))

    def read_file(
        self, place: BackupPlaceId, medium: MediaId, locked: ProtectedPassword | None
    ) -> bytes:
        """Read a medium's copy from the plain part of a place, or from its locked part.

        rclone's crypt layer derives each file's name from the password, so a password that did
        not lock the original finds no file (UC-15 V8.4).

        Args:
            place: The place.
            medium: The medium.
            locked: A password that may open the coordinators' part; None for the plain part.

        Returns:
            The copy's bytes.

        Raises:
            FileNotFoundError: When the part holds no such copy, or rclone refuses to read a
                locked copy whose bytes changed on the place.
        """
        fs = self._root(place, locked)
        content = self._read_back(fs, str(medium)) if self._holds(fs, str(medium)) else None
        if content is None:
            message = f"the place {place} holds no copy of the medium {medium} that rclone reads"
            raise FileNotFoundError(message)
        return content

    def _cloud_store_disk(self) -> int | None:
        """Give the device of a cloud store that is a folder of this computer, or None."""
        if _remote_of(self._cloud_store) is not None:
            return None
        return _disk_of(_folder_of(self._cloud_store), walk_up=True)

    def _read(self) -> dict[str, _Location]:
        if not self._locations.exists():
            return {}
        try:
            return _LOCATIONS.validate_json(self._locations.read_bytes())
        except ValidationError as error:
            message = f"the file {self._locations} holds a location PACHA does not read"
            raise ValueError(message) from error

    def _location(self, place: BackupPlaceId) -> _Location:
        found = self._read().get(str(place))
        if found is None:
            message = f"this computer keeps no location of the backup place {place}"
            raise LookupError(message)
        return found

    def _root(self, place: BackupPlaceId, locked: ProtectedPassword | None) -> str:
        """Give rclone's name of a place's plain part, or of its locked part."""
        root = self._location(place).location
        if locked is None:
            return root
        # rclone builds the crypt layer from a connection string, so no remote enters rclone's
        # configuration file and the password lives only in the coordinators' record (D-861).
        remote = _joined(root, COORDINATORS_FOLDER)
        return f":crypt,remote={_quoted(remote)},password={_quoted(locked.text)}:"

    def _holds(self, fs: str, name: str) -> bool:
        answer = self._control.call(
            "operations/stat", {"fs": fs, "remote": f"{MEDIA_FOLDER}/{name}"}
        )
        return _Stat.model_validate(answer).item is not None

    def _matches(
        self,
        place: BackupPlaceId,
        fs: str,
        name: str,
        expected: MediaDigests,
        *,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Check a copy on a place against the digests of its content (D-584)."""
        offered = self._provider_hashes(place, fs, locked=locked)
        for hash_type, digest in _PROVIDER_HASHES:
            if hash_type in offered:
                return self._provider_hash(fs, name, hash_type) == digest(expected).hex()
        # A disk is read back, as is a locked copy, whose crypt layer hides the provider's
        # hashes; so is a cloud account that gives no hash PACHA computes.
        content = self._read_back(fs, name)
        return content is not None and MediaDigests.of(content).sha256 == expected.sha256

    def _read_back(self, fs: str, name: str) -> bytes | None:
        """Read a copy back, or give None when the place holds it and rclone cannot read it.

        rclone's crypt layer refuses a locked copy whose bytes changed on the place. It answers
        «Not Found» for a spoiled header and breaks the transfer at a block that fails its
        authentication. Such a copy restores nothing, so its check fails, the run names its file
        and the card stops counting as backed up (UC-15 E2; D-863).

        Raises:
            Exception: The remote control's own error, when rclone ended or stopped answering.
                The copy stays unknown, so the run fails without judging it (MB16 in
                docs/design/media.md).
        """
        path = f"{MEDIA_FOLDER}/{name}"
        return ask_rclone(self._control, lambda: self._control.download(fs, path))

    def _provider_hashes(
        self, place: BackupPlaceId, fs: str, *, locked: ProtectedPassword | None
    ) -> frozenset[str]:
        """Give the hashes that a cloud account computes; none for a disk or a locked part."""
        cloud = self._location(place).kind is BackupPlaceKind.CLOUD_ACCOUNT
        if locked is not None or not cloud:
            return frozenset()
        hashes = self._control.call("operations/fsinfo", {"fs": fs}).get("Hashes")
        if not isinstance(hashes, list):
            return frozenset()
        return frozenset(str(hash_type) for hash_type in hashes)

    def _provider_hash(self, fs: str, name: str, hash_type: str) -> str | None:
        """Give the provider's own hash of a cloud copy, or None when it lists no such file."""
        params = {"fs": _joined(fs, MEDIA_FOLDER, name), "hashType": hash_type}
        answer = _HashSum.model_validate(self._control.call("operations/hashsum", params))
        return answer.hashsum[0].split()[0] if answer.hashsum else None
