"""Fakes of Media's ports SourceFolder and MediaStore, which keep the card folders in memory.

A test of the import arranges cards here instead of on the disk, behind the same protocols as
the adapters CardFolder and LocalMediaStore (C12 of D-1066). The fakes read each file with the
real readers, so a test of the import sees the same readings that a card in its reader gives;
the contract tests in tests/integration/media/ run the same checks on each fake and its adapter.
"""

import dataclasses
import datetime as dt
import errno
import os
from collections.abc import Collection, Mapping
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.media.archive import reading_that_dates
from pacha.media.card_files import (
    CardContents,
    CardFile,
    FileReading,
    MediaDigests,
    UnreadFile,
)
from pacha.media.copies import OneAtATime
from pacha.media.domain import ArchiveFolder, ArchiveTree
from pacha.media.readers import reader_for
from pacha.media.shared_copies import shared_copy_fingerprint
from pacha.media.store_paths import MediumPaths, PathsAmong
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    IndividualAnswer,
    PartitionRequest,
    PreparationStage,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    CardProblem,
    EvaluationLevel,
    InferenceRunState,
    PersonStatus,
    StorageProblem,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
    TrackId,
)

FILE_SYSTEM_TIME: Final = dt.datetime.fromisoformat("2025-05-20T09:30:00")
"""The invented time that the fake's file system gives every file, local and without a zone."""

FREE_SPACE: Final = 64 * 1024**3
"""The free bytes of the fake store's volume until a test sets another figure: 64 GB."""


