"""An organisation whose records make sequences Final and start experts' checks (UC-47 V6).

Each helper of ``CheckRecords`` makes a record as its author's computer writes it, so a test lands
the same records on several computers, in the order and with the waiting records that it chooses.
``CheckComputer`` is one such computer: Annotation's real file behind the bus, which reads the
experts through a fake of the people view.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator, Mapping
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pydantic import JsonValue

from pacha.annotation.answer_records import ANSWER
from pacha.annotation.box_records import FIELD_OF_A_SEQUENCE
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.domain import (
    BatchAssignment,
    ExpertsCheckChoice,
    OrganisationSettings,
    RemovalRecord,
    Track,
)
from pacha.annotation.experts_check_records import ROLE_GRANT
from pacha.annotation.field_records import OBSERVATION_FIELD
from pacha.annotation.media_records import SEQUENCE
from pacha.annotation.ports import ExchangesOfRecords
from pacha.annotation.shown_records import SHOWN_FIELD
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    ExpertsCheckTrigger,
    FieldReaders,
    Role,
    TrackOrigin,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_founding import FOUNDER, ORGANISATION, founding_record
from tests.support.annotation_records import created_field
from tests.support.bus import stamp_at
from tests.support.clock import FakeClock
from tests.support.consensus import FakeExperts
from tests.support.coordinators import FakeCoordinators

ANNOTATORS: Final = tuple(PersonId(uuid.UUID(int=number)) for number in (101, 102, 103))
"""The three annotators whose agreeing answers make a field Final under the founding's rule."""

SINGLE_ANSWER_FIELDS: Final = ("Sexo", "Etapa de desarrollo", "Tipo de observación")
"""The founding's fields that take one value, which three agreeing answers make Final."""

_AGREED: Final = FieldValueId(uuid.UUID(int=7))
"""The value on which the annotators agree when a test names none."""

_COVERED: Final = SequenceId(uuid.UUID(int=900))
"""A sequence that every take covers, since an assignment gives work; no test reads it."""


