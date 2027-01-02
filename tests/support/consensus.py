"""Several annotators who answer one sequence, for the tests of the consensus rule (D-691).

The scene founds the organisation, so its first rule is in force, and cuts a batch of one
sequence that asks a list field and the count (tests/support/answers.py). Each annotator takes
the batch and answers through the real service, and her records arrive through the real bus.
The list field takes one value per answer here; the vote on a field with several values has
tests of its own.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final, Self

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.defaults import FieldRole
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import FieldAnswer, SequenceAnswer
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, AnswerScene, answer_on, flagged, given_value
from tests.support.take import Offer, Scene


@dataclass
class FakeExperts:
    """Fakes the people view's grants of the roles that the rule reads, each from its arrival.

    Attributes:
        grants: Each grant's person, role, first instant and its record's arrival key.
        asked: The organisations whose experts a reading asked for.
        removals: The arrival of the removal of each person whose grants ended.
        organisation: The organisation of every person with a grant, or None.
    """

    grants: list[tuple[PersonId, Role, dt.datetime, ArrivalKey]] = field(default_factory=list)
    asked: set[OrganisationId] = field(default_factory=set)
    removals: dict[PersonId, ArrivalKey] = field(default_factory=dict)
    organisation: OrganisationId | None = None

    def grant(
        self, role: Role, since: dt.datetime, *, arrived: dt.datetime | None = None
    ) -> PersonId:
        """Give a new person a grant of a role from an instant on.

        Args:
            role: Expert or specialist.
            since: The grant's first instant.
            arrived: The stamp of the grant's record; None gives it its first instant. The record
                comes before every other record of the same stamp.

        Returns:
            The person.
        """
        person = PersonId(uuid.uuid4())
        landed = ArrivalKey(since if arrived is None else arrived, RecordId(uuid.UUID(int=0)))
        self.grants.append((person, role, since, landed))
        return person

    def organisation_of(self, person: PersonId) -> OrganisationId | None:
        """Give the organisation of a person with a grant, which the fake keeps.

        Args:
            person: The person.

        Returns:
            The organisation of ``organisation`` for a person with a grant, or None.
        """
        known = any(granted == person for granted, *_ in self.grants)
        return self.organisation if known else None

    def remove(self, person: PersonId, arrived: ArrivalKey) -> None:
        """Remove a person's grants from a record's arrival on.

        Args:
            person: The person whose grants end.
            arrived: The arrival key of the removal's record.
        """
        self.removals[person] = arrived

    def experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the experts and specialists on hand when a record arrived.

        Args:
            organisation: The organisation, which the fake keeps in ``asked``.
            arrival: The record's arrival key.

        Returns:
            The people whose grant's record arrived before the key and whose first instant is
            not after its stamp; a world holds one organisation, so every grant is its own.
        """
        self.asked.add(organisation)
        return ExpertsOnHand(
            experts=self._holding(Role.EXPERT, arrival),
            specialists=self._holding(Role.SPECIALIST, arrival),
        )

    def coordinators_at(
        self, organisation: OrganisationId, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the coordinators when a record arrived.

        Args:
            organisation: The organisation, which the fake keeps in ``asked``.
            arrival: The record's arrival key.

        Returns:
            The people whose coordinator grant had arrived by then.
        """
        self.asked.add(organisation)
        return self._holding(Role.COORDINATOR, arrival)

    def _holding(self, role: Role, arrival: ArrivalKey) -> frozenset[PersonId]:
        return frozenset(
            person
            for person, granted, since, landed in self.grants
            if granted is role
            and landed <= arrival
            and since <= arrival.stamp
            and not (person in self.removals and self.removals[person] <= arrival)
        )

    def active_experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the same people as ``experts_at``, since the fake sets nobody inactive.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key.

        Returns:
            The experts and specialists on hand.
        """
        return self.experts_at(organisation, arrival)

    def was_expert_at_or_before(self, person: PersonId, arrival: ArrivalKey) -> bool:
        """Tell whether a grant of the expert role had begun by an arrival.

        Args:
            person: The person.
            arrival: The record's arrival key.

        Returns:
            True when one had, whether or not a removal ended it since. No scene removes a grant
            before its first instant.
        """
        return any(
            holder == person
            and granted is Role.EXPERT
            and landed <= arrival
            and since <= arrival.stamp
            for holder, granted, since, landed in self.grants
        )


@dataclass(frozen=True)
class Voter:
    """One person who took the batch.

    Attributes:
        person: Her identifier.
        assignment: Her assignment.
    """

    person: PersonId
    assignment: AssignmentId


@dataclass
class VoteScene:
    """The founded organisation, its batch and the records that arrived, in arrival order.

    Attributes:
        answers: The batch and what the answers name.
        arrived: Every record that arrived, in arrival order, the founding first.
    """

    answers: AnswerScene
    arrived: list[Record] = field(default_factory=list)

    @classmethod
    def found(cls, world: PartitionWorld, *, sequences: int = 1) -> Self:
        """Found the organisation and cut its batch, with no answer yet.

        Args:
            world: A fresh world.
            sequences: How many sequences the batch holds; the first one carries the animal.

        Returns:
            The scene; the founding and the first take have arrived.
        """
        answers = AnswerScene.take(world, sequences=sequences)
        with world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET several_values = 0 WHERE id = ?",
                (str(answers.listed),),
            )
        made = cls(answers)
        founding = founding_record(world.clock)
        world.arrive(founding)
        made.arrived.append(founding)
        made.arrive_written()
        return made

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.answers.world

    @property
    def first(self) -> Voter:
        """The annotator who took the batch first."""
        return Voter(self.answers.holder, self.answers.assignment)

    def annotator(self, kind: AssignmentKind = AssignmentKind.ANNOTATION) -> Voter:
        """Let one more annotator take the batch, and land her take.

        Args:
            kind: The kind of work her assignment stands for. A review assignment, which only
                experts hold, gives her answer an expert's weight, and an escalation gives it no
                role yet (ROLE_OF_WORK of pacha.annotation.consensus.field_states).

        Returns:
            Her and her assignment.
        """
        person = PersonId(uuid.uuid4())
        annotating = kind is AssignmentKind.ANNOTATION
        roles = (Role.ANNOTATOR,) if annotating else (Role.ANNOTATOR, Role.EXPERT)
        self.world.people.give(person, *roles)
        self.world.service.take_batch(person, self.answers.offer.batch)
        written = [record for batch in self.world.outbox.appended for record in batch]
        voter = Voter(person, AssignmentId(written[-1].identifier))
        if not annotating:
            with self.world.by_hand() as rows:
                rows.execute(
                    "UPDATE assignment SET kind = ? WHERE id = ?",
                    (kind.value, str(voter.assignment)),
                )
        self.arrive_written()
        return voter

    def make_species(self, *, sensitive: bool) -> None:
        """Make the list the species field and its first value a species.

        Args:
            sensitive: Whether the rule in force marks the species sensitive (D-696, D-948).
        """
        name = "Tapirus pinchaque" if sensitive else "Odocoileus virginianus"
        with self.world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET kind = 'species' WHERE id = ?",
                (str(self.answers.listed),),
            )
            rows.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, 'species', ?, 0)",
                (str(self.answers.values[0]), name, int(sensitive)),
            )

    def term_blank_and_animal(self) -> None:
        """Give the list's two values the terms that «Vacía» and «Animal» carry (D-083)."""
        with self.world.by_hand() as rows:
            for value, term in zip(self.answers.values, ("blank", "animal"), strict=True):
                rows.execute(
                    "UPDATE field_value SET camtrap_term = ? WHERE id = ?", (term, str(value))
                )

    def answer(
        self, voter: Voter, value: FieldValueId | None = None, *, count: str | None = "2"
    ) -> None:
        """Record her answer to the sequence through the service, without landing it.

        Args:
            voter: Who answers.
            value: The value of the list field; None gives the first plain value.
            count: The count she gives, or None to leave the count unanswered.
        """
        chosen = self.answers.chose(self.answers.values[0] if value is None else value)
        self.record(voter, self.answers.answer(chosen, number=count))

    def flag(self, voter: Voter) -> None:
        """Record her flag on the list field, with her count, without landing it.

        Args:
            voter: Who flags.
        """
        self.record(voter, self.answers.answer(self.answers.flag("una sombra")))

    def record(self, voter: Voter, answer: SequenceAnswer) -> None:
        """Record any answer of hers through the service, without landing it.

        Args:
            voter: Who answers.
            answer: Her answer to the sequence.
        """
        self.world.service.record_sequence_answers(
            voter.person, voter.assignment, self.answers.sequence, answer
        )

    def unarrived(self) -> list[Record]:
        """List the records written so far that have not arrived yet, in the order written.

        Returns:
            The records still waiting.
        """
        landed = {record.identifier for record in self.arrived}
        written = [record for batch in self.world.outbox.appended for record in batch]
        return [record for record in written if record.identifier not in landed]

    def arrive(self, records: list[Record], verdict: Verdict = Verdict.COUNTS) -> None:
        """Land the given records now, in the order given, each one minute after the last.

        Args:
            records: The records that arrive, which may be older than records that landed before.
            verdict: The verdict of the arrival check on these records.
        """
        self.world.arrive(*records, verdict=verdict)
        self.arrived.extend(records)

    def arrive_written(self, verdict: Verdict = Verdict.COUNTS) -> list[Record]:
        """Land every written record that has not arrived yet, in the order it was written.

        Args:
            verdict: The verdict of the arrival check on these records.

        Returns:
            The records landed now.
        """
        new = self.unarrived()
        self.arrive(new, verdict)
        return new

    def field_row(self, *, count: bool = False) -> dict[str, object]:
        """Read the row of the list field, or of the count, for the sequence's track.

        Args:
            count: True for the count's row.

        Returns:
            The row's columns by name.
        """
        observation_field = self.answers.number if count else self.answers.listed
        cursor = self.world.own.connection.execute(
            "SELECT * FROM field_of_a_sequence WHERE field = ? AND track = ?",
            (str(observation_field), str(self.answers.track)),
        )
        (row,) = cursor.fetchall()
        return dict(zip([column[0] for column in cursor.description], row, strict=True))

    def state(self, *, count: bool = False) -> tuple[object, object, object, object]:
        """Read the state, the lead, the answers still needed and the final number of a field.

        Args:
            count: True for the count's row.

        Returns:
            The four columns.
        """
        row = self.field_row(count=count)
        return row["state"], row["lead"], row["answers_still_needed"], row["final_number"]

    def answer_states(self, voter: Voter) -> list[tuple[object, ...]]:
        """Read the state and the role of each of her answers to the list field, by arrival.

        Args:
            voter: Whose answers.

        Returns:
            The state and the author's role of each answer.
        """
        return self.world.rows(
            "SELECT a.state, a.author_role FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND f.field = ? ORDER BY o.arrived_at, a.id",
            str(voter.person),
            str(self.answers.listed),
        )


