"""The rules of a restore: which files of a backup return to the cloud store, and into which folder.

A restore reads, for each medium it may bring back, the few columns that the rules need and the
places that hold a copy of it that counts (UC-15 V5.4, UC-14 V5.2). The rules decide which parts
of the medium return and where; the service reads each part from the place, checks it and writes
it into the cloud store (restore_from_backup). Each rule is a pure function, so a test checks it
without a file or a place.
"""

from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint

REPAIRABLE: Final = frozenset({FileState.UNVERIFIED, FileState.UNREADABLE})
"""The states of a medium whose file a restore makes available again (Q1 of restore_from_backup).

A file in «Papelera» keeps its state and its 30 days (D-968), and a lost file has no copy that
counts (D-302), so a restore changes no other state.
"""


@dataclass(frozen=True, slots=True)
class RestoreMedium:  # pylint: disable=too-many-instance-attributes  # A restore reads these columns.
    """What a restore knows of one medium and of the places that hold a copy of it that counts.

    Attributes:
        id: The medium.
        fingerprint: The SHA-256 that the import recorded for the original (D-584).
        size_bytes: The original's size, which the room in the cloud store must hold.
        file_state: The medium's state.
        carries_gps: Whether the original carries GPS, so the backup keeps it in its coordinators'
            part (D-861).
        shared_copy_fingerprint: The SHA-256 of the members' copy without GPS of a photo with GPS;
            None when the medium has no such copy (D-881).
        file_name: The file's name on its card, which a failed restore names.
        places: The places not lost whose copy of the medium counts as verified, by name.
        deployment: The deployment of the medium's card, which the restore plan groups by.
        card: The label of the medium's card, which a failed restore names beside the file.
        file_state_reason: The reason that came with the state, which tells how an erased file
            was erased (RQ5 in docs/design/media.md); None when none came.
    """

    id: MediaId
    fingerprint: Fingerprint
    size_bytes: int
    file_state: FileState
    carries_gps: bool
    shared_copy_fingerprint: Fingerprint | None
    file_name: str
    places: tuple[BackupPlaceId, ...]
    deployment: DeploymentId
    card: str
    file_state_reason: str | None


@dataclass(frozen=True, slots=True)
class RestoreRun:
    """What the latest restore run of a request restored and failed (UC-14 V5.2, UC-15 V5.4).

    A medium's rows cannot tell a file that a run wrote from one that never left, nor a healthy
    file whose restore failed its check from one that was never restored, so the run keeps its
    own account, which the result of the same request shows (RQ4 and RQ6 in
    docs/design/media.md).

    Attributes:
        restored: The folder that each medium's file returned to, by medium: the folder of the
            first file that the run wrote. A photo with GPS returns its original to the
            coordinators' folder when the password opened that part, and its members' copy to
            the shared folder when it did not (UC-15 E6.4) or when the cloud store already held
            the original (UC-14 V5.2). A run that wrote no file of the medium shows the folder
            of its first file.
        failed: The media whose files the run failed to restore, because a file failed its check
            or no password or place gave it (UC-15 V5.4, B1; D-584). A medium is in at most one
            of ``restored`` and ``failed``.
        coordinators_part_opened: Whether the password opened the coordinators' part in this
            run: an original of that part came back, or the run had none to read. False when she
            gave no password (UC-15 E6.3).
    """

    restored: Mapping[MediaId, FolderKind]
    failed: frozenset[MediaId]
    coordinators_part_opened: bool


@dataclass(frozen=True, slots=True)
class RestorePart:
    """One file of a medium that a restore reads from a place and writes into the cloud store.

    Attributes:
        fingerprint: The SHA-256 that the file must match as it comes back (D-584).
        locked: Whether the file lies in the coordinators' part of the backup, which only the
            coordinators' backup password opens (D-861).
        folder: The folder of the cloud store that the file returns to (D-354, D-864).
        held: Whether the cloud store already holds the file intact in that folder, so the
            restore neither reads nor writes it (B3 of restore_from_backup).
    """

    fingerprint: Fingerprint
    locked: bool
    folder: FolderKind
    held: bool = False


