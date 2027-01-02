"""The media of an assignment: they arrive on the holder's computer and leave when it ends.

A person who takes a batch works it from her local store, so the media of the batch's sequences
come from the cloud store once her take counts. They leave her local store by themselves when
the assignment ends, whether it is Complete or closed as Handed back, Reassigned or Cancelled
(UC-01 main.4, V1.4). Annotation decides both moments, and Media asks it through the port
Assignments. Below 2 GB free, the computer receives no more media (D-593).

A coordinator may also assign a batch, or reassign it, from her own computer (UC-07 main.4,
V1.2). The assignment's record then carries her key, so Media serves it on every computer whose
key belongs to the holder, and never on the coordinator's.

The local store also holds the files of the cards imported on this computer, and those never
leave. Media tells the two kinds apart from the records alone: a take brought a file when the
take's batch held its sequence and this computer's key signed no recording of it. An update that
replaces Media's tables replays the records, so the rule holds across it (S2 of D-1061).

For example, an annotator takes a batch of 24 sequences with 70 photos, and her take counts. The
next preparation downloads the 70 photos and lists the download in her background work. Once her
assignment is Complete, the next preparation removes the 70 photos, and the cloud store keeps
them.

The running core prepares through ``AssignmentMedia.start``, whose downloads run on a thread of
their own, so the core's thread keeps answering the window and exchanging records meanwhile
(D-1059). That thread asks for the disk's free space, fetches each file and checks its bytes. It
never touches a module's file or a file of the local store: it hands each fetched file back as a
step and waits until the core's thread has kept it, so one file at a time lies in memory.
"""

import dataclasses
import logging
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from functools import partial
from typing import Final, cast

from pacha.media import store_marks
from pacha.media.card_files import MediaDigests
from pacha.media.download_tasks import listed_downloads, stopped_takes, take_restarts
from pacha.media.ports import Computers, MediaInStore, MediaPorts, MediaStore
from pacha.media.records import media_recorded_by
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.shortfall import Lack, ShortfallReports
from pacha.media.store_ports import CloudReach
from pacha.media.store_rules import Finding, StoreProblem
from pacha.media.tables import CardMediumRow, MediaRow, TakenBatchRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, Role, TaskKind
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    ComputerKeyId,
    MediaId,
    PersonId,
    RecordId,
    SequenceId,
    TaskId,
)
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.work import (
    CoreClosingError,
    SameThread,
    TaskProgress,
    ThreadApart,
    WorkApart,
    answer_of,
)

_LOG: Final = logging.getLogger(__name__)

DOWNLOAD_WORK: Final = "media download"
"""The name of the downloads' work apart; one such run goes on at a time on each computer."""

# A lost medium has no copy left, and an erased one left the cloud store, so no assignment can
# bring either back (D-302, D-956).
_NOT_IN_THE_CLOUD: Final = frozenset({FileState.LOST.value, FileState.ERASED.value})

# SQLite caps the parameters of one statement, so a long list of identifiers goes in parts.
_CHUNK: Final = 500


def fits_above_floor(free_bytes: int, size_bytes: int) -> bool:
    """Tell whether a file fits in the room that the local store has above its 2 GB floor.

    A file that would leave less than 2 GB free does not arrive, so a computer with less than
    2 GB free receives nothing more (D-593, UC-01 E5, UC-10 E7). With 2 GB and 10 MB free, a
    file of 10 MB fits and one of 10 MB and 1 byte does not.

    Args:
        free_bytes: The free bytes of the volume that holds the local store.
        size_bytes: The file's size in bytes.

    Returns:
        True when the file leaves at least 2 GB free.
    """
    return size_bytes <= free_bytes - MINIMUM_FREE_BYTES


def access_lost_here(computers: Computers, key: ComputerKeyId) -> bool:
    """Tell whether the person whose key this computer holds has lost her access.

    From that moment the computer receives no media, and its next start erases the organisation's
    copy (D-769). Synchronisation decides it from her removal, her inactive status and the
    storage's refusal of the shared folder (UC-36 main-delete.2, main-update.2). A role granted to
    her again, or an exchange that reaches the folder again, gives the access back (UC-36 V3).

    Args:
        computers: Synchronisation's people of the computers' keys, with its rule of lost access.
        key: This computer's key, by its full fingerprint.

    Returns:
        True while she has no access.
    """
    return computers.has_lost_access(key)


