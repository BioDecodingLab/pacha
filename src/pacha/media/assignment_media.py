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
"""

import dataclasses
import uuid
from collections.abc import Iterable, Iterator, Mapping
from typing import Final, cast

from pacha.media import store_marks
from pacha.media.card_files import MediaDigests
from pacha.media.ports import Computers, MediaPorts
from pacha.media.records import media_recorded_by
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.store_ports import CardsInStore
from pacha.media.store_rules import Finding, StoreProblem
from pacha.media.tables import CardMediumRow, MediaRow, TakenBatchRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, PersonStatus, TaskKind
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    MediaId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.work import TaskProgress

# A lost medium has no copy left, and an erased one left the cloud store, so no assignment can
# bring either back (D-302, D-956).
_NOT_IN_THE_CLOUD: Final = frozenset({FileState.LOST.value, FileState.ERASED.value})

# SQLite caps the parameters of one statement, so a long list of sequences goes in parts.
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

    She loses it when a removal deletes her or a coordinator sets her inactive (UC-36
    main-delete.2, main-update.2). From the arrival of either record, the computer receives no
    media, and its next start erases the organisation's copy (D-769). A role granted to her
    again makes her active, so the rule reads her status as the last arrived record left it
    (UC-36 V3). A key whose registration has not arrived names no person, so its computer
    keeps its access.

    Args:
        computers: Synchronisation's people of the computers' keys.
        key: This computer's key, by its full fingerprint.

    Returns:
        True while this computer's person is deleted or inactive.
    """
    person = computers.person_of(key)
    if person is None:
        return False
    return computers.is_removed(person) or computers.status_of(person) is PersonStatus.INACTIVE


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
        card: The card that the medium came from, whose record of a whole upload tells whether
            a missing or altered file is a problem (UC-10 E20.1).
        size_bytes: The size of its original, which the room counts.
        fingerprints: The SHA-256 of its original and, for a photo with GPS, of the copy without
            GPS that a member receives (D-354, D-584).
    """

    id: MediaId
    card: CardId
    size_bytes: int
    fingerprints: frozenset[Fingerprint]


@dataclasses.dataclass(frozen=True)
class Preparation:
    """What one preparation does: the files to remove and, by holder, the files to download.

    Attributes:
        removed: The media that takes brought here and that no open assignment needs any more.
        wanted: Each holder's media that the local store lacks, in the order of their identifiers.
    """

    removed: frozenset[MediaId]
    wanted: Mapping[PersonId, tuple[WantedMedium, ...]]


def plan(
    needed: Mapping[PersonId, Iterable[WantedMedium]],
    brought: frozenset[MediaId],
    imported: frozenset[MediaId],
    held: frozenset[MediaId],
) -> Preparation:
    """Plan a preparation from the media that each holder needs and what the store holds.

    A medium that two holders need downloads once, for the first holder by identifier. A file
    leaves when the store holds it, a take may have brought it, this computer did not import it,
    and no open assignment needs it.

    Args:
        needed: The media of each holder's open assignments.
        brought: The media of every sequence that a batch of the takes served here held.
        imported: The media whose recording this computer signed, which never leave.
        held: The media whose file the local store holds.

    Returns:
        The plan.
    """
    still_needed = {medium.id for media in needed.values() for medium in media}
    taken: set[MediaId] = set()
    wanted: dict[PersonId, tuple[WantedMedium, ...]] = {}
    for holder in sorted(needed, key=str):
        missing = sorted(
            (m for m in needed[holder] if m.id not in held and m.id not in taken),
            key=lambda medium: str(medium.id),
        )
        taken.update(medium.id for medium in missing)
        if missing:
            wanted[holder] = tuple(missing)
    return Preparation(frozenset((brought & held) - imported - still_needed), wanted)


def takes_for(computer: ComputerKeyId, person: PersonId | None) -> list[Take]:
    """Read the takes that a computer signed and those its person holds; call it in ``bound()``.

    Args:
        computer: The computer's key, by its full fingerprint.
        person: The person whose key the computer holds; None while that key is unknown.

    Returns:
        The takes, each once, in the order of their batches, holders and keys.
    """
    signed_here = TakenBatchRow.computer == str(computer)
    condition = signed_here if person is None else signed_here | (TakenBatchRow.holder == person)
    found: set[Take] = set()
    # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
    for row in TakenBatchRow.select().where(condition):
        holder = PersonId(_uuid(row.holder))
        found.add(Take(BatchId(_uuid(row.batch)), holder, ComputerKeyId(row.computer)))
    return sorted(found, key=lambda take: (str(take.batch), str(take.holder), take.signed_by))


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


def media_of(sequences: set[SequenceId]) -> list[WantedMedium]:
    """Read the media of some sequences that the cloud store can still give.

    Args:
        sequences: The sequences.

    Returns:
        Their media, in the order of their identifiers; call it inside ``own.bound()``.
    """
    found: list[WantedMedium] = []
    for chunk in _chunks(sequences):
        rows = (
            CardMediumRow.select(
                CardMediumRow.id,
                CardMediumRow.card,
                MediaRow.size_bytes,
                MediaRow.fingerprint,
                CardMediumRow.shared_copy_fingerprint,
            )
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .where(
                CardMediumRow.sequence.in_(chunk)
                & MediaRow.file_state.not_in(sorted(_NOT_IN_THE_CLOUD))
            )
            .tuples()
        )
        # Peewee's stubs type a query of tuples as no iterable, so the cast states the columns.
        columns = cast("Iterable[tuple[str, str, int, str, str | None]]", rows)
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
    for chunk in _chunks(sequences):
        rows = CardMediumRow.select(CardMediumRow.id).where(CardMediumRow.sequence.in_(chunk))
        # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
        found.update(MediaId(_uuid(row.id)) for row in rows)
    return frozenset(found)


class AssignmentMedia:
    """Brings the media of this computer's open assignments and removes those of ended ones.

    No operation of the catalog runs it, so it stays off MediaService, whose public methods are
    the local API's addresses (S1 of D-1061). The core runs ``prepare`` after records arrive.

    Each run reads every take that this computer serves and what its assignment needs now. A run
    that a cancel, a full disk or a silent cloud store stopped therefore continues at the next
    run, and a second run with nothing new changes nothing (QA-9).
    """

    def __init__(self, own: OwnRows, ports: MediaPorts, in_store: CardsInStore) -> None:
        """Keep the module's file and the ports that reach Annotation and both stores.

        Args:
            own: The module's own file.
            ports: Media's ports.
            in_store: The cards that the importing computer recorded as whole in the cloud store,
                so a download marks no medium of a card that still uploads (UC-10 E20.1).
        """
        self._own = own
        self._ports = ports
        self._in_store = in_store

    def prepare(self) -> None:
        """Remove the files that no open assignment needs, then download the missing ones.

        The computer of a person who lost her access prepares nothing, so no download brings
        back the copy that its next start erases whole (UC-36 main-delete.2, main-update.2,
        D-769).
        """
        if access_lost_here(self._ports.computers, self._ports.key):
            return
        open_sequences, taken_sequences = self._sequences_of_takes()
        with self._own.bound():
            needed = {holder: media_of(found) for holder, found in open_sequences.items()}
            brought = media_in(taken_sequences)
            imported = frozenset(media_recorded_by(brought, self._ports.key))
        store = self._ports.store
        asked = brought | {medium.id for media in needed.values() for medium in media}
        held = frozenset(medium for medium in asked if store.holds(medium))
        preparation = plan(needed, brought, imported, held)
        for medium in sorted(preparation.removed, key=str):
            store.remove_file(medium)
        for holder, media in preparation.wanted.items():
            progress = self._ports.work.start(TaskKind.DOWNLOAD, holder, len(media))
            if not self._download(media, progress):
                return

    def _sequences_of_takes(self) -> tuple[dict[PersonId, set[SequenceId]], set[SequenceId]]:
        """Read the takes that this computer serves: each holder's open sequences, and all taken.

        Returns:
            The sequences that each holder's open assignments hold now, and every sequence that
            a batch of the takes served here has held.
        """
        assignments = self._ports.assignments
        computers = self._ports.computers
        here = self._ports.key
        person = computers.person_of(self._ports.key)
        with self._own.bound():
            takes = takes_for(here, person)
        signers = {take.signed_by: computers.person_of(take.signed_by) for take in takes}
        open_sequences: dict[PersonId, set[SequenceId]] = {}
        taken_sequences: set[SequenceId] = set()
        for take in (t for t in takes if served_here(t, here, person, signers[t.signed_by])):
            taken_sequences.update(assignments.sequences_ever_in(take.batch))
            if assignments.is_open(take.holder, take.batch):
                open_sequences.setdefault(take.holder, set()).update(
                    assignments.sequences_of(take.batch)
                )
        return open_sequences, taken_sequences

    def _download(self, media: tuple[WantedMedium, ...], progress: TaskProgress) -> bool:
        """Download one holder's media, and report on them in her background work.

        Returns:
            True when the run may go on with the next holder; False after a cancel, a full disk
            or a cloud store that does not answer.
        """
        refused = 0
        for done, medium in enumerate(media):
            if not fits_above_floor(self._ports.store.free_space(), medium.size_bytes):
                progress.fail(
                    f"{_files(len(media) - done)} did not arrive, because the computer keeps"
                    " 2 GB free"
                )
                return False
            try:
                content = self._ports.cloud.fetch(medium.id)
            except FileNotFoundError:
                refused += 1
                self._mark_or_lift(medium, StoreProblem.MISSING)
            except ConnectionError:
                progress.fail("the cloud store does not answer, so the media wait for it")
                return False
            else:
                kept = self._keep(medium, content)
                refused += 0 if kept else 1
                self._mark_or_lift(medium, None if kept else StoreProblem.ALTERED)
            if not progress.advance(done + 1):
                progress.stopped()
                return False
        if refused:
            progress.fail(f"{_files(refused)} did not arrive whole from the cloud store")
        else:
            progress.finish()
        return True

    def _mark_or_lift(self, medium: WantedMedium, problem: StoreProblem | None) -> None:
        """Mark a medium unverified when its download is missing or altered, or lift the mark.

        A computer that receives a medium finds, as a coordinator's check does, that the cloud
        store lost it or holds another file, so no batch offers the medium until a coordinator
        restores it. Only a card that the importing computer recorded as whole in the store has
        such a medium: while the card still uploads, its file is on its way and the download
        marks nothing, so the next download looks again (UC-10 E20.1).

        A download that matches verifies the medium again by itself, but only when a download set
        the mark (UC-10 E20.2). A mark of the check stays until the check or a later record
        ends it: the download of a coordinator reads the original first, and an intact original
        says nothing about the members' copy that the check found altered. A download that finds
        a problem under the check's mark only sets the time of the mark's latest run to its own,
        so a restore made before the download does not end the mark, and the check stays the
        mark's owner (SC9 in docs/design/media.md).
        """
        if problem is not None and medium.card not in self._in_store.recorded({medium.card}):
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

    def _keep(self, medium: WantedMedium, content: bytes) -> bool:
        """Keep a downloaded file in the local store once it matches its medium (D-584)."""
        if MediaDigests.of(content).fingerprint not in medium.fingerprints:
            return False
        self._ports.store.receive_file(medium.id, content)
        return True


def _files(count: int) -> str:
    """Write a count of files as the background work shows it, such as «1 file» or «3 files»."""
    return "1 file" if count == 1 else f"{count} files"


def _chunks(sequences: set[SequenceId]) -> Iterator[list[str]]:
    """Give the sequences' identifiers as text, sorted, in parts that one statement takes."""
    texts = sorted(str(sequence) for sequence in sequences)
    for start in range(0, len(texts), _CHUNK):
        yield texts[start : start + _CHUNK]


def _wanted(
    identifier: str, card: str, size: int, fingerprint: str, shared: str | None
) -> WantedMedium:
    """Read one medium that an assignment needs from the columns of its joined row."""
    fingerprints = {Fingerprint(fingerprint)}
    if shared is not None:
        fingerprints.add(Fingerprint(shared))
    return WantedMedium(
        MediaId(_uuid(identifier)), CardId(_uuid(card)), size, frozenset(fingerprints)
    )


def _uuid(text: str) -> uuid.UUID:
    """Read an identifier that Media's file keeps as text."""
    return uuid.UUID(text)
