"""The check of the media in the cloud store against the fingerprints of their import.

A coordinator's computer lists the media files of the cloud store after an exchange, compares
them with the fingerprints that each import recorded, and keeps what it finds in its own file
(UC-10 E20, E24; D-584). An altered or missing medium is marked unverified, so that it enters no
batch until a coordinator restores the original from the verified backup (UC-14 V5). A medium
whose file matches again is verified again by itself, and no record changes. A file of a medium
marked «borrado» that came back is deleted at once, and a file that no import names stays where
it is (D-956, D-267). The coordinator whose computer ran the check is told of each finding
through the shell, since a finding is no act and no record carries it (D-1056).

No operation of the catalog runs the check, so it stays off MediaService, whose public methods are
the local API's addresses (S1 of D-1061). The core starts it after each exchange that completed,
through ``StoreCheck.start`` (UC-10 E20.1; row SC1 in docs/design/media.md).
"""

import operator
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Final

import peewee

from pacha.media import file_changes, restore_rows, store_marks
from pacha.media.assignment_media import access_lost_here
from pacha.media.ports import MediaPorts
from pacha.media.store_deletion import StoreDeletion
from pacha.media.store_notices import FindingNotice, PhotoName, notice_of
from pacha.media.store_ports import FindingNotices, MediaInStore, StoredFile, StoreListing
from pacha.media.store_rules import (
    MARKING,
    Checked,
    Finding,
    Judgement,
    StoreMedium,
    StoreProblem,
    by_place,
    erased_and_absent,
    judge,
)
from pacha.media.tables import CardMediumRow, CardRow, MediaRow, StoreFindingRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, Role
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import MediaId, PersonId
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.work import ThreadApart, WorkApart

STORE_CHECK_WORK: Final = "store check"
"""The name of the check's work apart; one check runs at a time on each computer."""

_FOLDERS = (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER)
_MARKS = sorted(problem.value for problem in MARKING)
# SQLite refuses a query with more variables than its limit, so the names of the media that the
# findings hold are read in groups: a store of 390,000 files may lose them all at once (QA-6).
_NAMES_PER_READ: Final = 500


@dataclass(frozen=True, slots=True)
class StoreReport:
    """What one run of the check did.

    Attributes:
        judgement: What the check decided from the listing of the store.
        removed: The files that the check deleted from the store.
    """

    judgement: Judgement
    removed: tuple[Finding, ...]


@dataclass(frozen=True, slots=True)
class _KnownBefore:
    """What this computer knew before a run listed the store, against which the run judges it.

    Records arrive while the store is listed, and the listing saw none of what they tell, so the
    core's thread reads these facts first (SC16 in docs/design/media.md).

    Attributes:
        held: The media whose files the store must hold.
        gone: The erased media whose files had left the store.
        missing: The media that an earlier run or a download had marked missing.
    """

    held: frozenset[MediaId]
    gone: frozenset[MediaId]
    missing: frozenset[MediaId]