@dataclasses.dataclass(frozen=True)
class Take:
    """A take or an assignment of a batch, as Media noted it (UC-01 main.3, UC-07 main.4).

    Attributes:
        batch: The batch taken or assigned.
        holder: The person who holds it.
        signed_by: The key of the computer that signed its record, by its full fingerprint.
    """

    batch: BatchId
    holder: PersonId
    signed_by: ComputerKeyId


@dataclasses.dataclass(frozen=True)
class WantedMedium:
    """A medium that an open assignment needs in the local store.

    Attributes:
        id: The medium.
        size_bytes: The size of its original, which the room counts.
        fingerprints: The SHA-256 of its original and, for a photo with GPS, of the copy without
            GPS that a member receives (D-354, D-584).
    """

    id: MediaId
    size_bytes: int
    fingerprints: frozenset[Fingerprint]


@dataclasses.dataclass(frozen=True)
class OpenTake:
    """A take or an assignment that is open and whose media this computer prepares.

    Attributes:
        holder: The person who holds the batch.
        batch: The batch.
        record: The latest record that gave her the batch here. Her background work names the
            record, so a batch that she takes again after its end starts a download of its own,
            whatever became of the earlier one.
    """

    holder: PersonId
    batch: BatchId
    record: RecordId


@dataclasses.dataclass(frozen=True)
class Preparation:
    """What one preparation does: the files to remove and, by take, the files to download.

    Attributes:
        removed: The media that takes brought here and that no open assignment needs any more.
        wanted: The media that each open take needs and the local store lacks, in the order of
            their identifiers. The takes stand in the order that they download.
    """

    removed: frozenset[MediaId]
    wanted: Mapping[OpenTake, tuple[WantedMedium, ...]]


def plan(
    needed: Mapping[OpenTake, Iterable[WantedMedium]],
    brought: frozenset[MediaId],
    imported: frozenset[MediaId],
    held: frozenset[MediaId],
) -> Preparation:
    """Plan a preparation from the media that each open take needs and what the store holds.

    The takes download in the order of their holders' identifiers, and the takes of one holder in
    the order of their batches', so every run brings the same batch first. A medium that two takes
    need downloads once, for the first of them. A file leaves when the store holds it, a take may
    have brought it, this computer did not import it, and no open assignment needs it.

    Args:
        needed: The media of each open take.
        brought: The media of every sequence that a batch of the takes served here held.
        imported: The media whose recording this computer signed, which never leave.
        held: The media whose file the local store holds.

    Returns:
        The plan.
    """
    still_needed = {medium.id for media in needed.values() for medium in media}
    taken: set[MediaId] = set()
    wanted: dict[OpenTake, tuple[WantedMedium, ...]] = {}
    for take in sorted(needed, key=_download_order):
        missing = sorted(
            (m for m in needed[take] if m.id not in held and m.id not in taken),
            key=lambda medium: str(medium.id),
        )
        taken.update(medium.id for medium in missing)
        if missing:
            wanted[take] = tuple(missing)
    return Preparation(frozenset((brought & held) - imported - still_needed), wanted)


def _download_order(take: OpenTake) -> tuple[str, str]:
    """Sort the takes as a run brings them, which ``plan`` and the report of room both follow."""
    return str(take.holder), str(take.batch)


