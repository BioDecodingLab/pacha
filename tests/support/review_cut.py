"""The review queue of one survey, seeded as the computers that wrote it would leave it.

The tests of the review cut (UC-06 V5) read doubtful fields, the answers that place them and the
species groups from Annotation's own file. Each helper writes the rows that the record of an act
would write, so that a test states only the rows its rule reads (D-1056, C18 of D-1066).
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field

from pacha.shared_kernel.dtos import PartitionProposal, PartitionRequest, PartitionScope
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    BatchKind,
    FieldKind,
    FieldReaders,
    FieldState,
    LeftOutReason,
    PartitionCriterion,
    ReviewReason,
    Role,
    ScopeLevel,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PartitionLockId,
    SequenceId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.offer_scene import OfferScene
from tests.support.partition_data import field_id, give_state, named, person
from tests.support.review_votes import seed_vote
from tests.support.take import Scene

FIRST_ENTRY = dt.datetime(2029, 12, 1, tzinfo=dt.UTC)
"""When the first doubt entered the queue, before the clock of every test."""
SPECIES = field_id("species")
"""The species field."""
COUNT = field_id("count")
"""A field of one value per sequence that depends on no species."""
ALMA = person("Alma")
"""The coordinator."""

SCOPE = PartitionScope(
    kind=BatchKind.REVIEW,
    level=ScopeLevel.SURVEY,
    survey=SurveyId(named("survey", "Census")),
    stations=frozenset(),
    deployments=frozenset(),
    prioritised_set=None,
    batches=frozenset(),
)
"""The survey whose doubtful fields Alma cuts."""


@dataclass
class ReviewScene:
    """A module over a survey with a species field, a count field and no doubt yet.

    Attributes:
        world: The wired module.
        sequences: The sequences of the survey, in the order the test made them.
    """

    world: PartitionWorld
    sequences: list[SequenceId] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Make the two fields."""
        self.give_field(SPECIES, kind=FieldKind.SPECIES)
        self.give_field(COUNT)

    def give_field(
        self,
        identifier: ObservationFieldId,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        *,
        kind: FieldKind = FieldKind.LIST_OF_VALUES,
    ) -> ObservationFieldId:
        """Add an observation field of a kind, kept to some readers."""
        self.world.give_field(identifier, readers)
        self._write("UPDATE observation_field SET kind = ? WHERE id = ?", kind, str(identifier))
        return identifier

    def sequence(self) -> SequenceId:
        """Add a sequence of the survey, one day after the last."""
        number = len(self.sequences)
        self.sequences.append(SequenceId(named("sequence", f"review {number}")))
        # Describing the survey again keeps the facts that a test changed.
        changed = dict(self.world.reads.facts)
        OfferScene(Scene(self.world)).describe(self.sequences)
        self.world.reads.facts.update(changed)
        self.world.cover(SCOPE, *self.sequences)
        return self.sequences[-1]

    def group(self, name: str) -> uuid.UUID:
        """Add a species group of the organisation."""
        identifier = named("species group", name)
        self._write(
            "INSERT INTO species_group (id, name, organisation) VALUES (?, ?, ?)",
            str(identifier),
            name,
            str(uuid.UUID(int=3)),
        )
        return identifier

    def value(self, name: str) -> FieldValueId:
        """Add a value to the species field that names no species, such as a blank's."""
        value = FieldValueId(named("species", name))
        self._write(
            "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term, added_at,"
            " retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
            str(value),
            f'{{"es": "{name}"}}',
            FIRST_ENTRY.isoformat(),
            str(SPECIES),
        )
        return value

    def species(self, name: str, group: uuid.UUID | None) -> FieldValueId:
        """Add a species to the list, in a group or in none."""
        value = self.value(name)
        self._write(
            "INSERT INTO species (id, scientific_name, rank, sensitive, identified_individually,"
            " \"group\") VALUES (?, ?, 'species', 0, 0, ?)",
            str(value),
            name,
            None if group is None else str(group),
        )
        return value

    def row(
        self,
        sequence: SequenceId,
        of_field: ObservationFieldId = SPECIES,
        *,
        track: TrackId | None = None,
        state: FieldState = FieldState.OPEN,
    ) -> FieldOfASequenceId:
        """Write one row of a field of a sequence, with no doubt yet."""
        row = give_state(self.world, sequence, of_field, state)
        if track is not None:
            self._write("UPDATE field_of_a_sequence SET track = ? WHERE id = ?", str(track), row)
        return FieldOfASequenceId(uuid.UUID(row))

    def queue(
        self,
        row: FieldOfASequenceId,
        reason: ReviewReason = ReviewReason.FLAG,
        *,
        minutes: int = 0,
    ) -> None:
        """Send a row to the experts, some minutes after the first entry of the queue."""
        entered = FIRST_ENTRY + dt.timedelta(minutes=minutes)
        self._write(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
            " field_of_a_sequence) VALUES (?, ?, ?, 1, NULL, ?)",
            str(uuid.uuid4()),
            reason.value,
            entered.isoformat(timespec="microseconds"),
            str(row),
        )

    def doubt(
        self,
        sequence: SequenceId | None = None,
        of_field: ObservationFieldId = SPECIES,
        *,
        reason: ReviewReason = ReviewReason.FLAG,
        minutes: int = 0,
        track: TrackId | None = None,
    ) -> FieldOfASequenceId:
        """Make a new row of a field and send it to the experts, on a new sequence by default."""
        row = self.row(sequence or self.sequence(), of_field, track=track)
        self.queue(row, reason, minutes=minutes)
        return row

    def answer(
        self,
        row: FieldOfASequenceId,
        value: FieldValueId | None,
        *,
        by: str = "Berta",
        kind: AnswerKind = AnswerKind.VALUE,
    ) -> str:
        """Seed an annotator's counted answer on a row."""
        return seed_vote(self.world, person(by), value, role=Role.ANNOTATOR, row=row, kind=kind)

    def change(self, statement: str, *parameters: object) -> None:
        """Change a row that a test arranged, as a later record would."""
        self._write(statement, *parameters)

    def request(self, **changes: object) -> PartitionRequest:
        """Ask for review batches by species group, of up to 30, with every reason and field."""
        return request_for_every_doubt().model_copy(update=changes)

    def lock(self) -> PartitionLockId:
        """Lock the survey's doubtful fields for Alma."""
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(ALMA, lock, SCOPE)
        return lock

    def propose(self, **changes: object) -> PartitionProposal:
        """Lock the survey and read the proposal of a request."""
        return self.world.service.get_partition_proposal(ALMA, self.lock(), self.request(**changes))

    def accept(self, **changes: object) -> PartitionLockId:
        """Accept the proposal of a request, and give the lock under which it was made."""
        lock = self.lock()
        request = self.request(**changes)
        proposal = self.world.service.get_partition_proposal(ALMA, lock, request)
        self.world.service.accept_partition(ALMA, lock, list(proposal.batches), 30)
        return lock

    def groups(self) -> list[str | None]:
        """Give the group of each batch that a proposal of every doubt makes."""
        return [batch.species_group for batch in self.propose().batches]

    def left_out(self, **changes: object) -> dict[LeftOutReason, int]:
        """Give the causes and counts that a request leaves out."""
        groups = self.world.service.list_left_out_groups(ALMA, self.request(**changes))
        return {group.reason: group.count for group in groups}

    def _write(self, statement: str, *parameters: object) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(statement, parameters)


def request_for_every_doubt() -> PartitionRequest:
    """Ask for review batches of the survey by species group, of up to 30 doubtful fields.

    Returns:
        The request, over every field and every reason.
    """
    return PartitionRequest(
        scope=SCOPE,
        period=None,
        filters=None,
        criterion=PartitionCriterion.BY_SPECIES_GROUP,
        fields=frozenset(),
        doubt_reasons=frozenset(),
        batch_size=30,
        blind=False,
    )
