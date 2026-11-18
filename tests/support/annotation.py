"""A world for Annotation's partition commands: its file, its subscriber, a bus and the fakes.

The commands write records through the outbox, and the subscriber turns the records into rows
of the module's own file (D-1056). This world wires the real outbox, bus, subscriber and SQLite
file, and replaces the outside services behind their protocols with fakes (C12 of D-1066): the
other modules' reads, the lock marks of the cloud store and the unsaved work of the computer.
A test lands a record from another computer with ``arrive``, as the exchange does once the
record's file passes the arrival check (D-370).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import LocalWork, PartitionLock
from pacha.annotation.ports import LocalWorkStore
from pacha.annotation.service import Annotation
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import (
    DoubtfulFieldView,
    PartitionScope,
    Period,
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
    LevelOfMeasurement,
    ReviewReason,
    ScopeLevel,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    CameraId,
    ComputerKeyId,
    FieldOfASequenceId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.services import OneFolder, RecordOutbox
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import FakeClock

KEY: Final = ComputerKeyId("ab" * 32)
SURVEY_CODE: Final = "S26"
SHARED_FOLDER: Final = SharedFolder(folder="shared-folder", shared_by="a coordinator")
_OUTBOX_FILE: Final = "outbox.sqlite3"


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
    doubts: tuple[tuple[SequenceId, ObservationFieldId], ...], *, key: str = "birds"
) -> ProposedBatch:
    """Make an invented proposed batch of doubtful fields.

    Args:
        doubts: The sequence and field of each doubtful field, in order.
        key: The proposal's key.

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
            DoubtfulFieldView(sequence=s, field=f, reason=ReviewReason.FLAG) for s, f in doubts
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
class FakeReads:
    """Fakes the reads of the other modules: which sequences a level covers, and a survey's code.

    Attributes:
        covered: The sequences of each scope; a scope the test did not give fails the call.
        hooks: Calls that run once, in order, at the next ``sequences_of``; a test uses one to
            make another computer's lock arrive while a command runs (UC-06 E3.1).
    """

    covered: dict[PartitionScope, frozenset[SequenceId]] = field(default_factory=dict)
    hooks: list[Callable[[], None]] = field(default_factory=list)

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """Give the sequences of a scope, after the hooks the test set.

        Args:
            scope: The scope.

        Returns:
            Its sequences.
        """
        while self.hooks:
            self.hooks.pop(0)()
        return self.covered[scope]

    def survey_code(self, survey: SurveyId) -> str:
        """Give the code of every survey.

        Args:
            survey: The survey.

        Returns:
            The invented code ``S26``.
        """
        del survey  # The tests use one survey.
        return SURVEY_CODE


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
class FakeWork(LocalWorkStore):
    """Fakes the computer's unsaved work, and remembers the proposals it dropped.

    Attributes:
        dropped: The coordinator and lock of each proposal dropped, in order.
    """

    dropped: list[tuple[PersonId, PartitionLockId]] = field(default_factory=list)

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Remember the dropped proposal.

        Args:
            coordinator: The coordinator.
            lock: The lock.
        """
        self.dropped.append((coordinator, lock))

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Fail: no partition command calls it."""
        raise NotImplementedError

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Fail: no partition command calls it."""
        raise NotImplementedError

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Fail: no partition command calls it."""
        raise NotImplementedError

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Fail: no partition command calls it."""
        raise NotImplementedError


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

    def append(self, *records: Record) -> None:
        """Write the records to disk, then hand them to the subscribers.

        Args:
            *records: The records of one act.
        """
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
        service: The service under test.
        clock: The trusted clock.
        history: The arrived records.
        bus: The bus with Annotation's subscriber.
        outbox: The outbox the service writes to.
        reads: The fake reads.
        heartbeats: The fake lock marks.
        work: The fake unsaved work.
        minutes: The minute of the next arrival after the fake clock's start.
    """

    folder: Path
    own: OwnFile
    service: Annotation
    clock: FakeClock
    history: History
    bus: RecordBus
    outbox: HandingOutbox
    reads: FakeReads
    heartbeats: FakeHeartbeats
    work: FakeWork
    minutes: int = 0

    @classmethod
    @contextmanager
    def open(cls, folder: Path, *, key: ComputerKeyId = KEY) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.
            key: This computer's key, which every record carries.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        clock = FakeClock()
        history = History()
        waiting = Waiting(history)
        with (
            open_own_file(folder) as own,
            RecordOutbox(folder / _OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as real,
        ):
            bus = RecordBus(history, waiting)
            bus.subscribe(AnnotationSubscriber(own).subscriber)
            outbox = HandingOutbox(real, waiting, bus)
            reads, heartbeats, work = FakeReads(), FakeHeartbeats(), FakeWork()
            service = Annotation(
                own,
                outbox=outbox,
                clock=clock,
                key=key,
                reads=reads,
                heartbeats=heartbeats,
                work=work,
            )
            yield cls(folder, own, service, clock, history, bus, outbox, reads, heartbeats, work)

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

    def give_field(self, field: ObservationFieldId, readers: FieldReaders) -> None:
        """Add an observation field that the module holds, with the readers it is kept to.

        Args:
            field: The field's identifier.
            readers: Who may read and answer the field.
        """
        with self.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation_field (id, name, description, kind, several_values,"
                " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
                " camtrap_column, has_standard_column, models, organisation)"
                " VALUES (?, ?, NULL, ?, 0, ?, ?, 0, 0, ?, 0, NULL, 0, '[]', ?)",
                (
                    str(field),
                    "an invented field",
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
        with self.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, sequence, shown_by, field)"
                " VALUES (?, 'Open', 0.0, 1, 0, 0, 0, 0, ?, '[]', ?)",
                (str(uuid.uuid4()), str(sequence), str(field)),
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