class FakeSourceFolder:
    """Serves SourceFolder from card folders that a test arranges in memory."""

    def __init__(self) -> None:
        """Starts without a card folder; a folder that no test added cannot be read.

        A test may set ``problems`` and ``storage_problems`` to the reasons that a folder or an
        archive gives, and ``file_sizes`` to the size of every file of a card folder.
        """
        self._cards: dict[str, dict[str, bytes]] = {}
        self._denied: dict[tuple[str, str], int] = {}
        self.problems: dict[str, CardProblem] = {}
        self.storage_problems: dict[ArchiveSource, StorageProblem] = {}
        self.file_sizes: dict[str, int] = {}

    def add_card(self, card_folder: str, files: Mapping[str, bytes]) -> None:
        """Arranges a card folder with its files.

        Args:
            card_folder: The card folder's path, such as ``/cards/CAM03_R4``.
            files: The bytes of each file, by its path inside the card folder.
        """
        self._cards[card_folder] = dict(files)

    def change_file(self, card_folder: str, file: str, content: bytes) -> None:
        """Changes the bytes of one file of an arranged card folder, as a faulty card might.

        Args:
            card_folder: The card folder's path.
            file: The file's path inside the card folder.
            content: The file's new bytes.
        """
        self._cards[card_folder][file] = content

    def lose_file(self, card_folder: str, file: str) -> None:
        """Takes one file off an arranged card folder, as a card pulled out of its reader does.

        Args:
            card_folder: The card folder's path.
            file: The file's path inside the card folder.
        """
        del self._cards[card_folder][file]

    def deny_file(self, card_folder: str, file: str, code: int = errno.EACCES) -> None:
        """Takes the bytes of one file from the reader, as a refused read of the disk does.

        Args:
            card_folder: The card folder's path.
            file: The file's path inside the card folder.
            code: The system's error number, such as EIO for a damaged part of a card.
        """
        self._denied[(card_folder, file)] = code

    def content(self, card_folder: str, file: str) -> bytes:
        """Gives the bytes of one file of an arranged card folder.

        Args:
            card_folder: The card folder's path.
            file: The file's path inside the card folder.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When the card folder or the file is not arranged, as the disk
                raises for a missing file.
            OSError: When a test denied the file, with the code that it gave.
        """
        card = self._cards.get(card_folder, {})
        if file not in card:
            message = f"{card_folder}/{file}"
            raise FileNotFoundError(message)
        code = self._denied.get((card_folder, file))
        if code is not None:
            raise OSError(code, os.strerror(code), f"{card_folder}/{file}")
        return card[file]

    def files(self, card_folder: str) -> CardContents:
        """Reads every file of an arranged card folder, in the order of their paths.

        Args:
            card_folder: The card folder's path.

        Returns:
            One CardFile for each file read, and one UnreadFile for each denied file.

        Raises:
            FileNotFoundError: When no test arranged the card folder.
            OSError: When every file of the card folder is denied.
        """
        if card_folder not in self._cards:
            raise FileNotFoundError(card_folder)
        card = self._cards[card_folder]
        # A test of a card of many gigabytes gives each file a size that its bytes lack (E8).
        size = self.file_sizes.get(card_folder)
        readings: list[CardFile | UnreadFile] = []
        for file in sorted(card):
            path = PurePosixPath(file)
            if (card_folder, file) in self._denied:
                readings.append(UnreadFile(file, path.name, len(card[file])))
                continue
            read = _card_file(path, card[file])
            readings.append(read if size is None else dataclasses.replace(read, size_bytes=size))
        return CardContents.of(readings)

    def read_tree(self, source: ArchiveSource) -> ArchiveTree:
        """Reads the arranged card folders that lie under the archive's top folder.

        Each arranged card folder is one card folder of the tree, as the adapter finds it.

        Args:
            source: The archive's location and top folder.

        Returns:
            The card folders, in the order of their paths.

        Raises:
            OSError: When a card folder holds photos and a test denied every file of it.
        """
        top = PurePosixPath(source.top_folder)
        folders: list[ArchiveFolder] = []
        for card_folder in sorted(self._cards):
            path = PurePosixPath(card_folder)
            if path != top and top not in path.parents:
                continue
            files = self._cards[card_folder]
            reading = reading_that_dates(
                map(PurePosixPath, files), partial(self._reading, card_folder)
            )
            folders.append(
                ArchiveFolder(
                    folder=card_folder,
                    name=path.name,
                    parents=path.relative_to(top).parts[:-1],
                    file_count=len(files),
                    size_bytes=sum(len(content) for content in files.values()),
                    first_photo_time=None if reading is None else reading.time,
                    first_photo_serial=None if reading is None else reading.camera.serial_number,
                )
            )
        return ArchiveTree(tuple(folders))

    def _reading(self, card_folder: str, path: PurePosixPath) -> FileReading:
        return reader_for(path.name).read(self.content(card_folder, str(path)))

    def problem(self, card_folder: str) -> CardProblem:
        """Says why a card folder cannot be read: the arranged problem, or else unreadable.

        Args:
            card_folder: The card folder that could not be read.

        Returns:
            The problem that the test arranged for the folder, or unreadable.
        """
        return self.problems.get(card_folder, CardProblem.UNREADABLE)

    def storage_problem(self, source: ArchiveSource) -> StorageProblem:
        """Says why a storage provider refuses an archive, as the test arranged it.

        Args:
            source: The archive's location and top folder.

        Returns:
            The problem that the test arranged for the source.

        Raises:
            NotImplementedError: When the test arranged none, as the adapter does until a task
                builds a storage provider's client (UC-14 E14).
        """
        if source in self.storage_problems:
            return self.storage_problems[source]
        message = "get_storage_problem says why a storage provider refuses an archive"
        raise NotImplementedError(message)


def _card_file(file: PurePosixPath, content: bytes) -> CardFile:
    reading = reader_for(file.name).read(content)
    return CardFile(
        file=str(file),
        file_name=file.name,
        size_bytes=len(content),
        file_system_time=FILE_SYSTEM_TIME,
        digests=MediaDigests.of(content),
        reading=reading,
        shared_copy=shared_copy_fingerprint(content) if reading.carries_gps else None,
    )


def deny_reading(monkeypatch: pytest.MonkeyPatch, denied: Path, code: int = errno.EACCES) -> None:
    """Refuses the bytes of one file on the disk, as a file without read permission does.

    Windows ignores the permission bits, so the refusal stands in for them on every system.

    Args:
        monkeypatch: The fixture that restores Path.read_bytes after the test.
        denied: The file that the disk refuses to read.
        code: The system's error number, such as EIO for a damaged part of a card.
    """
    read_bytes = Path.read_bytes

    def refuse(path: Path) -> bytes:
        if path == denied:
            raise OSError(code, os.strerror(code), str(path))
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", refuse)


def card_file_of(content: bytes, file: str = "DCIM/IMG_0001.JPG") -> CardFile:
    """Read invented bytes as the file of a card folder, as the card folder's reading gives it.

    Args:
        content: The file's bytes.
        file: The file's path in its card folder.

    Returns:
        The card file.
    """
    return _card_file(PurePosixPath(file), content)


