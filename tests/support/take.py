"""Scenes for the take of a batch: a batch on offer, its people and the answers already given.

A scene builds the batch through the commands of UC-06, so its rows come from the records that the
real outbox, bus and subscriber derive, and it seeds only what no operation of this task writes:
the people, the sizes of the media and the answers that other people already gave (D-1056).
"""

import uuid
from dataclasses import dataclass, field

from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.dtos import ProposedBatch
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    BatchKind,
    FieldReaders,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import (
    KEY,
    REQUEST_SIZE,
    SEEDED_ARRIVAL,
    PartitionWorld,
    proposed_annotation,
    proposed_review,
    station_scope,
)

COORDINATOR = PersonId(uuid.UUID(int=900))
"""The coordinator who cuts every batch of a scene."""


@dataclass(frozen=True)
class Offer:
    """A batch on offer, as its coordinator accepted it.

    Attributes:
        batch: The batch's identifier.
        kind: Whether it holds whole sequences or doubtful fields.
        sequences: The sequences it holds, or those of its doubtful fields.
        fields: The observation fields it asks or holds.
        station: The station of the level that the coordinator locked to cut it.
    """

    batch: BatchId
    kind: BatchKind
    sequences: tuple[SequenceId, ...]
    fields: tuple[ObservationFieldId, ...]
    station: StationId


