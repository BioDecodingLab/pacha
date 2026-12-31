"""The files of erased media leave every computer and the cloud store (UC-10 V7.2).

The erasure is a signed act, and no file goes before the act passed the arrival check: a computer
that deleted on a refused act would lose a file on the word of someone without the right (D-190,
D-896). Each computer then deletes its own copy. The computer that signed the erasure also deletes
the files of the cloud store, and it keeps what it still owes, so a store that falls silent or
refuses a file only delays the removal. The list of background work shows that removal, since one
call for each file of a card takes minutes, and names the files that stay (UC-50; QA-9).

A clip has no other file to delete here, since no code makes the preview of S11 (D-1061) yet.
"""

import contextlib
import logging
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import peewee

from pacha.media import file_changes
from pacha.media.card_files import fingerprint_of
from pacha.media.ports import MediaPorts
from pacha.media.store_check import photo_names
from pacha.media.store_deletion import StoreDeletion
from pacha.media.store_notices import PhotoName
from pacha.media.store_ports import StoreListing
from pacha.media.store_rules import (
    Checked,
    PathClaims,
    StoreMedium,
    folders_of,
    in_use_beside_erased,
)
from pacha.media.tables import CardMediumRow, MediaRow, RemovalTaskRow, StoreFindingRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, TaskKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId, PersonId, TaskId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.work import (
    CoreClosingError,
    TaskProgress,
    ThreadApart,
    WorkApart,
    answer_of,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

REMOVAL_WORK: Final = "removal of erased files"
"""The name of the removal's work apart; one removal runs at a time on each computer."""

_LOG: Final = logging.getLogger(__name__)
_PATHS_PER_READ: Final = 500
_NAMED_FILES: Final = 5
"""How many files a failed task names; the task of a silent store may leave thousands."""


@dataclass(frozen=True, slots=True)
class _ErasedPath:
    """Where the files of one erased medium may lie, and how to tell them from another medium's.

    Attributes:
        path: The path that the import recorded, in the store and on this computer (D-227).
        claims: The media that claim the path in each folder of the store where the erased medium
            may have a file, the shared folder among them. Each folder is judged alone: a photo
            that carries no GPS and is not retained has no file in the coordinators' folder, so it
            claims none there (SC24 in docs/design/media.md).
    """

    path: str
    claims: Mapping[FolderKind, PathClaims]


_NOWHERE: Final = _ErasedPath("", {})
"""Where the files of a medium lie that a cancelled import withdrew: in no folder."""


@dataclass(eq=False)
class _Removal:
    """The removal of the files that one kind of erasure still owes to the cloud store.

    Attributes:
        kind: The task's kind: the emptying of «Papelera», or an erasure with «Borrar el archivo».
        progress: The report of its task in the list of background work.
        media: The media whose files must go, in the order of their identifiers.
        names: The names by which the coordinator knows the media.
        done_before: The media whose files earlier runs of the task removed.
        removed: How many media this run removed; it changes only on the core's thread.
        staying: The media whose files the store kept, in the order tried.
    """

    kind: TaskKind
    progress: TaskProgress
    media: Sequence[MediaId]
    names: Mapping[MediaId, PhotoName]
    done_before: int
    removed: int = 0
    staying: list[MediaId] = field(default_factory=list)


class ErasedFiles:
    """Deletes the files of the media whose erasure arrived, here and in the cloud store.

    The core starts it after each exchange that handed over what arrived, so the computer that
    signed an erasure removes the store's files right behind the exchange that sent the act
    (D-896), and every other computer drops its copy at its next synchronisation (D-956).
    """

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Keep Media's file and its ports.

        Args:
            own: The module's own file.
            ports: Media's ports: the local store, the clock, this computer's key and person, and
                the list of background work.
        """
        self._own = own
        self._ports = ports
        # The erased media whose path here holds another file, which stays. A card of 3,000 such
        # files, read again after every exchange, would hold the core's thread for most of a
        # minute (D-1059), and no download brings the file of an erased medium back.
        self._replaced_here: set[MediaId] = set()

    def start(self, apart: WorkApart, listing_now: Callable[[], StoreListing]) -> bool:
        """Delete the copies of this computer, then remove from the store what it still owes.

        The core's thread deletes the local copies. A card of 3,000 photos takes as many calls to
        the cloud store, so a thread apart makes them (D-1059), and it never touches Media's file.
        A removal keeps one task until its last file left the store, so a file that the store
        refuses at every exchange shows as one failed task (UC-50 E1).

        Args:
            apart: Runs work on a thread of its own.
            listing_now: Fixes the folders that this computer reaches and gives the store over
                them; it raises ConnectionError before a sign-in.

        Returns:
            True when a removal from the cloud store started.
        """
        self.drop_local_copies()
        person = self._ports.computers.person_of(self._ports.key)
        # The run that still goes on lists its own tasks, and a later start takes up the rest.
        if person is None or apart.runs(REMOVAL_WORK):
            return False
        owed = self._owed_by_kind()
        self._finish_tasks_without_files(owed.keys())
        if not owed:
            return False
        try:
            listing = listing_now()
        except ConnectionError:
            return False
        removals = tuple(self._list_task(kind, person, media) for kind, media in owed.items())
        return apart.run_apart(REMOVAL_WORK, partial(self._remove_apart, listing, removals))

    def drop_local_copies(self) -> int:
        """Delete this computer's copy of each medium whose erasure arrived.

        A file that the system refuses to delete stays for the next exchange. The file of a medium
        in use at the same path stays too, since it may be that medium's only copy while its card
        has not gone up. This computer may have downloaded either medium there, so the SHA-256 of
        the copy tells whose it is (SC22 in docs/design/media.md).

        Returns:
            How many copies went.
        """
        with self._own.bound():
            erased = file_changes.erased_media() - self._replaced_here
        held = self._ports.store.held_among(erased)
        with self._own.bound():
            paths = _paths_of(held)
        dropped = 0
        for medium, erased_path in paths.items():
            # Every medium in use may have a file in the shared folder, so the claims there name
            # each medium whose copy the one path on this computer may hold.
            claims = erased_path.claims[FolderKind.SHARED_FOLDER]
            try:
                if claims.is_shared and not claims.is_of_erased(
                    fingerprint_of(self._ports.store.read(medium))
                ):
                    self._replaced_here.add(medium)
                    continue
                self._ports.store.remove_file(medium)
            except OSError as error:
                # The name of the error tells the cause, and a path could name a person (QA-0).
                _LOG.warning("a copy of an erased file stays here: %s", type(error).__name__)
                continue
            dropped += 1
        return dropped

    def _owed_by_kind(self) -> dict[TaskKind, frozenset[MediaId]]:
        """Give what this computer still has to remove, by the kind of task that shows it.

        Only an erasure with «Borrar el archivo» has a reason, and the emptying of «Papelera» has
        none (GF4 in docs/design/media.md).
        """
        with self._own.bound():
            owed = file_changes.owed_removals(self._ports.key)
        emptied = frozenset(medium for medium, reason in owed.items() if reason is None)
        by_kind = {
            TaskKind.RECYCLE_BIN_EMPTYING: emptied,
            TaskKind.FILE_ERASURE: frozenset(owed) - emptied,
        }
        return {kind: media for kind, media in by_kind.items() if media}

    def _finish_tasks_without_files(self, owing: Collection[TaskKind]) -> None:
        """Finish each task whose last file left just before the core closed.

        Nothing is left to remove for such a task, so no run would ever end it (QA-9).
        """
        with self._own.bound():
            kept = {TaskKind(row.kind): TaskId(uuid.UUID(row.task)) for row in _task_rows()}
        for kind, task in kept.items():
            if kind in owing:
                continue
            # An update that changed the shell's tables may have emptied the list (S2 of D-1061).
            with contextlib.suppress(LookupError):
                self._ports.work.resume(task).finish()
            self._forget_task(kind)

    def _forget_task(self, kind: TaskKind) -> None:
        with self._own.transaction():
            peewee.ModelDelete(RemovalTaskRow).where(RemovalTaskRow.kind == kind.value).execute()

    def _list_task(self, kind: TaskKind, person: PersonId, media: frozenset[MediaId]) -> _Removal:
        """List the task of one kind of removal, with the names of its media."""
        with self._own.bound():
            names = photo_names(media)
        progress = self._task_of(kind, person, len(media))
        return _Removal(kind, progress, sorted(media, key=str), names, progress.progress.units_done)

    def _task_of(self, kind: TaskKind, person: PersonId, count: int) -> TaskProgress:
        """Go on under the task that still has files to remove, or list a new one.

        A coordinator may dismiss a failed task, but nobody can cancel an erasure (UC-50 V1.1), so
        the files that stay then get a new task.
        """
        work = self._ports.work
        with self._own.bound():
            kept = RemovalTaskRow.get_or_none(RemovalTaskRow.kind == kind.value)
        listed = None if kept is None else TaskId(uuid.UUID(kept.task))
        if listed is not None and not work.is_cancelled(listed):
            try:
                progress = work.resume(listed)
            except LookupError:
                # An update that changed the shell's tables emptied the list (S2 of D-1061).
                pass
            else:
                progress.set_total(progress.progress.units_done + count)
                return progress
        progress = work.start(kind, person, count)
        with self._own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            RemovalTaskRow.insert(
                kind=kind.value, task=str(progress.task)
            ).on_conflict_replace().execute()
        return progress

    # The next two methods run on the thread apart, which only calls the cloud store. Each read or
    # write of Media's file and of the list of background work is a step of the core's thread.

    def _remove_apart(
        self, listing: StoreListing, removals: Sequence[_Removal], apart: ThreadApart
    ) -> None:
        """Delete the store's files of each removal, and end each task whatever stops it."""
        for removal in removals:
            failure = None
            try:
                self._remove_files(listing, removal, apart)
            except CoreClosingError:
                # A closing core drops every later step, so the task stays listed as unfinished and
                # the next start of PACHA goes on with it.
                return
            # pylint: disable-next=broad-exception-caught  # A task that no one ends runs for good.
            except Exception as fault:  # noqa: BLE001  # A task that no one ends runs for good.
                _LOG.warning("a removal of erased files stopped: %s", type(fault).__name__)
                failure = "a fault on this computer stopped the removal, which goes on later"
            apart.hand_back(partial(self._end, removal, failure))

    def _remove_files(self, listing: StoreListing, removal: _Removal, apart: ThreadApart) -> None:
        """Delete the files of each medium, past each one that the store refuses.

        A photo with GPS has two files, and each is tried whatever became of the other, since its
        original holds the exact position (D-861). Only at a path that a medium in use has too does
        the store give the SHA-256 of the file first, which costs one more call.

        Raises:
            CoreClosingError: When the core closes before the last file.
        """
        deletion = StoreDeletion(listing)
        for medium in removal.media:
            # The removal of a card takes minutes, and an import beside it may meanwhile send up
            # another photo at the path of an erased one. Each medium's claims are therefore read
            # right before its files go, or that photo would lose its only copy in the store (SC25
            # in docs/design/media.md).
            erased = answer_of(apart, partial(self._path_now, medium))
            left = [
                deletion.delete(
                    folder, erased.path, only_if=claims.is_of_erased if claims.is_shared else None
                )
                for folder, claims in erased.claims.items()
            ]
            if all(left):
                apart.hand_back(partial(self._removed, removal, medium))
            else:
                removal.staying.append(medium)

    # The following steps run on the core's thread.

    def _path_now(self, medium: MediaId) -> _ErasedPath:
        """Read where a medium's files lie and which media in use claim that path by now.

        Returns:
            The path with its claims. A medium whose import was cancelled has neither, since
            nothing of a cancelled card goes up (D-574), so the store owes it no deletion.
        """
        with self._own.bound():
            return _paths_of([medium]).get(medium, _NOWHERE)

    def _removed(self, removal: _Removal, medium: MediaId) -> None:
        """Keep that a medium's files left the store, and advance the task."""
        with self._own.transaction():
            file_changes.note_gone_from_store([medium], self._ports.clock.now())
        removal.removed += 1
        removal.progress.advance(removal.done_before + removal.removed)

    def _end(self, removal: _Removal, failure: str | None) -> None:
        """End the task: finished once every file left, else failed with the files that stay."""
        failure = failure or _naming(removal.staying, removal.names)
        if failure is not None:
            removal.progress.fail(failure)
            return
        removal.progress.finish()
        self._forget_task(removal.kind)


def _task_rows() -> "peewee.ModelSelect[RemovalTaskRow]":
    """Select the tasks that still had files to remove when their last run ended."""
    return RemovalTaskRow.select()


def _naming(staying: Sequence[MediaId], names: Mapping[MediaId, PhotoName]) -> str | None:
    """Say which files the store kept, as the failed task shows them, or None when none stayed.

    For example: «2 files stay in the cloud store until a later exchange removes them:
    IMG_0001.JPG of CAM03_R1, IMG_0002.JPG of CAM03_R1».
    """
    if not staying:
        return None
    alone = len(staying) == 1
    files = "1 file stays" if alone else f"{len(staying)} files stay"
    known = [names[medium] for medium in staying[:_NAMED_FILES] if medium in names]
    listed = [name.file if name.card is None else f"{name.file} of {name.card}" for name in known]
    more = len(staying) - len(listed)
    if more:
        listed.append(f"{more} more")
    them = "it" if alone else "them"
    return f"{files} in the cloud store until a later exchange removes {them}: {', '.join(listed)}"


def _paths_of(media: Collection[MediaId]) -> dict[MediaId, _ErasedPath]:
    """Give the path of each erased medium, with the media in use that claim it in each folder.

    A photo with GPS has its original in the coordinators' folder and its members' copy in the
    shared folder, both at the path that the import recorded (D-861, D-881; SC2 in
    docs/design/media.md).

    Args:
        media: The erased media, each of which a card brought (GF17).

    Returns:
        The path of each medium, in the order of their identifiers.
    """
    paths: dict[MediaId, _ErasedPath] = {}
    wanted = sorted(str(medium) for medium in media)
    # SQLite refuses a query with more variables than its limit, so a group at a time is read.
    for start in range(0, len(wanted), _PATHS_PER_READ):
        erased = _read_where(CardMediumRow.id.in_(wanted[start : start + _PATHS_PER_READ]))
        names = sorted({item.name_in_store for item in erased})
        in_use = in_use_beside_erased(_read_where(CardMediumRow.store_path.in_(names)))
        for item in erased:
            medium, name = item.medium, item.name_in_store
            claims = {
                folder: PathClaims(medium.fingerprints, in_use.get((folder, name), frozenset()))
                for folder in folders_of(medium.file_state, carries_gps=medium.carries_gps)
            }
            paths[medium.id] = _ErasedPath(name, claims)
    return paths


def _read_where(condition: peewee.Expression) -> list[Checked]:
    """Read the card media that a condition picks, as the check of the store reads them."""
    query = (
        CardMediumRow.select(
            CardMediumRow.id,
            CardMediumRow.store_path,
            CardMediumRow.carries_gps,
            CardMediumRow.shared_copy_fingerprint,
            MediaRow.fingerprint,
            MediaRow.file_state,
            StoreFindingRow.kept_state,
        )
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .join(StoreFindingRow, peewee.JOIN.LEFT_OUTER, on=StoreFindingRow.id == CardMediumRow.id)
        .where(condition)
        .order_by(CardMediumRow.id)
        .tuples()
    )
    # Peewee's stubs type a query of tuples as a query of rows, so the cast says what it gives.
    found = cast("Iterable[tuple[str, str, int, str | None, str, str, str | None]]", query)
    return [
        Checked(
            StoreMedium(
                id=MediaId(uuid.UUID(medium)),
                fingerprint=Fingerprint(original),
                # The check's mark hides that a file is marked «retener», so the state before the
                # mark counts.
                file_state=FileState(before_mark or shown),
                carries_gps=bool(carries_gps),
                shared_copy_fingerprint=None if members is None else Fingerprint(members),
            ),
            marked=before_mark is not None,
            store_path=path,
        )
        for medium, path, carries_gps, members, original, shown, before_mark in found
    ]
