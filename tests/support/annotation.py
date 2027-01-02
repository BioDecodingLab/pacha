"""A world for Annotation's partition commands: its file, its subscriber, a bus and the fakes.

The commands write records through the outbox, and the subscriber turns the records into rows
of the module's own file (D-1056). This world wires the real outbox, bus, subscriber and SQLite
file, and replaces the outside services behind their protocols with fakes (C12 of D-1066): the
other modules' reads, the lock marks of the cloud store and the unsaved work of the computer.
A test lands a record from another computer with ``arrive``, as the exchange does once the
record's file passes the arrival check (D-370).
"""

# pylint: disable=too-many-lines  # The fakes of every port stay beside the world that wires them.

import datetime as dt
import uuid
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.domain import (
    BatchPeople,
    DiskReading,
    LocalWork,
    PartitionLock,
    SequenceFacts,
)
from pacha.annotation.ports import (
    BackupPort,
    BatchLimits,
    ExchangesOfRecords,
    LocalStore,
    LocalWorkStore,
    MediaReads,
    PhotoFiles,
    StationReads,
)
from pacha.annotation.service import Annotation
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import ArrivedRecords, RecordBus, Subscriber
from pacha.shared_kernel.coordinators import CoordinatorsInForce
from pacha.shared_kernel.dtos import (
    AgreementScope,
    DoubtfulFieldView,
    HeightBand,
    PartitionRequest,
    PartitionScope,
    Period,
    PrioritisationScope,
    ProposedBatch,
    SequenceAnswer,
    SharedFolder,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    BatchKind,
    FieldKind,
    FieldReaders,
    InterfaceLanguage,
    LevelOfMeasurement,
    ReviewReason,
    ScopeLevel,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    CameraId,
    ComputerKeyId,
    DeploymentId,
    FieldOfASequenceId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    RecordId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import OneFolder, RecordOutbox
from pacha.shared_kernel.values import MultilingualText
from tests.support.annotation_media import FakeMedia
from tests.support.annotation_models import FakeModels
from tests.support.bus import History, Waiting, arrival, stamp_at
from tests.support.by_hand import RowsByHand
from tests.support.clock import FakeClock
from tests.support.consult_reads import FakeConsult
from tests.support.fake_people import FakePeople
from tests.support.photo_files import FakePhotoFiles
from tests.support.stations import FakeStations

KEY: Final = ComputerKeyId("ab" * 32)
SURVEY_CODE: Final = "S26"


# The size that a test's request asks when the test reads none back: 100 sequences, the size that
# the window offers first (UC-06 main.1, D-498).
REQUEST_SIZE: Final = 100
SHARED_FOLDER: Final = SharedFolder(folder="shared-folder", shared_by="a coordinator")
_OUTBOX_FILE: Final = "outbox.sqlite3"

SEEDED_ARRIVAL: Final = str(to_column(stamp_at(0)))
"""The arrival of each field of a sequence that a scene seeds, before every record of the scene.

The draw of the random check and the state of a batch's sequence read a field from its arrival on
(D-370), so a scene seeds a field as one that arrived. The stamp also tells a seeded row from a row
that a record created.
"""


def wording_of(text: str) -> MultilingualText:
    """Give an invented name or definition as Annotation's file keeps it: a wording (D-807).

    The founding subscriber writes each name as a wording with its translations, so the scenes of
    the tests store the same form and the queries read it back as they read a real file.

    Args:
        text: The text in Spanish, the wording's original language.

    Returns:
        The wording, with no translation.
    """
    return MultilingualText(text, InterfaceLanguage.SPANISH, {})


def fresh_id() -> uuid.UUID:
    """Give a new random identifier, as a window or a fixture makes one."""
    return uuid.uuid4()


def station_scope(*stations: StationId, kind: BatchKind = BatchKind.ANNOTATION) -> PartitionScope:
    """Make the scope of a request for whole stations.

    Args:
        *stations: The stations the request names.
        kind: Whether she partitions annotation batches or review batches.

    Returns:
        The scope.
    """
    return PartitionScope(
        kind=kind,
        level=ScopeLevel.STATIONS,
        survey=None,
        stations=frozenset(stations),
        deployments=frozenset(),
        prioritised_set=None,
        batches=frozenset(),
    )


def proposed_annotation(
    sequences: tuple[SequenceId, ...],
    fields: frozenset[ObservationFieldId],
    *,
    blind: bool = False,
    difficulty: float = 0.5,
    key: str = "card-1",
) -> ProposedBatch:
    """Make an invented proposed batch of whole sequences.

    Args:
        sequences: The sequences it holds, in order.
        fields: The fields it asks.
        blind: Whether she marked it blind.
        difficulty: The difficulty the proposal showed, from 0 to 1.
        key: The proposal's key.

    Returns:
        The proposed annotation batch.
    """
    return ProposedBatch(
        key=key,
        kind=BatchKind.ANNOTATION,
        survey=SurveyId(uuid.UUID(int=26)),
        card_or_station="card A",
        species_group=None,
        cameras=frozenset({CameraId(uuid.UUID(int=1))}),
        period=Period(start=dt.date(2030, 1, 1), end=dt.date(2030, 1, 31)),
        sequences=sequences,
        doubtful_fields=(),
        fields=fields,
        carries_proposals=False,
        night_share=0.25,
        difficulty=difficulty,
        difficulty_reasons=frozenset(),
        blind=blind,
        priority=None,
    )


def proposed_review(
    doubts: tuple[tuple[SequenceId, ObservationFieldId], ...],
    *,
    key: str = "birds",
    reason: ReviewReason = ReviewReason.FLAG,
) -> ProposedBatch:
    """Make an invented proposed batch of doubtful fields.

    Args:
        doubts: The sequence and field of each doubtful field, in order.
        key: The proposal's key.
        reason: Why each field is doubtful.

    Returns:
        The proposed review batch, cut by the species group «birds».
    """
    return ProposedBatch(
        key=key,
        kind=BatchKind.REVIEW,
        survey=SurveyId(uuid.UUID(int=26)),
        card_or_station=None,
        species_group="birds",
        cameras=frozenset(),
        period=Period(start=dt.date(2030, 1, 1), end=dt.date(2030, 1, 31)),
        sequences=(),
        doubtful_fields=tuple(
            DoubtfulFieldView(sequence=s, field=f, reason=reason) for s, f in doubts
        ),
        fields=frozenset(field for _, field in doubts),
        carries_proposals=False,
        night_share=0.0,
        difficulty=0.9,
        difficulty_reasons=frozenset(),
        blind=False,
        priority=None,
    )


@dataclass
class FakeReads:  # pylint: disable=too-many-instance-attributes  # One fake serves every read.
    """Fakes the reads of the other modules: the sequences of a level, their facts, a survey's code.

    A level that a test names in ``covered`` gives those sequences. Any other scope gives the union
    of its stations, deployments or batches from the registries below, so a test arranges each
    level once and every scope that names it reads the same sequences.

    Attributes:
        covered: The sequences of each scope; a scope the test did not give reads the registries.
        agreed: The sequences of each scope of agreement; a scope the test did not give has none.
        prioritised: The sequences of each scope of prioritisation; a scope not given has none.
        by_station: The sequences of each station.
        by_deployment: The sequences of each deployment.
        by_set: The sequences of each prioritised set.
        by_batch: The sequences of each batch.
        facts: The facts of each sequence.
        untested: Whether the current model is marked untested.
        current: The current model of each field that has one.
        bands: The height band of each deployment whose station has an altitude.
        codes: The code of each deployment that a test names.
        stations: The code of the station of each deployment that a test names.
        hooks: Calls that run once, in order, at the next ``sequences_of``; a test uses one to
            make another computer's lock arrive while a command runs (UC-06 E3.1).
    """

    covered: dict[PartitionScope, frozenset[SequenceId]] = field(default_factory=dict)
    agreed: dict[AgreementScope, frozenset[SequenceId]] = field(default_factory=dict)
    prioritised: dict[PrioritisationScope, frozenset[SequenceId]] = field(default_factory=dict)
    by_station: dict[StationId, set[SequenceId]] = field(default_factory=dict)
    by_deployment: dict[DeploymentId, set[SequenceId]] = field(default_factory=dict)
    by_set: dict[PrioritisedSetId, set[SequenceId]] = field(default_factory=dict)
    by_batch: dict[BatchId, set[SequenceId]] = field(default_factory=dict)
    facts: dict[SequenceId, SequenceFacts] = field(default_factory=dict)
    untested: bool = False
    current: dict[ObservationFieldId, ModelId] = field(default_factory=dict)
    bands: dict[DeploymentId, HeightBand] = field(default_factory=dict)
    codes: dict[DeploymentId, str] = field(default_factory=dict)
    stations: dict[DeploymentId, str] = field(default_factory=dict)
    hooks: list[Callable[[], None]] = field(default_factory=list)

    def station_code_of(self, deployment: DeploymentId) -> str:
        """Give the code of the deployment's station that the test named.

        Args:
            deployment: The deployment.

        Returns:
            Its station's code; a deployment the test did not name fails the call.
        """
        return self.stations[deployment]

    def height_band_of(self, deployment: DeploymentId) -> HeightBand | None:
        """Give the band of the deployment, so a read of another deployment finds none.

        Args:
            deployment: The deployment.

        Returns:
            Its band, or None where the test gave it none.
        """
        return self.bands.get(deployment)

    def deployment_code(self, deployment: DeploymentId) -> str:
        """Give the code that the test named for the deployment.

        Args:
            deployment: The deployment.

        Returns:
            Its code; a deployment the test did not name fails the call.
        """
        return self.codes[deployment]

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """Give the sequences of a scope, after the hooks the test set.

        Args:
            scope: The scope.

        Returns:
            Its sequences.
        """
        while self.hooks:
            self.hooks.pop(0)()
        if scope in self.covered:
            return self.covered[scope]
        found: set[SequenceId] = set()
        for station in scope.stations:
            found |= self.by_station[station]
        for deployment in scope.deployments:
            found |= self.by_deployment[deployment]
        if scope.prioritised_set is not None:
            found |= self.by_set[scope.prioritised_set]
        for batch in scope.batches:
            found |= self.by_batch[batch]
        return frozenset(found)

    def sequences_in(self, scope: AgreementScope) -> frozenset[SequenceId]:
        """Give the sequences of a scope of agreement that the test arranged.

        Args:
            scope: The scope.

        Returns:
            Its sequences, none for a scope that the test did not give.
        """
        return self.agreed.get(scope, frozenset())

    def sequences_prioritised(self, scope: PrioritisationScope) -> frozenset[SequenceId]:
        """Give the sequences of a scope of prioritisation that the test arranged.

        Args:
            scope: The scope.

        Returns:
            Its sequences, none for a scope that the test did not give.
        """
        return self.prioritised.get(scope, frozenset())

    def survey_code(self, survey: SurveyId) -> str:
        """Give the code of every survey.

        Args:
            survey: The survey.

        Returns:
            The invented code ``S26``.
        """
        del survey  # The tests use one survey.
        return SURVEY_CODE

    def facts_of(self, sequences: Collection[SequenceId]) -> dict[SequenceId, SequenceFacts]:
        """Give the facts of sequences that the test described.

        Args:
            sequences: The sequences.

        Returns:
            Their facts; a sequence the test did not describe fails the call.
        """
        return {sequence: self.facts[sequence] for sequence in sequences}

    def current_models(
        self, fields: Collection[ObservationFieldId]
    ) -> dict[ObservationFieldId, ModelId]:
        """Give the current models that the test set, for the fields that have one."""
        return {each: self.current[each] for each in fields if each in self.current}

    def model_untested(self, request: PartitionRequest) -> bool:
        """Say whether the test marked the current model untested.

        Args:
            request: The request, which the fake does not read.

        Returns:
            The test's mark.
        """
        del request  # The tests use one model.
        return self.untested


@dataclass
class FakeHeartbeats:
    """Fakes the cloud store's marks of partition locks.

    Attributes:
        marks: The last mark of each lock.
    """

    marks: dict[PartitionLockId, dt.datetime] = field(default_factory=dict)

    def last_marked(self, lock: PartitionLockId) -> dt.datetime | None:
        """Give the lock's last mark.

        Args:
            lock: The lock.

        Returns:
            The instant, or None.
        """
        return self.marks.get(lock)

    def mark_alive(self, lock: PartitionLockId, at: dt.datetime) -> None:
        """Keep a mark.

        Args:
            lock: The lock.
            at: The instant.
        """
        self.marks[lock] = at


@dataclass
class FakeWork(LocalWorkStore):  # pylint: disable=too-many-instance-attributes  # One per kind of work.
    """Fakes the computer's unsaved work, and remembers the proposals it dropped.

    Attributes:
        dropped: The coordinator and lock of each proposal dropped, in order.
        sizes: The batch size that each coordinator used last, by kind.
        kept: The annotator, sequence and partial answer of each sequence set aside or left open, in
            order.
        left_open: When the annotator last changed each sequence that she left open.
        cleared: The annotator and sequence of each clearing of the tracks from her work, in order.
        field_work: The member, field and work of each field set aside or left open, in order.
        fields_left_open: When the member last changed each field that she left open.
        guides_closed: The people who closed the guide on this computer.
    """

    dropped: list[tuple[PersonId, PartitionLockId]] = field(default_factory=list)
    sizes: dict[tuple[PersonId, BatchKind], int] = field(default_factory=dict)
    kept: list[tuple[PersonId, SequenceId, SequenceAnswer]] = field(default_factory=list)
    left_open: dict[SequenceId, dt.datetime] = field(default_factory=dict)
    cleared: list[tuple[PersonId, SequenceId]] = field(default_factory=list)
    field_work: list[tuple[PersonId, FieldOfASequenceId, UnsavedWork]] = field(default_factory=list)
    fields_left_open: dict[FieldOfASequenceId, dt.datetime] = field(default_factory=dict)
    guides_closed: set[PersonId] = field(default_factory=set)

    def mark_guide_closed(self, person: PersonId) -> None:
        """Remember that the person closed the guide.

        Args:
            person: The person.
        """
        self.guides_closed.add(person)

    def guide_closed(self, person: PersonId) -> bool:
        """Tell whether the person closed the guide.

        Args:
            person: The person.

        Returns:
            True once the person closed it.
        """
        return person in self.guides_closed

    def keep_batch_size(self, coordinator: PersonId, kind: BatchKind, size: int) -> None:
        """Remember the size that the coordinator used last.

        Args:
            coordinator: The coordinator.
            kind: The kind of her batches.
            size: The size.
        """
        self.sizes[(coordinator, kind)] = size

    def last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int | None:
        """Give the size that the coordinator used last, if she used one.

        Args:
            coordinator: The coordinator.
            kind: The kind of her batches.

        Returns:
            The size, or None.
        """
        return self.sizes.get((coordinator, kind))

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Remember the dropped proposal.

        Args:
            coordinator: The coordinator.
            lock: The lock.
        """
        self.dropped.append((coordinator, lock))

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Remember that the annotator cleared the tracks of the sequence from her work.

        Args:
            annotator: The annotator.
            sequence: The sequence whose tracks she cleared.
        """
        self.cleared.append((annotator, sequence))

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Remember the work that an annotator set aside on a sequence (UC-02 V11.2).

        Args:
            annotator: The annotator.
            sequence: The sequence she set aside.
            partial_answer: What she had done on it.
        """
        self.left_open.pop(sequence, None)
        self.kept.append((annotator, sequence, partial_answer))

    def keep_open_answers(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        partial_answer: SequenceAnswer,
        changed_at: dt.datetime,
    ) -> None:
        """Remember the work of an annotator on the sequence open on her screen (UC-02 E2.1).

        Args:
            annotator: The annotator.
            assignment: Her assignment, which the fake does not keep, since it serves one alone.
            partial_answer: What she had done, which names the sequence.
            changed_at: When she made the change.
        """
        del assignment
        self.left_open[partial_answer.sequence] = changed_at
        self.kept.append((annotator, partial_answer.sequence, partial_answer))

    def drop_answers(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Forget the work of an annotator on a sequence that she saved.

        Args:
            annotator: The annotator.
            sequence: The sequence.
        """
        self.left_open.pop(sequence, None)
        self.kept = [each for each in self.kept if each[:2] != (annotator, sequence)]

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Remember the work that a member set aside on a field (UC-16 V5.2).

        Args:
            member: The expert or specialist.
            field_of_a_sequence: The field she set aside.
            work: What she had done on it.
        """
        self.fields_left_open.pop(field_of_a_sequence, None)
        self.field_work.append((member, field_of_a_sequence, work))

    def keep_open_work(
        self,
        member: PersonId,
        field_of_a_sequence: FieldOfASequenceId,
        work: UnsavedWork,
        *,
        assignment: AssignmentId,
        changed_at: dt.datetime,
    ) -> None:
        """Remember the work of a member on the field open on her screen (UC-16 E3.1).

        Args:
            member: The expert or specialist.
            field_of_a_sequence: The field that she works on.
            work: What she had done on it.
            assignment: Her assignment, which the fake does not keep, since it serves one alone.
            changed_at: When she made the change.
        """
        del assignment
        self.fields_left_open[field_of_a_sequence] = changed_at
        self.field_work.append((member, field_of_a_sequence, work))

    def drop_work(self, member: PersonId, field_of_a_sequence: FieldOfASequenceId) -> None:
        """Forget the work of a member on a field that she answered.

        Args:
            member: The expert or specialist.
            field_of_a_sequence: The field.
        """
        self.fields_left_open.pop(field_of_a_sequence, None)
        self.field_work = [e for e in self.field_work if e[:2] != (member, field_of_a_sequence)]

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Give the answers kept so far, each sequence at the place it was last kept.

        The fake serves one holder's work, so it reads no assignment.
        """
        del assignment
        answers: dict[SequenceId, SequenceAnswer] = {}
        for _, sequence, answer in self.kept:
            answers.pop(sequence, None)
            answers[sequence] = answer
        fields: dict[FieldOfASequenceId, UnsavedWork] = {}
        for _, field_of_a_sequence, work in self.field_work:
            fields.pop(field_of_a_sequence, None)
            fields[field_of_a_sequence] = work
        left_open = {s: self.left_open[s] for s in reversed(answers) if s in self.left_open}
        fields_left_open = {
            f: self.fields_left_open[f] for f in reversed(fields) if f in self.fields_left_open
        }
        return LocalWork(
            answers=answers, fields=fields, left_open=left_open, fields_left_open=fields_left_open
        )


@dataclass
class FakeTimeLimits:
    """Fakes the time-limit view: the days that each specialist has to answer an escalation.

    Attributes:
        days: The days of each person whose specialist grant the test gave; an expert has none.
    """

    days: dict[PersonId, int] = field(default_factory=dict)

    def get_escalation_days(self, holder: PersonId | None) -> int | None:
        """Give the days that the person has to answer an escalation.

        Args:
            holder: The person named, or None when nobody is.

        Returns:
            The days that the test gave her, or None.
        """
        return None if holder is None else self.days.get(holder)


@dataclass
class FakeStore(LocalStore):
    """Fakes the free space of this computer's disk and the drop of a message's text.

    Attributes:
        free: The free bytes the disk reports; ample until a test lowers it.
        dropped: The messages whose text the service asked the store to drop, in order.
        name: The disk's name, as the system would give it.
        size: The disk's total bytes.
    """

    free: int = 100 * 1024**3
    name: str = "/"
    size: int = 500 * 1024**3
    dropped: list[MessageId] = field(default_factory=list)

    def free_bytes(self) -> int:
        """Give the free space.

        Returns:
            The free bytes.
        """
        return self.free

    def read_disk(self) -> DiskReading:
        """Give the disk that the test describes.

        Returns:
            Its name, size and free bytes.
        """
        return DiskReading(name=self.name, size=self.size, free=self.free)

    def drop_text(self, message: MessageId) -> None:
        """Keep the message whose text the service asked the store to drop.

        Args:
            message: The message.
        """
        self.dropped.append(message)


@dataclass
class FakeBackups(BackupPort):
    """Fakes the backups, which learn which erased texts to drop.

    Attributes:
        noted: The messages whose erased text the service told the backups of, in order.
    """

    noted: list[MessageId] = field(default_factory=list)

    def note_erased_text(self, message: MessageId) -> None:
        """Keep the message whose erased text the backups are told of.

        Args:
            message: The message.
        """
        self.noted.append(message)


@dataclass
class FakeFieldUses:
    """Serves FieldUses from what a test says the other modules hold of each field.

    Attributes:
        current_models: The fields that each model in use fills.
        versions: The names of the dataset versions that carry each field.
        packages: The names of the packages that carry each field.
    """

    current_models: dict[ModelId, set[ObservationFieldId]] = field(default_factory=dict)
    versions: dict[ObservationFieldId, tuple[str, ...]] = field(default_factory=dict)
    packages: dict[ObservationFieldId, tuple[str, ...]] = field(default_factory=dict)

    def is_current_for(self, model: ModelId, field: ObservationFieldId) -> bool:
        """Tell whether the test says that the model fills the field now."""
        return field in self.current_models.get(model, set())

    def versions_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Give the dataset versions that the test gave the field."""
        return self.versions.get(field, ())

    def packages_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Give the packages that the test gave the field."""
        return self.packages.get(field, ())


@dataclass
class FakeLimits(BatchLimits):
    """Fakes the consensus rule's limit of people for each batch.

    Attributes:
        allowed: The limit of each batch; a batch the test did not give has the default.
        default: The limit of every other batch; None means no limit is known.
    """

    allowed: dict[BatchId, int] = field(default_factory=dict)
    default: int | None = None

    def people_allowed(
        self,
        batch: BatchId,
        people: BatchPeople,
        discarded: frozenset[ObservationId] = frozenset(),
    ) -> int | None:
        """Give the number of people that a batch may have.

        Args:
            batch: The batch.
            people: The people who fill a place of it, which change no limit that a test sets.
            discarded: The answers that the act discards, which change none either.

        Returns:
            The limit, or None.
        """
        del people, discarded  # The test sets the whole number, the people of the batch included.
        return self.allowed.get(batch, self.default)


class HandingOutbox:
    """Appends to the real outbox, then hands the records to the bus, as Synchronisation does.

    Attributes:
        real: The real outbox over its SQLite file.
        appended: The records of each act, in order.
    """

    def __init__(self, outbox: RecordOutbox, waiting: Waiting, bus: RecordBus) -> None:
        """Wrap the outbox and the bus of one world.

        Args:
            outbox: The real outbox over its SQLite file.
            waiting: The fake list of waiting records that the bus reads at a catch-up.
            bus: The bus with Annotation's subscriber.
        """
        self.real = outbox
        self._waiting = waiting
        self._bus = bus
        self.appended: list[tuple[Record, ...]] = []
        self._held: list[Record] | None = None

    @contextmanager
    def held(self) -> Iterator[list[Record]]:
        """Keep the records of the acts inside the block, as if another computer wrote them.

        The records reach neither the disk nor the bus, so this computer shows none of them
        until the test lands them, as the exchange lands another computer's file (D-370).

        Yields:
            The records of the acts, in the order the service appended them.
        """
        self._held = []
        try:
            yield self._held
        finally:
            self._held = None

    def hear(self, arrivals: ArrivedRecords) -> RecordBus:
        """Give a bus that reads another history, and hand every later act to it.

        Args:
            arrivals: The history, such as the real store's.

        Returns:
            The bus, still without a subscriber.
        """
        self._bus = RecordBus(arrivals, self._waiting)
        return self._bus

    def arrived(self, record: Record) -> None:
        """Drop a record from the waiting ones, once a history that the fake cannot read has it."""
        self._waiting.made[:] = [
            each for each in self._waiting.made if each.identifier != record.identifier
        ]

    def follow_the_outbox(self) -> None:
        """Let the fake list of waiting records leave out what the real outbox gave up."""
        self._waiting.kept = lambda: self.real.records_for(SHARED_FOLDER)

    def append(self, *records: Record) -> None:
        """Write the records to disk, then hand them to the subscribers.

        Args:
            *records: The records of one act.
        """
        if self._held is not None:
            self._held.extend(records)
            return
        self.real.append(*records)
        self._waiting.made.extend(records)
        self.appended.append(records)
        self._bus.hand_on_waiting(records)


@dataclass
class PartitionWorld:  # pylint: disable=too-many-instance-attributes  # One module's wiring.
    """One fresh Annotation module in a folder of its own, with its fakes.

    Attributes:
        folder: The folder of the module's files.
        own: Annotation's own file, open for writing.
        clock: The trusted clock.
        history: The arrived records.
        rows_by_hand: The rows that a test writes by hand, which a replay writes again.
        bus: The bus with Annotation's subscriber.
        outbox: The outbox the service writes to.
        key: This computer's key, which every record carries.
        reads: The fake reads.
        consult: The fake reads of Consult sequences.
        heartbeats: The fake lock marks.
        work: The fake unsaved work.
        people: The fake people view.
        media: The fake media view.
        models: The fake models view that the ranking reads.
        store: The fake disk.
        backups: The fake backups.
        photo_files: Opens the photos that an expert gives; a test plugs in Media's decoder.
        limits: The fake limits of people for each batch.
        counts_places: Whether the consensus rule limits the people of each batch over the
            world's own file, in place of the fake limits.
        time_limits: The fake days of a specialist's escalations.
        experts: Reads the experts on hand for the consensus rule's waiver, or None to waive
            nothing, as a module without that reader does.
        coordinators: Tells who was a coordinator at an arrival, which only the lift of a
            not-public mark reads; None counts no lift.
        exchanges: Tells which exchange brought a record, for the notes of the changed fields;
            None notes nothing.
        stations: The fake station view; a test that sets the real one wires the service again.
        minutes: The minute of the next arrival after the fake clock's start.
        service: The service under test, wired to the parts above.
    """

    folder: Path
    own: OwnFile
    clock: FakeClock
    history: History
    bus: RecordBus
    outbox: HandingOutbox
    key: ComputerKeyId = KEY
    reads: FakeReads = field(default_factory=FakeReads)
    consult: FakeConsult = field(default_factory=FakeConsult)
    heartbeats: FakeHeartbeats = field(default_factory=FakeHeartbeats)
    work: FakeWork = field(default_factory=FakeWork)
    people: FakePeople = field(default_factory=FakePeople)
    media: FakeMedia = field(default_factory=FakeMedia)
    models: FakeModels = field(default_factory=FakeModels)
    store: FakeStore = field(default_factory=FakeStore)
    backups: FakeBackups = field(default_factory=FakeBackups)
    limits: FakeLimits = field(default_factory=FakeLimits)
    counts_places: bool = False
    time_limits: FakeTimeLimits = field(default_factory=FakeTimeLimits)
    experts: ExpertsInForce | None = None
    field_uses: FakeFieldUses = field(default_factory=FakeFieldUses)
    coordinators: CoordinatorsInForce | None = None
    exchanges: ExchangesOfRecords | None = None
    stations: StationReads = field(default_factory=FakeStations)
    photo_files: PhotoFiles = field(default_factory=FakePhotoFiles)
    minutes: int = 0
    service: Annotation = field(init=False)
    rows_by_hand: RowsByHand = field(init=False)

    def __post_init__(self) -> None:
        """Subscribe Annotation's subscriber to the bus and wire the service to the fakes.

        The subscriber and the service read the same limits, so a limit that a test sets decides
        both whether the command refuses a take and whether an arriving take counts (D-370).
        """
        self.rows_by_hand = RowsByHand(self.own)
        self.history.at_replay = self.rows_by_hand.write_again
        self.bus.subscribe(self._subscriber())
        self.service = self.wired(self.media)

    def _subscriber(self) -> Subscriber:
        return AnnotationSubscriber(
            self.own,
            limits=self.limits_in_use(),
            experts=self.experts,
            people=self.people,
            coordinators=self.coordinators,
            models=self.models,
            exchanges=self.exchanges,
        ).subscriber

    def listen_to(self, arrivals: ArrivedRecords) -> None:
        """Let Annotation hear the acts of another history from now on.

        Args:
            arrivals: The history, which must hold every arrival that Annotation already heard.
        """
        self.bus = self.outbox.hear(arrivals)
        self.bus.subscribe(self._subscriber())

    def limits_in_use(self) -> BatchLimits:
        """Give the limits that the world's subscriber and service read.

        Returns:
            The consensus rule's limits over the world's own file, or the fake ones.
        """
        return ConsensusLimits(self.own, self.experts) if self.counts_places else self.limits

    def wired(self, media: MediaReads, work: LocalWorkStore | None = None) -> Annotation:
        """Wire a service to the world's parts, with a media view of the test's choice.

        An integration test passes the kernel's MediaView over the files of its own folder, so
        the service reads Media's real file and local store in place of the fake. A flow that
        crosses Media passes Annotation's own tables of unsaved work, which Media's acts write
        (tests/support/media_beside.py).

        Args:
            media: The media view that the service reads.
            work: The store of the unsaved work, or None for the world's fake.

        Returns:
            The service, which shares the world's file, outbox and other fakes.
        """
        return Annotation(
            self.own,
            outbox=self.outbox,
            clock=self.clock,
            key=self.key,
            reads=self.reads,
            consult=self.consult,
            heartbeats=self.heartbeats,
            work=self.work if work is None else work,
            fields_read=SeenVersions.following(self.bus),
            species_read=SeenVersions.following(self.bus),
            people=self.people,
            experts=self.experts,
            media=media,
            models=self.models,
            store=self.store,
            limits=self.limits_in_use(),
            time_limits=self.time_limits,
            backups=self.backups,
            field_uses=self.field_uses,
            stations=self.stations,
            photo_files=self.photo_files,
        )

    @classmethod
    @contextmanager
    def open(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names each reader that its rule needs.
        cls,
        folder: Path,
        *,
        key: ComputerKeyId = KEY,
        experts: ExpertsInForce | None = None,
        coordinators: CoordinatorsInForce | None = None,
        counts_places: bool = False,
        exchanges: ExchangesOfRecords | None = None,
    ) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.
            key: This computer's key, which every record carries.
            experts: Reads the experts on hand for the consensus rule, or None to waive nothing.
            coordinators: Tells who was a coordinator at an arrival, or None so that no lift of a
                not-public mark counts.
            counts_places: Whether the consensus rule limits the people of each batch.
            exchanges: Tells which exchange brought a record, or None to note no changed field.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        history = History()
        waiting = Waiting(history)
        with (
            open_own_file(folder) as own,
            RecordOutbox(folder / _OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as real,
            history.of_one_world(),
        ):
            bus = RecordBus(history, waiting)
            outbox = HandingOutbox(real, waiting, bus)
            yield cls(
                folder,
                own,
                FakeClock(),
                history,
                bus,
                outbox,
                key=key,
                experts=experts,
                coordinators=coordinators,
                counts_places=counts_places,
                exchanges=exchanges,
            )

    def cover(self, scope: PartitionScope, *sequences: SequenceId) -> None:
        """Tell the fake reads which sequences a scope covers.

        Args:
            scope: The scope.
            *sequences: Its sequences.
        """
        self.reads.covered[scope] = frozenset(sequences)

    def arrive(self, *records: Record, verdict: Verdict = Verdict.COUNTS) -> None:
        """Land records as they arrive from the cloud store, one minute after the last arrival.

        Args:
            *records: The records, in the order they arrive; each takes the next minute.
            verdict: The verdict of the arrival check, the same for every record.
        """
        for record in records:
            self.minutes += 1
            self.history.land(arrival(record, self.minutes, verdict))
        self.bus.catch_up()

    def receive(self, records: Sequence[Record], order: Sequence[int]) -> None:
        """Stamp records one minute apart after the last arrival, then land them in another order.

        A record that lands before the checkpoint makes the subscriber clear its derived rows and
        replay every arrived record, as a file that comes late does (D-597, D-1091).

        Args:
            records: The records, in the order of their stamps.
            order: Their positions in the order this computer receives them.
        """
        first = self.minutes + 1
        stamped = [arrival(record, first + offset) for offset, record in enumerate(records)]
        self.minutes = first + len(records) - 1
        for position in order:
            self.history.land(stamped[position])
            self.bus.catch_up()

    def arrive_in_one_file(self, *records: Record) -> None:
        """Land records as one file, with one stamp, one minute after the last arrival.

        The bus then hands them by identifier, which for the records of one act is a random
        order, as on every computer that receives the file (D-1091).

        Args:
            *records: The records of the file.
        """
        self.minutes += 1
        self.history.land(*(arrival(record, self.minutes) for record in records))
        self.bus.catch_up()

    def by_hand(self) -> AbstractContextManager[RowsByHand]:
        """Write rows that no record of the test gives, and that a replay writes again.

        Returns:
            The context of one transaction, which gives the writer of the rows.
        """
        return self.rows_by_hand.writing()

    def give_field(self, field: ObservationFieldId, readers: FieldReaders) -> None:
        """Add an observation field that the module holds, with the readers it is kept to.

        Args:
            field: The field's identifier.
            readers: Who may read and answer the field.
        """
        with self.by_hand() as rows:
            rows.execute(
                "INSERT INTO observation_field (id, name, description, kind, several_values,"
                " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
                " camtrap_column, has_standard_column, models, organisation)"
                " VALUES (?, ?, NULL, ?, 0, ?, ?, 0, 0, ?, 0, NULL, 0, '[]', ?)",
                (
                    str(field),
                    to_column(wording_of("an invented field")),
                    FieldKind.LIST_OF_VALUES.value,
                    AnswerGranularity.ONE_ANSWER_PER_ANIMAL.value,
                    LevelOfMeasurement.NOMINAL.value,
                    readers.value,
                    str(uuid.UUID(int=3)),
                ),
            )

    def give_field_of_a_sequence(self, sequence: SequenceId, field: ObservationFieldId) -> None:
        """Add the row of one field of one sequence, as a doubt on that field needs it.

        Args:
            sequence: The sequence.
            field: The observation field.
        """
        with self.by_hand() as rows:
            rows.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, refused, arrived_at, sequence, shown_by, field)"
                " VALUES (?, 'Open', 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
                (str(uuid.uuid4()), SEEDED_ARRIVAL, str(sequence), str(field)),
            )

    def foreign_lock(
        self, holder: PersonId, scope: PartitionScope, *sequences: SequenceId
    ) -> Record:
        """Make the record of a lock that another computer wrote, without landing it.

        Args:
            holder: The other coordinator.
            scope: Her level.
            *sequences: The sequences her level covers.

        Returns:
            The lock's record, without a verdict.
        """
        lock = PartitionLock.create(
            PartitionLockId(new_record_id(self.clock.now())),
            holder,
            scope,
            sequences=frozenset(sequences),
            made_at=self.clock.now(),
        )
        return Record(
            identifier=RecordId(lock.id),
            type=PartitionLock.record_type,
            version=1,
            author=holder,
            key=KEY,
            time=self.clock.now(),
            superseded_record=None,
            body=lock.body(),
        )

    def rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read rows of Annotation's own file.

        Args:
            statement: A SELECT statement over the module's tables.
            *parameters: Its parameters.

        Returns:
            The rows.
        """
        return [tuple(row) for row in self.own.connection.execute(statement, parameters)]