@dataclass
class CheckRecords:
    """Makes the records of one organisation, each at the next second of its authors' clocks.

    Attributes:
        clock: The clock that dates the records and orders their identifiers.
        organisation: The organisation that the founding record founds.
        takes: The annotators' takes of one batch without a survey, whose assignments every
            answer names, since an answer counts only while its assignment is open.
        made: How many records exist, which numbers the next one, so every run has the same
            identifiers and draws the same sequences.
    """

    clock: FakeClock = field(default_factory=FakeClock)
    organisation: OrganisationId = ORGANISATION
    takes: list[Record] = field(default_factory=list)
    made: int = 0

    def opening(self) -> list[Record]:
        """Make the founding, with its default rule and fields, and the annotators' takes."""
        founding = founding_record(self.clock, organisation=self.organisation)
        founding = self.make(founding.type, founding.body)
        work = self.batch(None)
        self.takes = [self.take(BatchId(work.identifier), person) for person in ANNOTATORS]
        return [founding, work, *self.takes]

    def take(
        self, batch: BatchId, person: PersonId, kind: AssignmentKind = AssignmentKind.ANNOTATION
    ) -> Record:
        """Make the record of a person who takes a batch."""
        now = self.clock.now()
        taken = BatchAssignment.create(
            person,
            person,
            now,
            batch=batch,
            identifier=AssignmentId(new_record_id(now)),
            kind=kind,
            covered_sequences=frozenset({_COVERED}),
        )
        return self.make(BatchAssignment.record_type, taken.body(), author=person)

    def make(
        self,
        kind: str,
        body: Mapping[str, JsonValue],
        *,
        author: PersonId = FOUNDER,
        supersedes: RecordId | None = None,
    ) -> Record:
        """Make a record of any type.

        Args:
            kind: The record's type.
            body: Its body.
            author: Who signs it.
            supersedes: The record that it replaces, or None.

        Returns:
            The record, without a verdict.
        """
        self.clock.advance(dt.timedelta(seconds=1))
        self.made += 1
        now = self.clock.now()
        # The time part of a real identifier, with a number in place of its random bits.
        numbered = (
            uuid.UUID(str(new_record_id(now))).int >> 80 << 80 | 7 << 76 | 2 << 62 | self.made
        )
        return Record(
            identifier=RecordId(uuid.UUID(int=numbered)),
            type=kind,
            version=1,
            author=author,
            key=KEY,
            time=now,
            superseded_record=supersedes,
            body=dict(body),
        )

    def field_row(
        self, sequence: SequenceId, asked: ObservationFieldId, *, track: Record | None = None
    ) -> Record:
        """Make the record that gives a sequence the row of one field, open until people answer."""
        body = {
            "sequence": str(sequence),
            "field": str(asked),
            "track": None if track is None else str(track.identifier),
        }
        return self.make(FIELD_OF_A_SEQUENCE, body, author=ANNOTATORS[0])

    def answers(self, row: Record, value: FieldValueId = _AGREED) -> list[Record]:
        """Make the three agreeing answers that make a field Final at the last one's arrival."""
        return [
            self.answer(row, person, take, value)
            for person, take in zip(ANNOTATORS, self.takes, strict=True)
        ]

    def answer(self, row: Record, person: PersonId, take: Record, value: FieldValueId) -> Record:
        """Make one person's answer on a field.

        Args:
            row: The record that gave the sequence the field's row.
            person: Who answers.
            take: The record of the take through which she answers.
            value: The value that she gives.
        """
        body: dict[str, JsonValue] = {
            "sequence": row.body["sequence"],
            "field_of_a_sequence": str(created_field(row)),
            "assignment": str(take.identifier),
            "classified_by": str(person),
            "classification_timestamp": self.clock.now().isoformat(),
            "answer_kind": "value",
            "values": [str(value)],
            "accepted_from": [],
        }
        return self.make(ANSWER, body, author=person)

    def shown(self, row: Record, person: PersonId) -> Record:
        """Make the record of a coordinator who shows the answers of a field on purpose."""
        body = {
            "field_of_a_sequence": str(created_field(row)),
            "sequence": row.body["sequence"],
            "shown_at": self.clock.now().isoformat(),
            "closes_answers": False,
        }
        return self.make(SHOWN_FIELD, body, author=person)

    def batch(self, survey: SurveyId | None) -> Record:
        """Make the record of an annotation batch, of a survey or of none."""
        body: dict[str, JsonValue] = {
            "code": "ABC-0101-1a2b",
            "computed_difficulty": "easy",
            "survey": None if survey is None else str(survey),
            "lock": None,
            "blind": False,
            "asked_fields": [],
        }
        return self.make("AnnotationBatch", body)

    def membership(self, batch: Record, sequence: SequenceId) -> Record:
        """Make the record that puts a sequence in a batch."""
        body: dict[str, JsonValue] = {
            "batch": str(batch.identifier),
            "sequence": str(sequence),
            "rank": None,
            "period": {"start": self.clock.now().isoformat(), "end": None},
        }
        return self.make("BatchMembership", body)

    def withdrawal(self, sequence: SequenceId) -> Record:
        """Make Media's record that withdraws a sequence from annotation."""
        return self.make(SEQUENCE, {"id": str(sequence), "withdrawn": 1})

    def track(self, sequence: SequenceId) -> Record:
        """Make the record of a track that the first annotator draws on a sequence."""
        body: dict[str, JsonValue] = {
            "sequence": str(sequence),
            "number": 1,
            "origin": TrackOrigin.DRAWN.value,
        }
        return self.make(Track.record_type, body, author=ANNOTATORS[0])

    def track_removal(self, track: Record) -> Record:
        """Make the record by which the first annotator removes the track they drew."""
        body: dict[str, JsonValue] = {
            "removed": str(track.identifier),
            "removes": Track.record_type,
            "assignment": str(self.takes[0].identifier),
        }
        return self.make(RemovalRecord.record_type, body, author=ANNOTATORS[0])

    def restriction(
        self,
        asked: Mapping[str, JsonValue],
        readers: FieldReaders,
        *,
        after: Record | None = None,
    ) -> Record:
        """Make the coordinator's version of a field that names who reads it (UC-43 V5).

        Args:
            asked: The row of the field in ``observation_field``, as a computer holds it.
            readers: Who reads the field from the version's arrival on.
            after: The version that this one replaces, or None for the first change of a field.
        """
        body: dict[str, JsonValue] = {
            "field": asked["id"],
            "version": 1,
            "organisation": str(self.organisation),
            "name": json.loads(str(asked["name"])),
            "description": None,
            "kind": asked["kind"],
            "several_values": bool(asked["several_values"]),
            "answer_granularity": asked["answer_granularity"],
            "level_of_measurement": asked["level_of_measurement"],
            "unit": None,
            "retired": False,
            "readers": readers.value,
            "depends_on": [],
        }
        replaced = None if after is None else after.identifier
        return self.make(OBSERVATION_FIELD, body, supersedes=replaced)

    def other_idle_days(self) -> Record:
        """Make a settings record that changes the idle days and leaves the starting check."""
        settings = OrganisationSettings.starting(self.organisation)
        body = {**settings.body(), "assignment_idle_days": 20}
        return self.make(OrganisationSettings.record_type, body)

    def settings(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each setting that a test changes.
        self,
        *,
        needed: int = 100,
        size: int = 100,
        when: frozenset[ExpertsCheckTrigger] = frozenset(),
        experts: frozenset[PersonId] | None = None,
        idle_days: int = 14,
        after: Record | None = None,
    ) -> Record:
        """Make a settings record: a new check, or other idle days that carry a check along.

        Args:
            needed: The Final sequences that the check waits for.
            size: The sequences that the experts check.
            when: The causes beyond the start.
            experts: The people chosen, or None for every active expert.
            idle_days: The idle days, which no check reads.
            after: The settings record whose check this one carries along unchanged, or None.
        """
        settings = OrganisationSettings.starting(self.organisation)
        check = ExpertsCheckChoice(when, final_needed=needed, experts=experts)
        body = {
            **settings.body(),
            "assignment_idle_days": idle_days,
            "experts_check_size": size,
            "experts_check": {**check.body(), "set_at": self.clock.now().isoformat()},
        }
        if after is not None:
            body |= {name: after.body[name] for name in ("experts_check_size", "experts_check")}
        return self.make(OrganisationSettings.record_type, body)