@dataclass
class FoundedBatch:
    """A batch that asks two fields of the founding, so a replay rebuilds every row it reads.

    The fields are the founding's observation type, which takes one value, and its behaviour,
    which takes several (D-688). Their rows and values come from the founding record, unlike
    the fields that other scenes seed by hand, which a replay after a late record would clear.
    The first answer to each field creates the field of the sequence, as it does in PACHA.

    Attributes:
        world: The wired module.
        offer: The batch.
        track: The track of the first sequence that the annotators answer.
        kinds: The observation type and the values of its list, by their Spanish names.
        behaviours: The behaviour and the values of its list, by their Spanish names.
        further: The other fields that the batch asks, by their role, each with its values.
    """

    world: PartitionWorld
    offer: Offer
    track: TrackId
    kinds: tuple[ObservationFieldId, dict[str, FieldValueId]]
    behaviours: tuple[ObservationFieldId, dict[str, FieldValueId]]
    further: dict[FieldRole, tuple[ObservationFieldId, dict[str, FieldValueId]]] = field(
        default_factory=dict
    )

    @classmethod
    def found(
        cls,
        world: PartitionWorld,
        founding: Record | None = None,
        *,
        sequences: int = 1,
        further: tuple[FieldRole, ...] = (),
    ) -> Self:
        """Found the organisation, cut the batch and seed its track, whose fields come by answers.

        Args:
            world: A fresh world.
            founding: The founding record that arrives, such as one that another computer of a
                test sent; None makes one at the clock's instant.
            sequences: How many sequences the batch holds; the first one has the track.
            further: The roles of the other founding fields that the batch asks.

        Returns:
            The batch, on offer, with no take yet.
        """
        founding = founding_record(world.clock) if founding is None else founding
        world.arrive(founding)
        kinds, behaviours = (
            founded_field(world, founding.identifier, role)
            for role in (FieldRole.OBSERVATION_TYPE, FieldRole.BEHAVIOUR)
        )
        others = {role: founded_field(world, founding.identifier, role) for role in further}
        offer = Scene(world).annotation_batch(
            sequences=sequences,
            founded=(kinds[0], behaviours[0], *(asked for asked, _ in others.values())),
        )
        world.media.sizes[offer.batch] = 1_000
        track = open_track(world, offer.sequences[0])
        return cls(world, offer, track, kinds, behaviours, others)

    @property
    def sequence(self) -> SequenceId:
        """The batch's first sequence, which the annotators answer."""
        return self.offer.sequences[0]

    @property
    def kind_row(self) -> FieldOfASequenceId:
        """The row of the observation type of the animal that the track shows."""
        return field_identifier(self.sequence, self.kinds[0], self.track)

    def with_more_animals(self, count: int) -> list[Self]:
        """Seed more animals on the batch's first sequence, and give the batch over each animal.

        Args:
            count: How many animals to add.

        Returns:
            The batch over each animal, the one whose observation type has the highest identifier
            first, so that the order of the identifiers is never the order of arrival.
        """
        added = [
            dataclasses.replace(self, track=open_track(self.world, self.sequence))
            for _ in range(count)
        ]
        return sorted((self, *added), key=lambda animal: str(animal.kind_row), reverse=True)

    def with_the_next_sequence(self) -> tuple[Self, Self]:
        """Seed an animal on the batch's second sequence, and give the batch over each sequence.

        Returns:
            The batch over its first sequence, then over its second one.
        """
        first, second, *others = self.offer.sequences
        offer = dataclasses.replace(self.offer, sequences=(second, first, *others))
        track = open_track(self.world, second)
        return self, dataclasses.replace(self, offer=offer, track=track)

    def take(self) -> Voter:
        """Let a new annotator take the batch, without landing her take.

        Returns:
            Her and her assignment.
        """
        return take_batch(self.world, self.offer)

    def answer(self, voter: Voter, kind: str, *behaviours: str) -> None:
        """Record her observation type and her behaviours, without landing them.

        Args:
            voter: Who answers.
            kind: The Spanish name of the observation type she chooses.
            *behaviours: The Spanish names of the behaviours she chooses.
        """
        self._record(
            voter,
            given_value(self.kinds[0], str(self.kinds[1][kind])),
            *(given_value(self.behaviours[0], str(self.behaviours[1][b])) for b in behaviours),
        )

    def flag(self, voter: Voter, *behaviours: str) -> None:
        """Record her flag on the observation type, with her doubt, without landing it.

        Args:
            voter: Who flags.
            *behaviours: The Spanish names of the behaviours she chooses, since the batch asks
                the behaviour of every track she answers.
        """
        self._record(
            voter,
            flagged(self.kinds[0], "una sombra"),
            *(given_value(self.behaviours[0], str(self.behaviours[1][b])) for b in behaviours),
        )

    def _record(self, voter: Voter, *given: FieldAnswer) -> None:
        record_track(self.world, voter, self.sequence, self.track, *given)

    def arrive_waiting(self) -> None:
        """Land every record that this computer wrote and that has not arrived yet."""
        land_waiting(self.world)

    def states(self) -> list[tuple[object, ...]]:
        """Read the state and the lead of the observation type, then of the behaviour."""
        return [
            self.world.rows(
                "SELECT state, lead FROM field_of_a_sequence WHERE field = ? AND track = ?",
                str(observation_field),
                str(self.track),
            )[0]
            for observation_field in (self.kinds[0], self.behaviours[0])
        ]


