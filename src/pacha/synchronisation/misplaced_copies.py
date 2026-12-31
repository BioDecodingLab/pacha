"""The removal of a misplaced copy: a record file found in a folder with wider readers (UC-10 E22).

A file counts only in the folder that its signed first line names, so the arrival check rejects a
copy that lies elsewhere (D-581). A copy in a folder with wider readers than its own may still
show what the narrower folder keeps, such as a station's exact position, to people who must not
see it (D-354, D-955). The first coordinator's computer that finds such a copy therefore removes
it from the cloud store at once, as an urgent act, and writes a record that tells every
coordinator what it removed and from where (D-970). A copy in a folder with narrower readers
shows nothing new to anyone, so it stays, and its notice tells the coordinators where it belongs.

A further copy of a file that still holds a text which a coordinator's act took away leaves in the
same way from any folder, its own included, and the blanked copy counts (UC-10 E17.3, D-987).
``StoreRepair`` finds such a copy, since only it reads the copies of the files that count.

A second file, with a number of its own, may bring a record again after an act took the record's
text. ``StoreRepair`` writes that file again without the text, so its other records go on counting,
and the same record tells the coordinators (D-1114, the arbiter's ruling of 25 December 2026).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.enumerations import FolderKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.domain import ROLE_FOLDERS
from pacha.synchronisation.exchange_store import (
    COPY_LEAVES,
    HOLDS_TAKEN_TEXT,
    ExchangeStore,
    FileState,
)
from pacha.synchronisation.file_parts import folder_of_path
from pacha.synchronisation.ports import CloudStore, CloudStoreError, StoredFileMissingError
from pacha.synchronisation.records import (
    MISPLACED_COPY_REMOVAL,
    MisplacedCopyRemovalBody,
    RecordMaker,
)
from pacha.synchronisation.store import MembershipRows

_READERS: Final[Mapping[FolderKind, frozenset[Role]]] = MappingProxyType(
    {
        kind: frozenset(role for role, folders in ROLE_FOLDERS.items() if kind in folders)
        for kind in FolderKind
    }
)
"""The roles that read each folder, from the folders that each role holds (D-354, D-955)."""


def has_wider_readers(found_in: FolderKind, named: FolderKind) -> bool:
    """Say whether a folder lets more roles read than the folder that a file's first line names.

    Every role reads the shared folder; the coordinator, the expert and the specialist read the
    third folder; only the coordinator reads the coordinators' folder. For example, the shared
    folder has wider readers than the coordinators' folder, and the coordinators' folder has
    narrower readers than the third folder.

    Args:
        found_in: The folder where the copy lies.
        named: The folder that the copy's first line names.

    Returns:
        True when every role that reads the named folder reads ``found_in`` and some other role
        reads it too.
    """
    return _READERS[found_in] > _READERS[named]


@dataclass(frozen=True, slots=True)
class MisplacedCopy:
    """A rejected copy that must leave the folder where it lies.

    Attributes:
        path: Where the copy lies in the cloud store.
        copy: The file that the copy's first line names: its key, its folder and its number.
        found_in: The folder that holds the copy.
    """

    path: str
    copy: RecordFileRef
    found_in: FolderKind


def misplaced_copies(store: ExchangeStore, kinds: Mapping[str, FolderKind]) -> list[MisplacedCopy]:
    """List the copies that a coordinator's computer must remove, from the arrival check's rows.

    A file of another organisation is no misplaced copy: it stays where it lies (UC-10 E22.1).
    A folder that ``kinds`` does not name belongs to no known kind, so no copy in it is listed. A
    copy that names such a folder leaves only when it holds a text that an act took away, since
    that text must go whatever folder an edit wrote into the first line (E17.3).

    Args:
        store: The exchange's rows, where the arrival check noted each rejected file.
        kinds: The kind of each folder of the organisation, by the folder's name.

    Returns:
        Each copy in a folder with wider readers than the folder that its first line names, and
        each copy that holds a text which an act took away, ordered by path.
    """
    found: list[MisplacedCopy] = []
    for file in store.files_in(FileState.REJECTED):
        if file.reason not in COPY_LEAVES or file.key is None or file.number is None:
            continue
        found_in = kinds.get(folder_of_path(file.path))
        if found_in is None:
            continue
        named = None if file.folder is None else kinds.get(file.folder)
        misplaced = named is not None and has_wider_readers(found_in, named)
        if file.reason != HOLDS_TAKEN_TEXT and not misplaced:
            continue
        copy = RecordFileRef(computer_key=file.key, folder=str(file.folder), number=file.number)
        found.append(MisplacedCopy(path=file.path, copy=copy, found_in=found_in))
    return found


class CopyRemoval:  # pylint: disable=too-many-instance-attributes  # One field per service the act uses.
    """Removes misplaced copies from the cloud store and records each removal (UC-10 E22.1)."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The act needs each of these services, none twice.
        self,
        *,
        own: OwnFile,
        cloud: CloudStore,
        kinds: Mapping[str, FolderKind],
        outbox: RecordOutbox,
        bus: RecordBus,
        maker: RecordMaker,
        clock: TrustedClock,
    ) -> None:
        """Set the removal over the services it uses.

        Args:
            own: The module's own file, which holds the arrival check's rows and the roles.
            cloud: The cloud store's files, through rclone (D-263).
            kinds: The kind of each folder of the organisation, by the folder's name.
            outbox: The records that wait to be sent.
            bus: The event bus, which hands each new record to the modules (D-1056).
            maker: Makes each record with this computer's key.
            clock: The trusted clock, which dates the roles in force (D-371).
        """
        self._own = own
        self._cloud = cloud
        self._kinds = MappingProxyType(dict(kinds))
        self._outbox = outbox
        self._bus = bus
        self._maker = maker
        self._clock = clock

    def remove_found(self, member: PersonId) -> bool:
        """Remove every copy that the arrival check found, when this computer's person may.

        Only a coordinator's computer removes a copy, since the record of the removal counts only
        from a coordinator in force (D-190, D-970). Another computer rejects the copy and keeps
        none of its lines, so it holds nothing to delete (UC-10 E22.1).

        A deletion that the store refuses, or that finds the store silent, leaves that copy and
        its row, and the removal goes on with the other copies. The next exchange tries again,
        and until then the coordinators' notice names the copy with its reason (UC-10 E17, E22).
        The store's state of writes stays as this computer's writes left it, since only a refused
        write sets it (UC-10 E3.1).

        Args:
            member: The person of this computer.

        Returns:
            True when a removal record now waits in the outbox.
        """
        roles = MembershipRows(self._own.connection).roles_in_force(member, self._clock.now())
        if Role.COORDINATOR not in roles:
            return False
        written = False
        for (copy, found_in), paths in _paths_by_file(self._found()).items():
            removed, _ = self._remove_paths(paths)
            if removed:
                self._record(member, copy, found_in)
                written = True
        return written

    def remove(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Remove each copy of a file from one folder, and record the removal once.

        Two coordinators' computers may find one copy at once. The second finds the file gone,
        writes no record and forgets its row, so the coordinators hear of the removal once
        (UC-10 E22.1). A forgotten row also keeps the copy from a notice of a rejected file.

        Args:
            coordinator: The coordinator whose computer removes the copy.
            misplaced_copy: The file that the copy's first line names.
            found_in: The folder that holds the copy.

        Raises:
            CloudStoreError: When the cloud store did not remove a copy, which keeps its row. A
                copy that the store did remove still has its record.
        """
        paths = _paths_by_file(self._found()).get((misplaced_copy, found_in), [])
        removed, failure = self._remove_paths(paths)
        if removed:
            self._record(coordinator, misplaced_copy, found_in)
        if failure is not None:
            raise failure

    def record_returned_text(self, coordinator: PersonId, file: RecordFileRef) -> None:
        """Record that a file lost a text which it had brought back after an act (UC-10 E17.3).

        Args:
            coordinator: The coordinator whose computer wrote the file again without the text.
            file: The accepted file, which stays in the folder that its first line names, one of
                the organisation's.
        """
        self._record(coordinator, file, self._kinds[file.folder])

    def _found(self) -> list[MisplacedCopy]:
        return misplaced_copies(ExchangeStore(self._own), self._kinds)

    def _remove_paths(self, paths: Sequence[str]) -> tuple[bool, CloudStoreError | None]:
        """Delete each copy from the store and forget the row of each copy that left.

        Returns:
            Whether a deletion removed a copy, and the first failure of the store, if any.
        """
        removed = False
        failure: CloudStoreError | None = None
        left: list[str] = []
        for path in paths:
            try:
                self._cloud.remove_file(path)
                removed = True
            except StoredFileMissingError:
                # Another coordinator's computer removed the copy first, and its record tells
                # every coordinator (D-970).
                pass
            except CloudStoreError as error:
                failure = failure or error
                continue
            left.append(path)
        ExchangeStore(self._own).forget_removable(left)
        return removed, failure

    def _record(self, coordinator: PersonId, copy: RecordFileRef, found_in: FolderKind) -> None:
        body = MisplacedCopyRemovalBody(
            computer_key=copy.computer_key,
            folder=copy.folder,
            number=copy.number,
            found_in=found_in,
        )
        record = self._maker.make(MISPLACED_COPY_REMOVAL, body, author=coordinator)
        self._outbox.append(record)
        # The record reaches the bus only once the outbox holds it, so the urgent act's listener
        # starts its exchange for a record on disk (D-577, D-583).
        self._bus.hand_on_waiting([record])


def folder_kinds(folders: Mapping[FolderKind, str]) -> Mapping[str, FolderKind]:
    """Turn the names of the organisation's folders by kind into the kind of each name.

    Args:
        folders: The name of each folder, by kind.

    Returns:
        The kind of each folder, by its name.
    """
    return MappingProxyType({name: kind for kind, name in folders.items()})


def _paths_by_file(
    found: Sequence[MisplacedCopy],
) -> dict[tuple[RecordFileRef, FolderKind], list[str]]:
    """Group the copies by the file that their first line names and the folder that holds them.

    One removal record names each group, however many copies of the file the folder holds.
    """
    grouped: dict[tuple[RecordFileRef, FolderKind], list[str]] = {}
    for each in found:
        grouped.setdefault((each.copy, each.found_in), []).append(each.path)
    return grouped
