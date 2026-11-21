"""The media of an assignment: they arrive on the holder's computer and leave when it ends.

A person who takes a batch works it from her local store, so the media of the batch's sequences
come from the cloud store once her take counts. They leave her local store by themselves when
the assignment ends, whether it is Complete or closed as Handed back, Reassigned or Cancelled
(UC-01 main.4, V1.4). Annotation decides both moments, and Media asks it through the port
Assignments. Below 2 GB free, the computer receives no more media (D-593).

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

from pacha.media.card_files import MediaDigests
from pacha.media.ports import MediaPorts
from pacha.media.records import media_recorded_by
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.tables import CardMediumRow, MediaRow, TakenBatchRow
from pacha.shared_kernel.enumerations import FileState, TaskKind
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId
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


@dataclasses.dataclass(frozen=True)
class Take:
    """A take that this computer signed, as Media noted it (UC-01 main.3).

    Attributes:
        batch: The batch taken.
        holder: The person who took it.
    """

    batch: BatchId
    holder: PersonId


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
        brought: The media of every sequence that a batch of this computer's takes held.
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


def takes_signed_by(computer: str) -> list[Take]:
    """Read the takes that a computer signed, each once; call it inside ``own.bound()``.

    Args:
        computer: The computer's key, by its full fingerprint.

    Returns:
        The takes, in the order of their batches and holders.
    """
    rows = TakenBatchRow.select().where(TakenBatchRow.computer == computer)
    # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
    found = {Take(BatchId(_uuid(row.batch)), PersonId(_uuid(row.holder))) for row in rows}
    return sorted(found, key=lambda take: (str(take.batch), str(take.holder)))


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
    for chunk in _chunks(sequences):
        rows = CardMediumRow.select(CardMediumRow.id).where(CardMediumRow.sequence.in_(chunk))
        # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
        found.update(MediaId(_uuid(row.id)) for row in rows)
    return frozenset(found)


class AssignmentMedia:
    """Brings the media of this computer's open assignments and removes those of ended ones.

    No operation of the catalog runs it, so it stays off MediaService, whose public methods are
    the local API's addresses (S1 of D-1061). The core runs ``prepare`` after records arrive.

    Each run reads every take that this computer signed and what its assignment needs now. A run
    that a cancel, a full disk or a silent cloud store stopped therefore continues at the next
    run, and a second run with nothing new changes nothing (QA-9).
    """

    def __init__(self, own: OwnRows, ports: MediaPorts) -> None:
        """Keep the module's file and the ports that reach Annotation and both stores.

        Args:
            own: The module's own file.
            ports: Media's ports.
        """
        self._own = own
        self._ports = ports

    def prepare(self) -> None:
        """Remove the files that no open assignment needs, then download the missing ones."""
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
        """Read this computer's takes: each holder's open sequences, and every sequence taken.

        Returns:
            The sequences that each holder's open assignments hold now, and every sequence that
            a batch of this computer's takes has held.
        """
        assignments = self._ports.assignments
        with self._own.bound():
            takes = takes_signed_by(str(self._ports.key))
        open_sequences: dict[PersonId, set[SequenceId]] = {}
        taken_sequences: set[SequenceId] = set()
        for take in takes:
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
            except ConnectionError:
                progress.fail("the cloud store does not answer, so the media wait for it")
                return False
            else:
                refused += 0 if self._keep(medium, content) else 1
            if not progress.advance(done + 1):
                progress.stopped()
                return False
        if refused:
            progress.fail(f"{_files(refused)} did not arrive whole from the cloud store")
        else:
            progress.finish()
        return True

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


def _wanted(identifier: str, size: int, fingerprint: str, shared: str | None) -> WantedMedium:
    """Read one medium that an assignment needs from the columns of its joined row."""
    fingerprints = {Fingerprint(fingerprint)}
    if shared is not None:
        fingerprints.add(Fingerprint(shared))
    return WantedMedium(MediaId(_uuid(identifier)), size, frozenset(fingerprints))


def _uuid(text: str) -> uuid.UUID:
    """Read an identifier that Media's file keeps as text."""
    return uuid.UUID(text)