def takes_for(computer: ComputerKeyId, person: PersonId | None) -> dict[Take, RecordId]:
    """Read the takes that a computer signed and those its person holds; call it in ``bound()``.

    Args:
        computer: The computer's key, by its full fingerprint.
        person: The person whose key the computer holds; None while that key is unknown.

    Returns:
        The takes, each once with its latest record, in the order of their batches, holders and
        keys. A record's identifier starts with its time, so the greatest is the latest (D-1091).
    """
    signed_here = TakenBatchRow.computer == str(computer)
    condition = signed_here if person is None else signed_here | (TakenBatchRow.holder == person)
    found: dict[Take, RecordId] = {}
    # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
    for row in TakenBatchRow.select().where(condition):
        holder = PersonId(_uuid(row.holder))
        take = Take(BatchId(_uuid(row.batch)), holder, ComputerKeyId(row.computer))
        record = RecordId(_uuid(row.id))
        found[take] = max(record, found.get(take, record))
    ordered = sorted(found, key=lambda take: (str(take.batch), str(take.holder), take.signed_by))
    return {take: found[take] for take in ordered}


def served_here(
    take: Take, computer: ComputerKeyId, person: PersonId | None, signer: PersonId | None
) -> bool:
    """Tell whether this computer prepares the media of a take or an assignment.

    A take serves the computer that signed it, where its room check ran (UC-01 E5). An
    assignment that another person's key signed serves every computer of the holder and never
    the coordinator's, since she does not work the batch (UC-07 main.4). For example, Ivo's take
    on his desktop stays on the desktop, while a coordinator's assignment to Ivo reaches his
    desktop and his laptop. A record whose key no registration names yet counts as a take.

    Args:
        take: The take or the assignment.
        computer: This computer's key, by its full fingerprint.
        person: The person whose key this computer holds; None while that key is unknown.
        signer: The person whose key signed the record; None while that key is unknown.

    Returns:
        True when this computer prepares its media.
    """
    if signer is None or signer == take.holder:
        return take.signed_by == computer
    return person is not None and take.holder == person


def in_chunks(identifiers: Iterable[uuid.UUID]) -> Iterator[list[str]]:
    """Give identifiers as the text that Media's file keeps, in parts that one statement takes.

    Args:
        identifiers: The identifiers, such as those of some sequences or media.

    Yields:
        At most 500 texts at a time, in sorted order.
    """
    texts = sorted(map(str, identifiers))
    for start in range(0, len(texts), _CHUNK):
        yield texts[start : start + _CHUNK]


def remove_files(store: MediaStore, media: Iterable[MediaId]) -> int:
    """Remove the local files of some media, and leave each file that this computer refuses.

    Windows refuses to remove a file that another program holds open. The file then stays for a
    later run, and one such file keeps no other from leaving (D-769, UC-01 main.4).

    Args:
        store: The local store.
        media: The media whose files leave.

    Returns:
        How many files left.
    """
    removed = 0
    for medium in sorted(media, key=str):
        try:
            store.remove_file(medium)
        except OSError as refusal:
            _LOG.warning("a file of the local store stays: %s", type(refusal).__name__)
        else:
            removed += 1
    return removed


def media_of(sequences: set[SequenceId], *, keeps_retained: bool) -> list[WantedMedium]:
    """Read the media of some sequences that the cloud store can still give this computer.

    A file marked «retener» lies in the coordinators' folder, so only a coordinator's computer
    can bring it, and a member's computer never asks for it (UC-10 V7.2, D-956).

    Args:
        sequences: The sequences.
        keeps_retained: Whether this computer belongs to a coordinator.

    Returns:
        Their media, in the order of their identifiers; call it inside ``own.bound()``.
    """
    gone = _NOT_IN_THE_CLOUD if keeps_retained else _NOT_IN_THE_CLOUD | {FileState.RETAINED.value}
    found: list[WantedMedium] = []
    for chunk in in_chunks(sequences):
        rows = (
            CardMediumRow.select(
                CardMediumRow.id,
                MediaRow.size_bytes,
                MediaRow.fingerprint,
                CardMediumRow.shared_copy_fingerprint,
            )
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .where(CardMediumRow.sequence.in_(chunk) & MediaRow.file_state.not_in(sorted(gone)))
            .tuples()
        )
        # Peewee's stubs type a query of tuples as no iterable, so the cast states the columns.
        columns = cast("Iterable[tuple[str, int, str, str | None]]", rows)
        found.extend(_wanted(*row) for row in columns)
    return sorted(found, key=lambda medium: str(medium.id))