@dataclass(frozen=True, slots=True)
class RestoreWork:
    """One medium that a restore brings back, from one place.

    Attributes:
        medium: The medium.
        place: The place whose copy the restore reads.
        parts: The files of the medium that return, the original first when it returns, each
            marked when the cloud store already holds it.
    """

    medium: RestoreMedium
    place: BackupPlaceId
    parts: tuple[RestorePart, ...]

    @property
    def reads_locked_part(self) -> bool:
        """Whether the run reads a file of this medium from the coordinators' part of the backup.

        A file that the cloud store holds intact needs no read, so the password opens nothing
        for it (B3 of restore_from_backup).
        """
        return any(part.locked and not part.held for part in self.parts)

    @property
    def restored_folder(self) -> FolderKind:
        """The folder of the first file that the run wrote, which the run notes for the medium.

        A file that the cloud store holds intact is not written (B3 of restore_from_backup), so
        a photo with GPS whose original the store holds and whose members' copy is missing
        returns that copy to the shared folder, and the note says so (UC-14 V5.2). When the
        store holds every file the run wrote none, and the note names the first file's folder.
        """
        return next((part.folder for part in self.parts if not part.held), self.parts[0].folder)

    @property
    def becomes_available(self) -> bool:
        """Whether the medium turns available once every part passes its check.

        Only a damaged or missing file changes state, and only when its original returns, since
        its fingerprint is the original's (Q1 of restore_from_backup). An original that the cloud
        store already holds intact counts as returned, since its file there matches. A photo
        with GPS whose password is lost returns as its members' copy alone and keeps its state
        (UC-15 E6.4).
        """
        return self.medium.file_state in REPAIRABLE and any(
            part.fingerprint == self.medium.fingerprint for part in self.parts
        )


class RestoreFiles(Protocol):
    """The columns of a medium that decide which of its files return.

    A restore reads them from a ``RestoreMedium``, and the check of the cloud store from its own
    medium, which can be a reference photo that no card holds. One rule serves both, with no base
    class between them (C11 of D-1066).
    """

    @property
    def file_state(self) -> FileState:
        """The medium's state."""
        ...

    @property
    def carries_gps(self) -> bool:
        """Whether the original carries GPS."""
        ...

    @property
    def fingerprint(self) -> Fingerprint:
        """The SHA-256 of the original."""
        ...

    @property
    def shared_copy_fingerprint(self) -> Fingerprint | None:
        """The SHA-256 of the members' copy of a photo with GPS, or None when it has none."""
        ...


def restore_parts(medium: RestoreFiles, *, with_password: bool) -> tuple[RestorePart, ...]:
    """Give the files of a medium that a restore brings back, the original first.

    A file erased with «Borrar el archivo» never returns, even while a backup still holds it
    (D-956). A file without GPS returns to the shared folder. A photo with GPS returns its
    original to the coordinators' folder when the password opens that part, and its members'
    copy to the shared folder, so a lost password loses no photo (UC-15 V5.4, E6.3). A file
    marked «retener» returns to the coordinators' folder only (UC-14 V5.2; D-956).

    Args:
        medium: The medium.
        with_password: Whether the coordinator gave the password of the coordinators' part.

    Returns:
        Each file that returns, with its fingerprint, its part of the backup and its folder.
    """
    if medium.file_state is FileState.ERASED:
        return ()
    retained = medium.file_state is FileState.RETAINED
    plain = FolderKind.COORDINATORS_FOLDER if retained else FolderKind.SHARED_FOLDER
    if not medium.carries_gps:
        return (RestorePart(medium.fingerprint, locked=False, folder=plain),)
    parts: list[RestorePart] = []
    if with_password:
        parts.append(
            RestorePart(medium.fingerprint, locked=True, folder=FolderKind.COORDINATORS_FOLDER)
        )
    if medium.shared_copy_fingerprint is not None and not (retained and with_password):
        parts.append(RestorePart(medium.shared_copy_fingerprint, locked=False, folder=plain))
    return tuple(parts)