@dataclass
class Scene:
    """One world with the people who take batches in it.

    Attributes:
        world: The wired module.
        people: The people the scene made, by the name a test gives them.
    """

    world: PartitionWorld
    people: dict[str, PersonId] = field(default_factory=dict)

    def person(self, name: str, *roles: Role) -> PersonId:
        """Make an active person with the roles she holds now.

        Args:
            name: The name a test calls her by.
            *roles: Her roles in force.

        Returns:
            Her identifier.
        """
        person = PersonId(uuid.uuid4())
        self.world.people.give(person, *roles)
        self.people[name] = person
        return person

    def annotation_batch(
        self,
        *,
        sequences: int = 3,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        fields: int = 1,
        founded: tuple[ObservationFieldId, ...] = (),
        held: tuple[SequenceId, ...] = (),
    ) -> Offer:
        """Cut an annotation batch with the coordinator's commands and leave it on offer.

        Args:
            sequences: How many sequences it holds.
            readers: Who may answer the fields it asks.
            fields: How many fields it asks.
            founded: Fields that a founding record already gave, which the batch asks in place
                of new fields; when given, ``readers`` and ``fields`` go unread.
            held: The first sequences of the batch, when Media's real world made them; the
                batch holds new ones after them, up to ``sequences``.

        Returns:
            The batch.
        """
        held = (*held, *(SequenceId(uuid.uuid4()) for _ in range(sequences - len(held))))
        asked = founded or tuple(ObservationFieldId(uuid.uuid4()) for _ in range(fields))
        for observation_field in () if founded else asked:
            self.world.give_field(observation_field, readers)
        return self._accept(
            BatchKind.ANNOTATION, held, asked, proposed_annotation(held, frozenset(asked))
        )

    def review_batch(
        self,
        *,
        doubts: int = 2,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        held: tuple[SequenceId, ...] = (),
    ) -> Offer:
        """Cut a review batch that holds one doubtful field in each of several sequences.

        Args:
            doubts: How many doubtful fields it holds, one per sequence.
            readers: Who may answer the field.
            held: The first sequences of the batch, when Media's real world made them; the batch
                holds new ones after them, up to ``doubts``.

        Returns:
            The batch.
        """
        held = (*held, *(SequenceId(uuid.uuid4()) for _ in range(doubts - len(held))))
        observation_field = ObservationFieldId(uuid.uuid4())
        self.world.give_field(observation_field, readers)
        for sequence in held:
            self.world.give_field_of_a_sequence(sequence, observation_field)
        proposed = proposed_review(tuple((sequence, observation_field) for sequence in held))
        return self._accept(BatchKind.REVIEW, held, (observation_field,), proposed)

    def review_batch_over(
        self,
        doubts: tuple[tuple[SequenceId, ObservationFieldId], ...],
        reason: ReviewReason,
    ) -> Offer:
        """Cut a review batch over fields that answers already sent to the experts.

        Args:
            doubts: The sequence and the field of each doubtful field, in order.
            reason: Why the proposal shows each field as doubtful.

        Returns:
            The batch.
        """
        held = tuple(dict.fromkeys(sequence for sequence, _ in doubts))
        asked = tuple(dict.fromkeys(observation_field for _, observation_field in doubts))
        return self._accept(BatchKind.REVIEW, held, asked, proposed_review(doubts, reason=reason))

    def lock_level(self, offer: Offer, *, review: bool = False) -> PartitionLockId:
        """Lock the level of a batch's station, as a second coordinator who changes it does.

        The lock covers the batch's sequences and stays held, so the batch is no longer on offer
        and no person may be named on it (UC-07 E5, UC-06 V9).

        Args:
            offer: The batch on offer.
            review: Whether the lock is of review batches; a lock covers only its own kind.

        Returns:
            The lock's identifier.
        """
        kind = BatchKind.REVIEW if review else BatchKind.ANNOTATION
        scope = station_scope(offer.station, kind=kind)
        self.world.cover(scope, *offer.sequences)
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(PersonId(uuid.uuid4()), lock, scope)
        return lock

    def foreign_take(
        self, person: PersonId, offer: Offer, *, covering: frozenset[SequenceId] | None = None
    ) -> Record:
        """Make the record of a take that another computer wrote, without landing it.

        Args:
            person: The person who took the batch.
            offer: The batch.
            covering: The sequences her take covers; None covers every sequence of the batch.

        Returns:
            The take's record, without a verdict.
        """
        now = self.world.clock.now()
        kind = (
            AssignmentKind.ANNOTATION
            if offer.kind is BatchKind.ANNOTATION
            else AssignmentKind.REVIEW
        )
        taken = BatchAssignment.create(
            person,
            person,
            now,
            batch=offer.batch,
            identifier=AssignmentId(new_record_id(now)),
            kind=kind,
            covered_sequences=frozenset(offer.sequences) if covering is None else covering,
        )
        return Record(
            identifier=RecordId(taken.id),
            type=BatchAssignment.record_type,
            version=1,
            author=person,
            key=KEY,
            time=now,
            superseded_record=None,
            body=taken.body(),
        )

    def written(self) -> list[Record]:
        """List every record that this computer's commands wrote, in order."""
        return [record for act in self.world.outbox.appended for record in act]

    def _accept(
        self,
        kind: BatchKind,
        held: tuple[SequenceId, ...],
        asked: tuple[ObservationFieldId, ...],
        proposed: ProposedBatch,
    ) -> Offer:
        station = StationId(uuid.uuid4())
        scope = station_scope(station, kind=kind)
        self.world.cover(scope, *held)
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(COORDINATOR, lock, scope)
        self.world.service.accept_partition(COORDINATOR, lock, [proposed], REQUEST_SIZE)
        (row,) = self.world.rows("SELECT id FROM batch ORDER BY rowid DESC LIMIT 1")
        return Offer(BatchId(uuid.UUID(str(row[0]))), kind, held, asked, station)

    # pylint: disable-next=too-many-arguments  # A seeded answer names each of these parts.
    def seed_answer(  # noqa: PLR0913  # The seeded answer's parts, as pylint's disable says.
        self,
        person: PersonId,
        sequence: SequenceId,
        observation_field: ObservationFieldId,
        *,
        state: str = "Current",
        assignment: AssignmentId | None = None,
        identifier: uuid.UUID | None = None,
        waits: bool = False,
    ) -> str:
        """Seed an answer that a person gave on a field, as another task will write it.

        Args:
            person: Who answered.
            sequence: The sequence.
            observation_field: The field.
            state: The answer's state, Current or Superseded.
            assignment: The assignment that her answer belongs to, or None for an answer that
                belongs to none.
            identifier: The answer's identifier, which a version of the answer must name as the
                record that it supersedes; a new one by default.
            waits: Whether the answer still waits in the outbox, so no other computer has it.

        Returns:
            The answer's identifier.
        """
        row = self._field_row(sequence, observation_field)
        answer = str(uuid.uuid4() if identifier is None else identifier)
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', '2030-01-07T09:30:00.000000+00:00', ?, NULL, ?, ?, NULL)",
                (answer, None if waits else SEEDED_ARRIVAL, str(sequence), row),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
                " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
                " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
                " assignment, accepted_from) VALUES (?, 'value', 0, NULL, NULL, 0, NULL, NULL,"
                " NULL, 1, 0, NULL, 0, 0, 0, ?, ?, '[]', ?, '[]')",
                (answer, state, str(person), None if assignment is None else str(assignment)),
            )
        return answer

    def seed_discard(self, answer: str) -> None:
        """Seed a coordinator's discard of one answer, as the task of the discard will write it.

        Args:
            answer: The answer's identifier.
        """
        discard = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason) VALUES (?, ?, ?)",
                (discard, "2030-01-07T09:00:00.000000+00:00", "a wrong camera clock"),
            )
            connection.execute(
                "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
                (discard, answer),
            )

    def _field_row(self, sequence: SequenceId, observation_field: ObservationFieldId) -> str:
        statement = "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
        found = self.world.rows(statement, str(sequence), str(observation_field))
        if not found:
            self.world.give_field_of_a_sequence(sequence, observation_field)
            found = self.world.rows(statement, str(sequence), str(observation_field))
        return str(found[0][0])

    def finalise(self, sequence: SequenceId, observation_field: ObservationFieldId) -> None:
        """Make every row of a field of a sequence Final, as the consensus rule will.

        Args:
            sequence: The sequence.
            observation_field: The field.
        """
        self._field_row(sequence, observation_field)
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ? AND field = ?",
                (str(sequence), str(observation_field)),
            )