def media_in(sequences: set[SequenceId]) -> frozenset[MediaId]:
    """Read every medium of some sequences, lost and erased ones included.

    An erased file leaves the cloud store and every computer at its next update, so the media
    that a take brought include the erased ones (D-956).

    Args:
        sequences: The sequences.

    Returns:
        Their media; call it inside ``own.bound()``.
    """
    found: set[MediaId] = set()
    for chunk in in_chunks(sequences):
        rows = CardMediumRow.select(CardMediumRow.id).where(CardMediumRow.sequence.in_(chunk))
        # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
        found.update(MediaId(_uuid(row.id)) for row in rows)
    return frozenset(found)


@dataclasses.dataclass(frozen=True)
class _Needs:
    """What the takes on this computer need now, and what its local store holds of it.

    Attributes:
        needed: The media of each open take.
        brought: The media of every sequence that a batch of the takes served here held.
        imported: The media among them whose recording this computer signed.
        held: The brought media whose file the local store holds.
    """

    needed: Mapping[OpenTake, list[WantedMedium]]
    brought: frozenset[MediaId]
    imported: frozenset[MediaId]
    held: frozenset[MediaId]

    def leaving(self) -> frozenset[MediaId]:
        """Give the media whose files no open assignment needs any more."""
        return plan(self.needed, self.brought, self.imported, self.held).removed

    def lacking(self, stopped: frozenset[RecordId], *, running: bool) -> list[Lack]:
        """Give what each take lacks here, in the order in which a run brings the takes.

        A take that lacks nothing is here too, since its report ends. The takes whose download the
        person cancelled count, since their media still have no room, and they come last, because
        no run brings them before she starts them again.

        A download that runs holds only the takes that were there when it started. The takes then
        go in the order of their records, whose identifiers start with their time, so a batch
        taken since comes after the ones that are arriving.

        Args:
            stopped: The records of the takes whose download the person cancelled.
            running: Whether a download goes on.

        Returns:
            One item for each open take.
        """

        def place(take: OpenTake) -> tuple[bool, tuple[str, ...]]:
            order = (str(take.record),) if running else _download_order(take)
            return take.record in stopped, order

        ordered = sorted(self.needed, key=place)
        return [
            Lack(
                assignment=take.record,
                holder=take.holder,
                batch=take.batch,
                sizes={m.id: m.size_bytes for m in self.needed[take] if m.id not in self.held},
            )
            for take in ordered
        ]

    def here(self, take: OpenTake) -> int:
        """Count the media of a take whose files the local store holds."""
        return sum(1 for medium in self.needed[take] if medium.id in self.held)

    def missing(
        self, stopped: frozenset[RecordId] = frozenset()
    ) -> Mapping[OpenTake, tuple[WantedMedium, ...]]:
        """Give the media that each take still needs here, in the order that they download.

        Args:
            stopped: The records of the takes whose download the person cancelled. A medium that
                another take needs too then downloads for that one.

        Returns:
            The media of each take that lacks any.
        """
        going = {take: media for take, media in self.needed.items() if take.record not in stopped}
        return plan(going, self.brought, self.imported, self.held).wanted


@dataclasses.dataclass(frozen=True)
class _Download:
    """The download of one take's media, as the run planned it.

    Attributes:
        take: The take whose media arrive.
        media: The media that the local store lacks.
        listed: The task to go on with, which an earlier run left unfinished or the person
            started again, or None to list a new one.
        here: How many of the take's media the local store held already.
    """

    take: OpenTake
    media: tuple[WantedMedium, ...]
    listed: TaskId | None = None
    here: int = 0


@dataclasses.dataclass(eq=False)
class _Arrivals:
    """How far a run brought one download; its counts change only on the core's thread.

    Attributes:
        download: The download.
        progress: The report of its task in the list of background work.
        done_before: The files that earlier runs of the task brought and that are still here.
        kept: The files that this run brought.
        refused: The files that this run did not find, or found altered.
        unwritten: The files that came whole and that this computer could not write.
    """

    download: _Download
    progress: TaskProgress
    done_before: int
    kept: int = 0
    refused: int = 0
    unwritten: int = 0

    def failure(self) -> str | None:
        """Say which files the run lacks and why, or give None when it brought every one."""
        reasons: list[str] = []
        if self.refused:
            reasons.append(f"{_files(self.refused)} did not arrive whole from the cloud store")
        if self.unwritten:
            reasons.append(f"{_files(self.unwritten)} could not be written on this computer")
        return "; ".join(reasons) or None