@dataclass(frozen=True)
class StartedCheck:
    """One experts' check as a computer's file keeps it.

    Attributes:
        whole: Whether it draws from every Final sequence, and not from a campaign's alone.
        started: The arrival stamp of the record that started it.
        surveys: The surveys whose campaign it checks.
        experts: The people taking part.
        sequences: The sequences drawn.
    """

    whole: bool
    started: dt.datetime
    surveys: AbstractSet[uuid.UUID]
    experts: AbstractSet[uuid.UUID]
    sequences: AbstractSet[uuid.UUID]


def _identifiers(column: object) -> frozenset[uuid.UUID]:
    return frozenset(uuid.UUID(each) for each in json.loads(str(column)))


@dataclass
class CheckComputer:
    """One computer that receives the organisation's records.

    Attributes:
        world: Annotation's real file behind the bus.
    """

    world: PartitionWorld

    @classmethod
    @contextmanager
    def open(
        cls,
        folder: Path,
        experts: ExpertsInForce,
        *,
        exchanges: ExchangesOfRecords | None = None,
    ) -> Iterator[Self]:
        """Open a computer in a folder of its own.

        Args:
            folder: The folder.
            experts: Reads the experts on hand; the computers of one organisation share it.
            exchanges: Tells which exchange brought a record, or None to note no changed field.

        Yields:
            The computer, whose file holds no record yet.
        """
        with PartitionWorld.open(
            folder,
            experts=experts,
            coordinators=FakeCoordinators({FOUNDER}),
            exchanges=exchanges,
        ) as world:
            for person in ANNOTATORS:
                world.people.give(person, Role.ANNOTATOR)
            yield cls(world)

    def land(self, *records: Record, verdict: Verdict = Verdict.COUNTS) -> dt.datetime:
        """Land records, each one minute after the last, and give the last one's stamp."""
        self.world.arrive(*records, verdict=verdict)
        return stamp_at(self.world.minutes)

    def land_in_one_file(self, *records: Record) -> dt.datetime:
        """Land records as one file of one author, and give the stamp that they share."""
        self.world.arrive_in_one_file(*records)
        return stamp_at(self.world.minutes)

    def replay(self, other: Self) -> None:
        """Receive at once every record that landed on another computer, at the same stamps."""
        self.world.history.land(*other.world.history.arrivals.values())
        self.world.bus.catch_up()

    def wait(self, record: Record) -> None:
        """Keep a record in this computer's outbox, as its author's computer does (D-577)."""
        self.world.outbox.append(record)

    def make_final(
        self, records: CheckRecords, sequence: SequenceId, name: str = SINGLE_ANSWER_FIELDS[0]
    ) -> Record:
        """Land a sequence's row of a field and its three answers, and give the row's record."""
        row = records.field_row(sequence, self.field(name))
        self.land(row, *records.answers(row))
        return row

    def join(
        self,
        records: CheckRecords,
        experts: FakeExperts,
        role: Role = Role.EXPERT,
        *,
        person: PersonId | None = None,
    ) -> PersonId:
        """Land the record that grants a person a role, a new person by default, and give her."""
        person, grant = self.grant(records, experts, role, person=person)
        self.land(grant)
        return person

    def leave(self, records: CheckRecords, experts: FakeExperts, person: PersonId) -> Record:
        """Land the record that removes a person's grants, and give it."""
        removal = self.removal(records, experts, person)
        self.land(removal)
        return removal

    def grant(
        self,
        records: CheckRecords,
        experts: FakeExperts,
        role: Role = Role.EXPERT,
        *,
        person: PersonId | None = None,
    ) -> tuple[PersonId, Record]:
        """Make the record that grants a person a role, for the next file that lands here."""
        person = person or PersonId(uuid.UUID(int=201 + len(experts.grants)))
        grant = records.make(ROLE_GRANT, {"person": str(person), "role": role.value})
        landed = ArrivalKey(stamp_at(self.world.minutes + 1), grant.identifier)
        experts.grants.append((person, role, landed.stamp, landed))
        return person, grant

    def removal(self, records: CheckRecords, experts: FakeExperts, person: PersonId) -> Record:
        """Make the record that removes a person's grants, for the next file that lands here."""
        removal = records.make(ROLE_GRANT, {"person": str(person), "removed": True})
        experts.remove(person, ArrivalKey(stamp_at(self.world.minutes + 1), removal.identifier))
        return removal

    def field(self, name: str) -> ObservationFieldId:
        """Give the identifier of a founding's field by its Spanish name."""
        return ObservationFieldId(uuid.UUID(str(self.field_columns(name)["id"])))

    def field_columns(self, name: str) -> dict[str, JsonValue]:
        """Give the row of a founding's field by its Spanish name, by column."""
        ((columns,),) = self.world.rows(
            "SELECT json_object('id', id, 'name', name, 'kind', kind, 'several_values',"
            " several_values, 'answer_granularity', answer_granularity, 'level_of_measurement',"
            " level_of_measurement) FROM observation_field"
            " WHERE json_extract(name, '$.original') = ?",
            name,
        )
        row: dict[str, JsonValue] = json.loads(str(columns))
        return row

    def checks(self) -> list[StartedCheck]:
        """Give the experts' checks in the order in which they started."""
        return [
            StartedCheck(
                whole=bool(whole),
                started=dt.datetime.fromisoformat(str(started)),
                surveys=_identifiers(surveys),
                experts=_identifiers(experts),
                sequences=_identifiers(sequences),
            )
            for whole, started, surveys, experts, sequences in self.world.rows(
                "SELECT whole, started_at, surveys, experts, sequences FROM experts_check"
                " ORDER BY started_at, started_record"
            )
        ]

    def batches_of(self, expert: PersonId) -> list[uuid.UUID | None]:
        """Give the survey of each check batch of an expert, or None, in the batches' order."""
        rows = self.world.rows(
            "SELECT b.survey FROM batch b JOIN review_batch r ON r.id = b.id"
            " WHERE r.checked_by = ? ORDER BY b.id",
            str(expert),
        )
        return [None if survey is None else uuid.UUID(str(survey)) for (survey,) in rows]

    def held_by(self, expert: PersonId) -> list[str]:
        """Give the fields that an expert's check batches hold now, by batch and identifier."""
        rows = self.world.rows(
            "SELECT h.field_of_a_sequence FROM held_field h JOIN review_batch r"
            " ON r.id = h.review_batch WHERE r.checked_by = ? AND h.held = 1"
            " ORDER BY h.review_batch, h.field_of_a_sequence",
            str(expert),
        )
        return [str(row[0]) for row in rows]