def open_track(world: PartitionWorld, sequence: SequenceId) -> TrackId:
    """Seed one track of a sequence, whose fields the first answers create.

    Args:
        world: The wired module.
        sequence: The sequence.

    Returns:
        The track.
    """
    track = TrackId(uuid.uuid4())
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
            (str(track), str(sequence)),
        )
    return track


def take_batch(world: PartitionWorld, offer: Offer, person: PersonId | None = None) -> Voter:
    """Let an annotator take a batch, without landing her take.

    Args:
        world: The wired module.
        offer: The batch on offer.
        person: Who takes it, whose roles the world already knows; None makes a new annotator.

    Returns:
        Her and her assignment.
    """
    if person is None:
        person = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    world.service.take_batch(person, offer.batch)
    written = [record for batch in world.outbox.appended for record in batch]
    return Voter(person, AssignmentId(written[-1].identifier))


def record_track(
    world: PartitionWorld,
    voter: Voter,
    sequence: SequenceId,
    track: TrackId,
    *given: FieldAnswer,
) -> None:
    """Record a voter's answers on the one track of a sequence, without landing them.

    Args:
        world: The wired module.
        voter: Who answers.
        sequence: The sequence.
        track: Its track.
        *given: Her answer to each field.
    """
    world.service.record_sequence_answers(
        voter.person, voter.assignment, sequence, answer_on(sequence, track, *given)
    )