def place_for(medium: RestoreMedium, named: BackupPlaceId | None) -> BackupPlaceId | None:
    """Give the place whose copy of a medium the restore reads.

    UC-15 V5.1 names the place; UC-14 V5.1 names only the deployment, so the restore reads the
    first place, by name, whose copy counts.

    Args:
        medium: The medium.
        named: The place that the coordinator named, or None.

    Returns:
        The place, or None when no place to read holds a copy of the medium that counts.
    """
    if named is None:
        return medium.places[0] if medium.places else None
    return named if named in medium.places else None


def plan_restore(
    media: Iterable[RestoreMedium], named: BackupPlaceId | None, *, with_password: bool
) -> tuple[list[RestoreWork], list[RestoreMedium]]:
    """Split the media of a restore into the work it does and the damaged files it cannot repair.

    A medium that no place to read holds stays out of the restore, since the backup never held
    it. A damaged or missing one among them cannot be restored, so the restore names it and the
    coordinator imports it again or marks it lost (UC-14 E13.1; D-302).

    Args:
        media: The media that the request names, in the order of their cards and file names.
        named: The place that the coordinator named, or None.
        with_password: Whether the coordinator gave the password of the coordinators' part.

    Returns:
        The work, one item per medium that returns, and the damaged media without a copy.
    """
    work: list[RestoreWork] = []
    unheld: list[RestoreMedium] = []
    for medium in media:
        parts = restore_parts(medium, with_password=with_password)
        if not parts:
            continue
        place = place_for(medium, named)
        if place is not None:
            work.append(RestoreWork(medium, place, parts))
        elif medium.file_state in REPAIRABLE:
            unheld.append(medium)
    return work, unheld


def leave_out_held(
    work: Iterable[RestoreWork], held: AbstractSet[tuple[MediaId, FolderKind]]
) -> list[RestoreWork]:
    """Mark each file that the cloud store already holds intact, and drop the media left idle.

    A restore that stops continues from the last file restored and verified, so its retry reads
    and writes only the files that the cloud store lacks or holds damaged (B3; UC-15 E3.2). The
    same rule restores only the damaged files of a deployment into the current cloud store
    (UC-14 V5.2). A damaged medium whose original the cloud store holds intact stays in the
    work, so its record still makes it available (Q1).

    Args:
        work: The media that the restore would bring back.
        held: Each medium and folder whose file in the cloud store matches its fingerprint.

    Returns:
        The media that still need a file read or a record written.
    """
    left: list[RestoreWork] = []
    for item in work:
        parts = tuple(
            replace(part, held=(item.medium.id, part.folder) in held) for part in item.parts
        )
        marked = replace(item, parts=parts)
        if marked.becomes_available or not all(part.held for part in parts):
            left.append(marked)
    return left


def part_open_at_start(work: Iterable[RestoreWork], *, with_password: bool) -> bool:
    """Tell whether a run counts the coordinators' part as open before it reads any file.

    The part counts as open from the start when she gave a password and no file of the run lies
    in that part, since a place with no such part opens under any password (UC-15 E6.1). Any
    other run opens it once a file of that part comes back (UC-15 E6.3).

    Args:
        work: The media that the run brings back, each part marked when the cloud store holds it.
        with_password: Whether the coordinator gave a password.

    Returns:
        True when the run has a password and no file to read from the coordinators' part.
    """
    return with_password and not any(item.reads_locked_part for item in work)


def bytes_needed(work: Iterable[RestoreWork]) -> int:
    """Give the room in the cloud store that the files of a restore need (X1; UC-15 V5.2).

    A members' copy is its original without the tag segments, so the original's size bounds it,
    as for a backup (MB13 in docs/design/media.md). A file that the cloud store already holds
    takes no new room. The record files stay out of the sum, since a backup holds none of them
    yet (MB7).

    Args:
        work: The media that the restore brings back.

    Returns:
        The bytes needed.
    """
    return sum(item.medium.size_bytes for item in work for part in item.parts if not part.held)