def _one_at_a_time(paths: MediumPaths) -> PathsAmong:
    """Make a lookup of many media out of a lookup of one."""

    def paths_among(media: Collection[MediaId]) -> Mapping[MediaId, PurePosixPath]:
        return {medium: path for medium in media if (path := paths(medium)) is not None}

    return paths_among


class FakeMediaStore:
    """Serves MediaStore from copies kept in memory, taken from a FakeSourceFolder."""

    def __init__(
        self,
        source: FakeSourceFolder,
        paths: MediumPaths,
        paths_among: PathsAmong | None = None,
    ) -> None:
        """Starts empty, with 64 GB free.

        Args:
            source: The fake card folders whose files the store copies.
            paths: Gives the path of each medium's file inside the store.
            paths_among: Gives the paths of many media at once, which held_among then asks, as
                the adapter does; None asks ``paths`` once for each medium.
        """
        self._source = source
        self._paths = paths
        self._paths_among = paths_among or _one_at_a_time(paths)
        self.copies: dict[PurePosixPath, bytes] = {}
        self.free_bytes = FREE_SPACE

    def free_space(self) -> int:
        """Gives the free bytes that the test set.

        Returns:
            The free bytes.
        """
        return self.free_bytes

    def copy_file(self, file: CardFile, card_folder: str, path: PurePosixPath) -> bool:
        """Copies a file of a fake card folder, and checks the copy against the file's fingerprint.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder's path.
            path: The path of the copy inside the store.

        Returns:
            True when the bytes still have the file's fingerprint.
        """
        content = self._source.content(card_folder, file.file)
        if MediaDigests.of(content).fingerprint != file.fingerprint:
            return False
        self.copies[path] = content
        return True

    def copier(self, card_folder: str) -> OneAtATime:
        """Opens a copier that copies each file when the import asks, so a test's hook runs there.

        Args:
            card_folder: The card folder's path.

        Returns:
            The copier.
        """
        return OneAtATime(lambda file, path: self.copy_file(file, card_folder, path))

    def holds(self, medium: MediaId) -> bool:
        """Tells whether the store holds the medium's copy.

        Args:
            medium: The medium.

        Returns:
            True when the medium has a path and a copy lies there.
        """
        return medium in self.held_among([medium])

    def held_among(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Names which of some media the store holds a copy of.

        Args:
            media: The media.

        Returns:
            The media that have a path where a copy lies.
        """
        return frozenset(
            medium for medium, path in self._paths_among(media).items() if path in self.copies
        )

    def remove_copy(self, path: PurePosixPath) -> None:
        """Removes the copy at a path; a path without a copy changes nothing.

        Args:
            path: The path of the copy inside the store.
        """
        self.copies.pop(path, None)

    def remove_file(self, medium: MediaId) -> None:
        """Removes the medium's copy; a medium without a copy changes nothing.

        Args:
            medium: The medium.
        """
        path = self._paths(medium)
        if path is not None:
            self.copies.pop(path, None)

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keeps a medium's file that came from the cloud store, at the medium's path.

        Args:
            medium: The medium.
            content: The file's bytes.

        Raises:
            LookupError: When the medium has no path, as the adapter raises.
        """
        path = self._paths(medium)
        if path is None:
            raise LookupError(medium)
        self.copies[path] = content

    def read(self, medium: MediaId) -> bytes:
        """Reads the medium's copy.

        Args:
            medium: The medium.

        Returns:
            The copy's bytes.

        Raises:
            FileNotFoundError: When the store holds no copy of the medium.
        """
        path = self._paths(medium)
        if path is None or path not in self.copies:
            raise FileNotFoundError(medium)
        return self.copies[path]


@dataclasses.dataclass
class FakeAssignments:
    """Serves Assignments from the takes and batches that a test arranges, as Annotation decides.

    Attributes:
        open: The holder and the batch of each assignment that counted and has not ended.
        batches: The sequences that each batch holds.
        left: The sequences that left each batch, which Annotation keeps with ``held = 0``.
        completed: The sequences that each batch freed as complete and that the open assignment of
            a holder covers.
        assignment_batches: The batch of each assignment.
        review_fields: The fields that each member's review assignments hold, with sequences.
    """

    open: set[tuple[PersonId, BatchId]] = dataclasses.field(default_factory=set)
    batches: dict[BatchId, set[SequenceId]] = dataclasses.field(default_factory=dict)
    left: dict[BatchId, set[SequenceId]] = dataclasses.field(default_factory=dict)
    completed: dict[tuple[PersonId, BatchId], set[SequenceId]] = dataclasses.field(
        default_factory=dict
    )
    assignment_batches: dict[AssignmentId, BatchId] = dataclasses.field(default_factory=dict)
    review_fields: dict[PersonId, dict[FieldOfASequenceId, SequenceId]] = dataclasses.field(
        default_factory=dict
    )

    def is_open(self, person: PersonId, batch: BatchId) -> bool:
        """Tell whether the test left the person's assignment of the batch open."""
        return (person, batch) in self.open

    def sequences_of(self, batch: BatchId) -> set[SequenceId]:
        """Give the sequences that the test put in the batch."""
        return set(self.batches.get(batch, set()))

    def completed_sequences_covered(self, person: PersonId, batch: BatchId) -> set[SequenceId]:
        """Give the sequences that the test let the batch free as complete under her assignment."""
        return set(self.completed.get((person, batch), set()))

    def sequences_ever_in(self, batch: BatchId) -> set[SequenceId]:
        """Give the sequences that the test put in the batch, those that left it included."""
        return self.batches.get(batch, set()) | self.left.get(batch, set())

    def get_batch_sequences(self, assignment: AssignmentId) -> set[SequenceId]:
        """Give the sequences of the batch that the test gave the assignment."""
        batch = self.assignment_batches.get(assignment)
        return set() if batch is None else self.sequences_of(batch)

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        """Give the review fields that the test gave the member, with their sequences."""
        return dict(self.review_fields.get(member, {}))


@dataclasses.dataclass
class FakeComputers:
    """Serves Computers from the keys, removals and statuses that a test arranges.

    Attributes:
        people: The person of each computer's key whose registration has arrived.
        removed: The people whose removal record has arrived.
        statuses: The status of each person whom the test gave one; the others have no record.
        folder_refused: Whether the storage refuses this computer the shared folder.
    """

    people: dict[ComputerKeyId, PersonId] = dataclasses.field(default_factory=dict)
    removed: set[PersonId] = dataclasses.field(default_factory=set)
    statuses: dict[PersonId, PersonStatus] = dataclasses.field(default_factory=dict)
    folder_refused: bool = False

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person that the test registered with the key."""
        return self.people.get(key)

    def has_lost_access(self, key: ComputerKeyId) -> bool:
        """Apply Synchronisation's rule to what the test arranged (D-769)."""
        person = self.people.get(key)
        gone = person is not None and (
            person in self.removed or self.statuses.get(person) is PersonStatus.INACTIVE
        )
        return self.folder_refused or gone


@dataclasses.dataclass
class FakeLocalWork:
    """Keeps the unsaved work and choices that the repair acts hand it, and the work they drop.

    Attributes:
        kept: The work that each member kept on each sequence.
        choices: The choice that each member kept for each track.
        dropped: The person and the sequence of each drop, in order.
    """

    kept: dict[tuple[PersonId, SequenceId], UnsavedWork] = dataclasses.field(default_factory=dict)
    choices: dict[tuple[PersonId, TrackId], IndividualAnswer] = dataclasses.field(
        default_factory=dict
    )
    dropped: list[tuple[PersonId, SequenceId]] = dataclasses.field(default_factory=list)

    def keep_unsaved_work(
        self, member: PersonId, sequence: SequenceId, unsaved_work: UnsavedWork
    ) -> None:
        """Remember the work, in place of an earlier one of the same member and sequence."""
        self.kept[(member, sequence)] = unsaved_work

    def keep_unsaved_choice(
        self, member: PersonId, track: TrackId, unsaved_choice: IndividualAnswer
    ) -> None:
        """Remember the choice, in place of an earlier one of the same member and track."""
        self.choices[(member, track)] = unsaved_choice

    def drop_unsaved_work(self, person: PersonId, sequence: SequenceId) -> None:
        """Remember the drop, and forget the work that it removes."""
        self.dropped.append((person, sequence))
        self.kept.pop((person, sequence), None)


@dataclasses.dataclass
class FakeQueryViews:  # pylint: disable=too-many-instance-attributes  # One answer per read.
    """Serves QueryViews from the answers that a test gives, as the other modules' views would.

    Attributes:
        field_sequences: The sequence of each field of a sequence.
        partition: The sequences that every partition request covers.
        surveys: The deployments of each survey.
        version_media: The media of each dataset version, by level; None keys the media of a
            training run.
        stages: The stages that prepare each sequence.
        run_states: The state of the latest run over each card; a card without one has no run.
        batches_here: The codes of the open batches that need any file.
        versions: The names of the dataset versions that reference any file.
        erasures: When a coordinator erased the text of each message.
        runs: The names of the runs that read any file here.
        blanking_times: When the last act blanked answers of each field.
        asked: What the last freeing preview asked of each read, by read.
    """

    field_sequences: dict[FieldOfASequenceId, SequenceId] = dataclasses.field(default_factory=dict)
    partition: set[SequenceId] = dataclasses.field(default_factory=set)
    surveys: dict[SurveyId, set[DeploymentId]] = dataclasses.field(default_factory=dict)
    version_media: dict[tuple[DatasetVersionId, EvaluationLevel | None], set[MediaId]] = (
        dataclasses.field(default_factory=dict)
    )
    stages: dict[SequenceId, tuple[PreparationStage, ...]] = dataclasses.field(default_factory=dict)
    run_states: dict[CardId, InferenceRunState] = dataclasses.field(default_factory=dict)
    batches_here: tuple[BatchCode, ...] = ()
    versions: tuple[str, ...] = ()
    runs: tuple[str, ...] = ()
    blanking_times: dict[ObservationFieldId, dt.datetime] = dataclasses.field(default_factory=dict)
    asked: dict[str, object] = dataclasses.field(default_factory=dict)
    erasures: dict[MessageId, dt.datetime] = dataclasses.field(default_factory=dict)

    def message_erased_at(self, message: MessageId) -> dt.datetime:
        """Give the erasure time that the test gave the message, or fail as the view would."""
        if message not in self.erasures:
            error = f"no coordinator erased the text of message {message}"
            raise UnknownIdentifierError(error)
        return self.erasures[message]

    def get_blanking_time(self, field: ObservationFieldId) -> dt.datetime:
        """Give the time that the test gave the field, or refuse a field with no blanked answer."""
        if field not in self.blanking_times:
            message = f"no act blanked an answer of the field {field}"
            raise UnknownIdentifierError(message)
        return self.blanking_times[field]

    def sequence_of_field(self, field: FieldOfASequenceId) -> SequenceId:
        """Give the sequence that the test gave the field."""
        return self.field_sequences[field]

    def sequences_in(self, request: PartitionRequest) -> set[SequenceId]:
        """Give the sequences that the test says any partition request covers."""
        del request
        return set(self.partition)

    def deployments_of_survey(self, survey: SurveyId) -> set[DeploymentId]:
        """Give the deployments that the test gave the survey."""
        return set(self.surveys.get(survey, set()))

    def media_of_version(
        self, version: DatasetVersionId, level: EvaluationLevel | None
    ) -> set[MediaId]:
        """Give the media that the test gave the version at the level."""
        return set(self.version_media.get((version, level), set()))

    def stages_of(self, sequence: SequenceId) -> tuple[PreparationStage, ...]:
        """Give the stages that the test gave the sequence."""
        return self.stages.get(sequence, ())

    def run_state_after(self, card: CardId) -> InferenceRunState | None:
        """Give the state that the test gave the card, or None when it gave none."""
        return self.run_states.get(card)

    def batches_needing_here(
        self, media: frozenset[MediaId], coordinator: PersonId
    ) -> tuple[BatchCode, ...]:
        """Give the batches that the test gave, and keep what was asked."""
        self.asked["batches"] = (media, coordinator)
        return self.batches_here

    def versions_referencing(self, media: frozenset[MediaId]) -> tuple[str, ...]:
        """Give the versions that the test gave, and keep what was asked."""
        self.asked["versions"] = media
        return self.versions

    def runs_reading_here(
        self, media: frozenset[MediaId], this_computer: ComputerKeyId
    ) -> tuple[str, ...]:
        """Give the runs that the test gave, and keep what was asked."""
        self.asked["runs"] = (media, this_computer)
        return self.runs