def land_waiting(world: PartitionWorld) -> None:
    """Land every record that this computer wrote and that has not arrived yet.

    Args:
        world: The wired module.
    """
    landed = {arrival.record.identifier for arrival in world.history.arrivals.values()}
    written = [record for act in world.outbox.appended for record in act]
    world.arrive(*[record for record in written if record.identifier not in landed])


def founded_field(
    world: PartitionWorld, founding: RecordId, role: FieldRole
) -> tuple[ObservationFieldId, dict[str, FieldValueId]]:
    """Give the identifier of a field that the founding created, and the values of its list.

    Args:
        world: The world where the founding record arrived.
        founding: The founding record.
        role: The field's role among the default fields.

    Returns:
        The field and the identifiers of its values, by their Spanish names.
    """
    # The subscriber derives a default field's identifier from the founding record and the
    # field's role, and the founding tests pin that rule (pacha.annotation.subscriber).
    observation_field = ObservationFieldId(
        uuid.uuid5(founding, f"annotation: observation field: {role.value}")
    )
    rows = world.rows("SELECT name, id FROM field_value WHERE field = ?", str(observation_field))
    values = {
        str(json.loads(str(name))["original"]): FieldValueId(uuid.UUID(str(value)))
        for name, value in rows
    }
    return observation_field, values