class StoreCheck:
    """Checks the media files of the cloud store on a coordinator's computer.

    A run reads the whole store, so a second run with nothing new changes nothing, and a run that
    a silent store stopped leaves every mark as it was: an outage is no missing file (QA-9).
    """

    def __init__(
        self,
        own: OwnRows,
        ports: MediaPorts,
        listing: StoreListing,
        in_store: MediaInStore,
        notices: FindingNotices | None,
    ) -> None:
        """Keep the module's file and the ports that reach the store and the coordinator.

        Args:
            own: The module's own file.
            ports: Media's ports; the check reads the clock and the people of the computers.
            listing: The cloud store's media files, which the adapter of ``ports.cloud`` serves.
            in_store: The media that the importing computer recorded as lying in the store.
            notices: The Desktop shell's notices, which tell the coordinator what the check
                found; None where no shell runs, as in some tests.
        """
        self._own = own
        self._ports = ports
        self._listing = listing
        self._in_store = in_store
        self._notices = notices

    def run(self) -> StoreReport | None:
        """Compare the store with the imports, mark and clear media, delete the files erased, tell.

        Only a coordinator's computer runs the check, since only a coordinator restores a file
        or reads the report (UC-10 E20.1). The run lists the store on the caller's thread, so
        the core starts the check through ``start`` instead. Once it keeps its findings, the run
        tells the coordinator of this computer of each one through the shell (UC-10 E20.1, E24.1).
        A file that only this run found missing is told by the next run that still lacks it.

        Returns:
            What the run did, or None when this computer is no coordinator's or the store does
            not answer.
        """
        person = coordinator_here(self._ports)
        if person is None:
            return None
        before = self._known_before()
        try:
            listed = self._listed()
        except ConnectionError:
            return None
        return self._judge_and_keep(person, listed, before)

    def start(self, apart: WorkApart) -> bool:
        """Start the check on a thread of its own, unless this computer is no coordinator's.

        The listing of a store of 390,000 files takes minutes, and the core's thread answers the
        local API and runs every exchange (D-1059), so a thread apart lists the store. It never
        touches Media's file, which only the core's thread may use. Before the listing begins,
        the core's thread reads which media the store must hold: a CardUpload or a brought photo
        that arrives while the store is listed covers files that the listing never saw, so its
        media wait for the next run, since a file still on its way is no missing file (UC-10
        E20.1). The thread apart hands back the rest: the core's thread reads the states of the
        media, judges those media against the listing, deletes the files of erased media that
        came back, writes the findings and tells the coordinator. The states are therefore read
        after the listing, so a record that arrived or a restore that ran meanwhile is not undone
        by an older reading (UC-10 E20.2).

        Args:
            apart: Runs work on a thread of its own.

        Returns:
            True when the check started; False when this computer is no coordinator's or a check
            still runs.
        """
        if not is_coordinator(self._ports):
            return False
        work = partial(self._list_apart, self._known_before())
        return apart.run_apart(STORE_CHECK_WORK, work)

    def _list_apart(self, before: _KnownBefore, apart: ThreadApart) -> None:
        """List the store, then hand the judgement back; this runs on the thread apart."""
        try:
            listed = self._listed()
        except ConnectionError:
            return
        apart.hand_back(partial(self._conclude, listed, before))

    def _conclude(self, listed: dict[FolderKind, list[StoredFile]], before: _KnownBefore) -> None:
        """Judge a listing against the media as they are now; this runs on the core's thread."""
        # The person may have lost her access while the store was listed.
        person = coordinator_here(self._ports)
        if person is not None:
            self._judge_and_keep(person, listed, before)

    def _judge_and_keep(
        self,
        person: PersonId,
        listed: dict[FolderKind, list[StoredFile]],
        before: _KnownBefore,
    ) -> StoreReport:
        """Read the media, judge them against a listing, delete what came back, keep and tell."""
        with self._own.bound():
            checked = _checked()
        judgement = judge(checked, listed, before.held).returned_among(before.gone)
        removed = self._remove_erased(judgement, listed)
        found_at = str(to_column(self._ports.clock.now()))
        self._keep(judgement, removed, found_at)
        self._note_gone(erased_and_absent(checked, listed))
        self._tell(person, judgement.confirmed_among(before.missing), removed, found_at)
        return StoreReport(judgement, removed)

    def _known_before(self) -> _KnownBefore:
        """Read what this computer knows before a run lists the store, on the core's thread.

        A file that had left the store and that the listing shows came back, while the removal by
        the computer that signed the erasure may still go on behind any other file. A file that
        was missing by then has been missing since before the last exchange, which would have
        brought its erasure (UC-10 V7.2, E20.1).
        """
        held = self._held()
        with self._own.bound():
            marked = StoreFindingRow.select(StoreFindingRow.medium).where(
                StoreFindingRow.problem == StoreProblem.MISSING.value
            )
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            missing = frozenset(MediaId(uuid.UUID(row.medium)) for row in marked)
            return _KnownBefore(held=held, gone=file_changes.known_gone(), missing=missing)

    def _held(self) -> frozenset[MediaId]:
        """Name the media whose files the store must hold now; call it on the core's thread.

        They are the card media that a CardUpload covers and the reference photos that experts
        brought, whose file reaches the shared folder before their record does (MA15). A run
        reads them before it lists the store, so each listing is judged against the media that
        existed when it began.
        """
        with self._own.bound():
            on_cards = [
                MediaId(uuid.UUID(row.id))
                # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
                for row in CardMediumRow.select(CardMediumRow.id)
            ]
            brought = [
                MediaId(uuid.UUID(row.id))
                # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
                for row in _brought_rows(MediaRow.id)
            ]
        return self._in_store.recorded(on_cards) | frozenset(brought)

    def _note_gone(self, absent: frozenset[MediaId]) -> None:
        """Keep which erased media the listing no longer shows, so a later run knows a return.

        An erasure that still waits for its arrival check is left out, since the check may refuse
        it (D-190, D-896).
        """
        with self._own.transaction():
            seen = (absent & file_changes.erased_media()) - file_changes.known_gone()
            file_changes.note_gone_from_store(seen, self._ports.clock.now())

    def _listed(self) -> dict[FolderKind, list[StoredFile]]:
        """List each folder of the store that this computer reaches, the shared one first."""
        listed: dict[FolderKind, list[StoredFile]] = {}
        for folder in _FOLDERS:
            try:
                listed[folder] = self._listing.listing(folder)
            except PermissionError:
                continue
        return listed

    def _remove_erased(
        self, judgement: Judgement, listed: dict[FolderKind, list[StoredFile]]
    ) -> tuple[Finding, ...]:
        """Delete each file of a medium marked «borrado» that came back, and name those deleted.

        A listing takes minutes, and an upload may meanwhile have put the file of another medium
        at the same path, so only the file that the listing saw goes (SC22 in
        docs/design/media.md).
        """
        stored, deletion = by_place(listed), StoreDeletion(self._listing)
        return tuple(
            finding
            for finding in judgement.findings
            if finding.problem is StoreProblem.ERASED_AGAIN
            and deletion.delete(
                finding.folder,
                finding.name,
                only_if=partial(operator.eq, stored[finding.folder, finding.name].sha256),
            )
        )

    def _tell(
        self, person: PersonId, judgement: Judgement, removed: Sequence[Finding], found_at: str
    ) -> None:
        """List a notice for each finding that stands and for each file removed in this run.

        A finding that stands gives the same notice at every run of its episode, so the notice
        that an earlier run could not list returns at the next, and the shell lists each one once
        (D-890). The judgement leaves out a file that this run alone found missing, since its
        erasure may still be on its way here. A file of a medium marked «borrado» gives its notice
        only where the check deleted it, so a coordinator whose computer finds the file gone is
        told nothing more (UC-10 E20.1, D-956).
        """
        if self._notices is None:
            return
        with self._own.bound():
            notices = _notices_of(judgement, removed, found_at)
        for notice in notices:
            self._notices.tell(person, notice.kind, notice.text, notice.occasion)

    def _keep(self, judgement: Judgement, removed: Sequence[Finding], found_at: str) -> None:
        """Write the findings and the marks of one run in one transaction."""
        with self._own.transaction():
            old = {row.id: row for row in StoreFindingRow.select()}
            current = _current(judgement)
            for key, finding in current.items():
                store_marks.write_finding(
                    key, finding, found_at, removed=finding in removed, by_download=False
                )
            for key, row in old.items():
                if key not in current and row.problem == StoreProblem.PLANTED:
                    peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == key).execute()
            for medium in sorted(judgement.cleared, key=str):
                store_marks.lift(str(medium))