type _Fetched = bytes | StoreProblem
"""What the cloud store gave for a medium: the file that matches it, or why none may be kept."""


class AssignmentMedia:
    """Brings the media of this computer's open assignments and removes those of ended ones.

    No operation of the catalog runs it, so it stays off MediaService, whose public methods are
    the local API's addresses (S1 of D-1061). The core runs ``start`` after each exchange, once
    the arrived records reached the subscribers.

    Each run reads every take that this computer serves and what its assignment needs now. A run
    that a cancel, a full disk or a silent cloud store stopped therefore continues at a later
    run, and a second run with nothing new changes nothing (QA-9). A file that this computer
    cannot write or remove waits for a later run too, and holds no other file back.
    """

    def __init__(self, own: OwnRows, ports: MediaPorts, in_store: MediaInStore) -> None:
        """Keep the module's file and the ports that reach Annotation and both stores.

        Args:
            own: The module's own file.
            ports: Media's ports.
            in_store: The media that the importing computer recorded as lying in the cloud store,
                so a download marks no medium that still uploads (UC-10 E20.1).
        """
        self._own = own
        self._ports = ports
        self._in_store = in_store
        self._shortfalls = ShortfallReports(own, ports)

    def prepare(self) -> None:
        """Remove the files that no open assignment needs, then download the missing ones.

        The run downloads on the caller's thread and lists a new task for each take, so the core
        prepares through ``start`` instead. The two share every rule of a download.
        """
        needs = self._needs()
        remove_files(self._ports.store, needs.leaving())
        downloads = [_Download(take, media) for take, media in needs.missing().items()]
        self._bring(downloads, self._ports.cloud.fetch, SameThread())

    def start(self, apart: WorkApart, reach: CloudReach) -> bool:
        """Remove the files that no open assignment needs, then start the missing ones' download.

        Before the download, the run reports each open assignment whose missing media do not fit
        above the floor, and ends the report of one whose media fit now (UC-07 E8.1).

        The caller's thread is the core's: it reads the module files, removes files and lists the
        tasks, and a thread apart downloads. While a download runs, a later start only removes
        files, and the first start after the download's end reads what is still missing. Before
        a sign-in no store answers, so the start lists nothing and the next exchange tries again.
        The computer of a person who lost her access starts nothing, so no download brings back
        the copy that its next start erases whole (UC-36 main-delete.2, main-update.2, D-769).

        A take keeps one task until its media are here: a download that failed, or that the
        core's closing cut, goes on under its own task (UC-50 V3). A take whose download the
        person cancelled or dismissed waits until she starts it again, and then goes on under
        that task too (UC-50 V1, V5; D-575).

        Args:
            apart: Runs work on a thread of its own.
            reach: Fixes the cloud store that the thread apart may use.

        Returns:
            True when a download started.
        """
        if access_lost_here(self._ports.computers, self._ports.key):
            return False
        needs = self._needs()
        remove_files(self._ports.store, needs.leaving())
        # A batch taken while another downloads is reported at once (UC-07 E8.1).
        running = apart.runs(DOWNLOAD_WORK)
        stopped = stopped_takes(self._own, self._ports)
        self._shortfalls.update(needs.lacking(stopped, running=running))
        # A running download ends its own task, so the list is read only once none runs.
        if running:
            return False
        downloads = self._downloads_left(needs)
        media = {medium.id for download in downloads for medium in download.media}
        if not media:
            return False
        try:
            cloud = reach.cloud_for(media)
        except ConnectionError:
            return False
        return apart.run_apart(DOWNLOAD_WORK, partial(self._bring, downloads, cloud.fetch))

    def _downloads_left(self, needs: _Needs) -> list[_Download]:
        """Give the downloads that this run brings, each under the task that it already has."""
        listed = listed_downloads(self._own, self._ports)
        downloads = [
            _Download(take, media, listed.unfinished.get(take.record), needs.here(take))
            for take, media in needs.missing(listed.stopped).items()
        ]
        going = {download.listed for download in downloads}
        for task in listed.unfinished.values():
            # Nothing is left to bring for the task: the core closed before the last file's step
            # ended it, the assignment ended first, or the person cancelled at the last file and
            # started the task again. No other run would ever end it.
            if task not in going:
                self._ports.work.resume(task).finish()
        return downloads

    def _needs(self) -> _Needs:
        """Read what the open takes need, and what the local store holds of it."""
        open_sequences, taken_sequences = self._sequences_of_takes()
        keeps_retained = self._keeps_retained()
        with self._own.bound():
            needed = {
                take: media_of(found, keeps_retained=keeps_retained)
                for take, found in open_sequences.items()
            }
            brought = media_in(taken_sequences)
            imported = frozenset(media_recorded_by(brought, self._ports.key))
        # A batch has held every sequence that it holds now, so the brought media include the
        # needed ones, and one lookup answers for both (QA-6).
        return _Needs(needed, brought, imported, self._ports.store.held_among(brought))

    def _keeps_retained(self) -> bool:
        """Tell whether this computer may bring the files marked «retener» (D-956).

        Only a coordinator may. The roles are read only when a file holds the mark, since most
        organisations never use it.
        """
        with self._own.bound():
            marked = MediaRow.select().where(MediaRow.file_state == FileState.RETAINED.value)
            if not marked.exists():
                return False
        person = self._ports.computers.person_of(self._ports.key)
        if person is None:
            return False
        return Role.COORDINATOR in self._ports.people.get_person(person).roles_in_force

    def _sequences_of_takes(self) -> tuple[dict[OpenTake, set[SequenceId]], set[SequenceId]]:
        """Read the takes that this computer serves: each open take's sequences, and all taken.

        Returns:
            The sequences that the batch of each open take holds now, and every sequence that a
            batch of the takes served here has held.
        """
        assignments = self._ports.assignments
        computers = self._ports.computers
        here = self._ports.key
        person = computers.person_of(self._ports.key)
        with self._own.bound():
            takes = takes_for(here, person)
        signers = {take.signed_by: computers.person_of(take.signed_by) for take in takes}
        latest: dict[tuple[PersonId, BatchId], RecordId] = {}
        for take, record in takes.items():
            if served_here(take, here, person, signers[take.signed_by]):
                held = (take.holder, take.batch)
                latest[held] = max(record, latest.get(held, record))
        open_sequences: dict[OpenTake, set[SequenceId]] = {}
        taken_sequences: set[SequenceId] = set()
        for (holder, batch), record in latest.items():
            taken_sequences.update(assignments.sequences_ever_in(batch))
            if assignments.is_open(holder, batch):
                open_sequences[OpenTake(holder, batch, record)] = set(
                    assignments.sequences_of(batch)
                )
        return open_sequences, taken_sequences

    # The next two methods run on the downloading thread, which ``prepare`` lends and ``start``
    # gives apart. They ask for the disk's free space, call the cloud store and hash bytes; every
    # read or write of a module's file, of the local store's files or of the list of background
    # work is a step of the core's thread.

    def _bring(
        self, downloads: list[_Download], fetch: Callable[[MediaId], bytes], apart: ThreadApart
    ) -> None:
        """Bring the media of each take, until the disk is full or the store does not answer."""
        try:
            for download in downloads:
                arrivals = answer_of(apart, partial(self._begin, download))
                # A take whose media are no longer hers begins nothing, and the next one may go on.
                if arrivals is not None and not self._bring_or_fail(arrivals, fetch, apart):
                    return
        except CoreClosingError:
            # The next start of PACHA goes on with the same task and the files still missing.
            return

    def _bring_or_fail(
        self, arrivals: _Arrivals, fetch: Callable[[MediaId], bytes], apart: ThreadApart
    ) -> bool:
        """Bring one take's media, and fail its task when a fault that no rule names stops it.

        A task that nobody ends would show Running for good (QA-9). The fault may lie in this
        take's files alone, so the run goes on with the next take, and the log names the fault.
        """
        try:
            return self._bring_files(arrivals, fetch, apart)
        except CoreClosingError:
            raise
        # pylint: disable-next=broad-exception-caught  # The task must end, whatever stopped it.
        except Exception as fault:  # noqa: BLE001  # The task must end, whatever stopped it.
            _LOG.warning("a download of media stopped: %s", type(fault).__name__)
            failure = "a fault on this computer stopped the download, which goes on later"
            answer_of(apart, partial(self._fail, arrivals, failure))
            return True

    def _bring_files(
        self, arrivals: _Arrivals, fetch: Callable[[MediaId], bytes], apart: ThreadApart
    ) -> bool:
        """Bring one take's media, and tell whether the run may go on with the next take.

        A cancel ends this download alone. A full disk or a silent cloud store ends the run,
        since the next take's files would meet the same fault.
        """
        media = arrivals.download.media
        for done, medium in enumerate(media):
            if not fits_above_floor(self._ports.store.free_space(), medium.size_bytes):
                left = _files(len(media) - done)
                failure = f"{left} did not arrive, because the computer keeps 2 GB free"
                answer_of(apart, partial(self._fail, arrivals, failure))
                return False
            fetched: _Fetched
            try:
                fetched = _checked(medium, fetch(medium.id))
            except FileNotFoundError:
                fetched = StoreProblem.MISSING
            except ConnectionError:
                failure = "the cloud store does not answer, so the media wait for it"
                answer_of(apart, partial(self._fail, arrivals, failure))
                return False
            if not answer_of(apart, partial(self._arrived, arrivals, medium, fetched)):
                return True
        answer_of(apart, partial(self._end, arrivals))
        return True

    # The following steps run on the core's thread.

    def _begin(self, download: _Download) -> _Arrivals | None:
        """List a take's download for its holder, or give None once the media are no longer hers."""
        take = download.take
        if access_lost_here(self._ports.computers, self._ports.key) or not self._is_open(take):
            return None
        work = self._ports.work
        if download.listed is None:
            count = len(download.media)
            progress = work.start(TaskKind.DOWNLOAD, take.holder, count, works_on=take.record)
            return _Arrivals(download, progress, done_before=0)
        progress = work.resume(download.listed)
        # The task runs from here on, so a later cancel comes after every restart that she made
        # until now, and only a new restart ends that cancel (UC-50 V1.2, V5).
        take_restarts(self._own, download.listed)
        # An erasure takes files that an earlier run brought, and so does the end of a sequence's
        # place in the batch. The task counts those still here, and the list refuses a count
        # that falls, so the total never drops below what the list shows (D-769).
        shown = progress.progress.units_done
        done_before = min(shown, download.here)
        progress.set_total(max(shown, done_before + len(download.media)))
        return _Arrivals(download, progress, done_before)

    def _is_open(self, take: OpenTake) -> bool:
        return self._ports.assignments.is_open(take.holder, take.batch)

    def _arrived(self, arrivals: _Arrivals, medium: WantedMedium, fetched: _Fetched) -> bool:
        """Keep a fetched file, and tell whether the take's next file may come.

        An exchange that ran while the file travelled may have ended the assignment, or the
        person's access, so no file of either stays here. The end of the assignment finishes the
        task, which has nothing left to bring. A lost access fails it, so the download goes on
        once a role granted again makes her active (UC-36 V3, D-769).
        """
        if access_lost_here(self._ports.computers, self._ports.key):
            self._fail(arrivals, "this person has no access now, so no more media arrive")
            return False
        if not self._is_open(arrivals.download.take):
            arrivals.progress.finish()
            return False
        if isinstance(fetched, StoreProblem):
            arrivals.refused += 1
            self._mark_or_lift(medium, fetched)
        else:
            self._keep(arrivals, medium, fetched)
            self._mark_or_lift(medium, None)
        # The task counts the files that are here, so a later run goes on from them; each file
        # still asks whether the person cancelled. After an erasure the list keeps the count that
        # it shows until as many files are here again.
        here = arrivals.done_before + arrivals.kept
        if arrivals.progress.advance(max(arrivals.progress.progress.units_done, here)):
            return True
        arrivals.progress.stopped()
        return False

    def _keep(self, arrivals: _Arrivals, medium: WantedMedium, content: bytes) -> None:
        """Write a file that came whole, or count it as unwritten when this computer cannot.

        The disk may refuse the file. A path that a Mac recorded may also name another drive on
        Windows, such as ``5:10 CAM03``, so the local store refuses to write there.
        """
        try:
            self._ports.store.receive_file(medium.id, content)
        except (OSError, ValueError) as refusal:
            _LOG.warning("the local store kept no file: %s", type(refusal).__name__)
            arrivals.unwritten += 1
        else:
            arrivals.kept += 1

    def _end(self, arrivals: _Arrivals) -> None:
        failure = arrivals.failure()
        if failure is None:
            arrivals.progress.finish()
        else:
            self._fail(arrivals, failure)

    def _fail(self, arrivals: _Arrivals, failure: str) -> None:
        """Fail the download, unless the person cancelled it since its last file (UC-50 V1)."""
        if self._ports.work.is_cancelled(arrivals.progress.task):
            arrivals.progress.stopped()
        else:
            arrivals.progress.fail(failure)

    def _mark_or_lift(self, medium: WantedMedium, problem: StoreProblem | None) -> None:
        """Mark a medium unverified when its download is missing or altered, or lift the mark.

        A computer that receives a medium finds, as a coordinator's check does, that the cloud
        store lost it or holds another file, so no batch offers the medium until a coordinator
        restores it. Only a medium that the importing computer recorded as lying in the store has
        such a file: while the medium still uploads, its file is on its way and the download
        marks nothing, so the next download looks again (UC-10 E20.1).

        A download that matches verifies the medium again by itself, but only when a download set
        the mark (UC-10 E20.2). A mark of the check stays until the check or a later record
        ends it: the download of a coordinator reads the original first, and an intact original
        says nothing about the members' copy that the check found altered. A download that finds
        a problem under the check's mark only sets the time of the mark's latest run to its own,
        so a restore made before the download does not end the mark, and the check stays the
        mark's owner (SC9 in docs/design/media.md).
        """
        if problem is not None and medium.id not in self._in_store.recorded({medium.id}):
            return
        key = str(medium.id)
        with self._own.transaction():
            if problem is None:
                store_marks.lift_download_mark(key)
                return
            if MediaRow.get_or_none(MediaRow.id == key) is None:
                return
            found_at = str(to_column(self._ports.clock.now()))
            earlier = store_marks.marking_of(key)
            if earlier is not None and not earlier.by_download:
                store_marks.confirm_mark(key, found_at)
                return
            # A download reads the first folder that holds the file and cannot tell which, so the
            # finding names the shared folder, which every computer reaches; the check names the
            # exact folder when it marks the medium itself (SC9 in docs/design/media.md).
            found = Finding(problem, FolderKind.SHARED_FOLDER, key, medium.id)
            store_marks.write_finding(key, found, found_at, removed=False, by_download=True)


def _checked(medium: WantedMedium, content: bytes) -> _Fetched:
    """Check a fetched file by its SHA-256, which must be one of its medium's (D-584)."""
    if MediaDigests.of(content).fingerprint not in medium.fingerprints:
        return StoreProblem.ALTERED
    return content


def _files(count: int) -> str:
    """Write a count of files as the background work shows it, such as «1 file» or «3 files»."""
    return "1 file" if count == 1 else f"{count} files"


def _wanted(identifier: str, size: int, fingerprint: str, shared: str | None) -> WantedMedium:
    """Read one medium that an assignment needs from the columns of its joined row."""
    fingerprints = {Fingerprint(fingerprint)}
    if shared is not None:
        fingerprints.add(Fingerprint(shared))
    return WantedMedium(MediaId(_uuid(identifier)), size, frozenset(fingerprints))


def _uuid(text: str) -> uuid.UUID:
    """Read an identifier that Media's file keeps as text."""
    return uuid.UUID(text)