@dataclass
class ActivityAwareExperts(FakeExperts):
    """Grants of the fake, without the people whom a coordinator set inactive.

    Attributes:
        inactive: The people set inactive, whose grants stay (UC-36).
    """

    inactive: set[PersonId] = field(default_factory=set)

    def active_experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the experts and specialists on hand who are active.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key.

        Returns:
            The people on hand, without the inactive ones.
        """
        on_hand = super().experts_at(organisation, arrival)
        return ExpertsOnHand(
            experts=on_hand.experts - self.inactive,
            specialists=on_hand.specialists - self.inactive,
        )


def queue_as_disagreeing(world: PartitionWorld, rows: Iterable[FieldOfASequenceId]) -> None:
    """Enter each row into the review queue as «answers disagree», since START.

    A field reaches a review batch through the queue, so a doubtful row that a test seeds needs
    its entry.

    Args:
        world: The wired module.
        rows: The doubtful rows.
    """
    with world.own.transaction() as connection:
        for row in rows:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
                " raised_by, field_of_a_sequence) VALUES (?, ?, ?, 1, NULL, ?)",
                (
                    str(uuid.uuid4()),
                    ReviewReason.ANSWERS_DISAGREE.value,
                    START.isoformat(),
                    str(row),
                ),
            )


_NO_SHARES: Final = "UPDATE consensus_rule SET random_check_share = 0, blank_audit_share = 0"


def draw_nothing(world: PartitionWorld) -> None:
    """Give each version of the consensus rule no share to draw, now and later.

    A scenario whose sequences must not be drawn needs it: the operation that signs a version
    refuses a share under 0.01, so the rows of the versions take none.

    Args:
        world: The wired module.
    """
    with world.own.transaction() as connection:
        connection.execute(_NO_SHARES)
        connection.execute(
            "CREATE TRIGGER no_draws AFTER INSERT ON consensus_rule BEGIN"
            f" {_NO_SHARES} WHERE id = new.id; END"
        )