def coordinator_here(ports: MediaPorts) -> PersonId | None:
    """Name this computer's person when she is a coordinator who keeps her access.

    Only a coordinator's computer runs the check, since only a coordinator restores a file or
    reads the report (UC-10 E20.1). She is also the one whom the check tells.

    Args:
        ports: Media's ports; the check reads the people of the computers.

    Returns:
        The person whose key this computer holds when she holds the coordinator's role now, else
        None.
    """
    computers = ports.computers
    person = computers.person_of(ports.key)
    if person is None or access_lost_here(computers, ports.key):
        return None
    return person if Role.COORDINATOR in ports.people.get_person(person).roles_in_force else None


def is_coordinator(ports: MediaPorts) -> bool:
    """Tell whether this computer's person is a coordinator who keeps her access.

    The core asks first, so a member's computer reads no folder of the store for a check that it
    never runs.

    Args:
        ports: Media's ports; the check reads the people of the computers.

    Returns:
        True when the key of this computer names a person who holds the coordinator's role now.
    """
    return coordinator_here(ports) is not None


def _key_of(finding: Finding) -> str:
    """Name a finding's row: the medium for a mark, else the folder and the file's name."""
    if finding.problem in MARKING and finding.medium is not None:
        return str(finding.medium)
    return f"{finding.folder.value}|{finding.name}"


def _current(judgement: Judgement) -> dict[str, Finding]:
    """Give each finding by its row; two findings that share a row keep the later one."""
    return {_key_of(finding): finding for finding in judgement.findings}


def _notices_of(
    judgement: Judgement, removed: Sequence[Finding], found_at: str
) -> list[FindingNotice]:
    """Make the notices of one run, after its findings are kept; call it inside ``bound()``.

    A mark or a planted file gives the notice of its episode, which the time of the run that
    first found it names, so every later run names the same one. A removed file gives the notice
    of this run, since the file is gone and no later run finds it, so a file that comes back and
    is deleted again gives a new notice each time (UC-10 E20.1, E24.1; D-956).
    """
    standing = {
        key: finding
        for key, finding in _current(judgement).items()
        if finding.problem is not StoreProblem.ERASED_AGAIN
    }
    deleted = {_key_of(finding): finding for finding in removed}
    names = photo_names(
        {
            finding.medium
            for finding in (*standing.values(), *deleted.values())
            if finding.medium is not None
        }
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    first = {row.id: str(row.found_at) for row in StoreFindingRow.select()}

    def named(finding: Finding) -> PhotoName | None:
        return None if finding.medium is None else names.get(finding.medium)

    return [
        *(notice_of(key, finding, first[key], named(finding)) for key, finding in standing.items()),
        *(notice_of(key, finding, found_at, named(finding)) for key, finding in deleted.items()),
    ]


def photo_names(media: Collection[MediaId]) -> dict[MediaId, PhotoName]:
    """Read the file and the card of each medium that a card brought; call it inside ``bound()``.

    Args:
        media: The media.

    Returns:
        The name of each medium. A reference photo that an expert brought has no card, so it has
        no name here.
    """
    if not media:
        return {}
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    labels = {row.id: str(row.label) for row in CardRow.select(CardRow.id, CardRow.label)}
    wanted = sorted(str(medium) for medium in media)
    names: dict[MediaId, PhotoName] = {}
    for start in range(0, len(wanted), _NAMES_PER_READ):
        rows = CardMediumRow.select(
            CardMediumRow.id, CardMediumRow.file_name, CardMediumRow.card
        ).where(CardMediumRow.id.in_(wanted[start : start + _NAMES_PER_READ]))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows:
            names[MediaId(uuid.UUID(row.id))] = PhotoName(str(row.file_name), labels.get(row.card))
    return names


def _checked() -> list[Checked]:
    """Read every medium with the state that the records gave it; call it inside ``bound()``.

    The media are the card's media and the reference photos that experts brought, so no file of
    a brought photo counts as planted (UC-10 E24, E20.1).
    """
    marks = {
        row.id: row
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in StoreFindingRow.select().where(StoreFindingRow.problem.in_(_MARKS))
    }
    paths = {
        row.id: str(row.store_path)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in CardMediumRow.select(CardMediumRow.id, CardMediumRow.store_path)
    }
    checked: list[Checked] = []
    for medium in [*_card_media(), *_brought_media()]:
        mark = marks.get(str(medium.id))
        # A marked medium shows the check's own state, so the rules read the one that the records
        # gave before it (UC-10 E20.2).
        read = (
            medium if mark is None else replace(medium, file_state=FileState(str(mark.kept_state)))
        )
        checked.append(Checked(read, marked=mark is not None, store_path=paths.get(str(medium.id))))
    return checked


def _card_media() -> list[StoreMedium]:
    """Read the media that cards brought, with the columns that the rules need."""
    return [
        StoreMedium(
            id=medium.id,
            fingerprint=medium.fingerprint,
            file_state=medium.file_state,
            carries_gps=medium.carries_gps,
            shared_copy_fingerprint=medium.shared_copy_fingerprint,
        )
        for medium in restore_rows.find_restore_media(None)
    ]


def _brought_rows(*columns: peewee.Field) -> "peewee.ModelSelect[MediaRow]":
    """Select the rows of the reference photos that experts brought: the media that no card holds.

    A brought photo has a row in the table «media» and none in «card_medium».
    """
    return (
        MediaRow.select(*columns)
        .where(MediaRow.id.not_in(CardMediumRow.select(CardMediumRow.id)))
        .order_by(MediaRow.id)
    )


def _brought_media() -> list[StoreMedium]:
    """Read the reference photos that experts brought, with the columns that the rules need.

    A brought photo carries no GPS, so its one file lies in the shared folder, where MA15 writes
    it before its record goes out. The check reads each as a medium without a members' copy and
    without a backup place.
    """
    rows = _brought_rows(MediaRow.id, MediaRow.fingerprint, MediaRow.file_state)
    return [
        StoreMedium(
            id=MediaId(uuid.UUID(row.id)),
            fingerprint=Fingerprint(row.fingerprint),
            file_state=FileState(row.file_state),
            carries_gps=False,
            shared_copy_fingerprint=None,
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows
    ]
