"""Scenes for the offer of batches: batches with their facts, timed answers, doubts and escalations.

An offer reads what other modules know of each sequence through the fake reads, so every batch
that a scene cuts gets its facts: night media and proposals as the test asks. The answers, the
review queue and the escalations are rows that later tasks write, so the scene seeds them as those
tasks will (D-1056).
"""

import datetime as dt
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.domain import MediumFacts, SequenceFacts
from pacha.annotation.offers import FinalOutcome, GivenAnswer
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldReaders,
    FileState,
    FinalKind,
    ReviewReason,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.answers import insert_row
from tests.support.take import Offer, Scene

SURVEY: Final = SurveyId(uuid.UUID(int=26))
"""The survey of every sequence that a scene describes, the one of proposed_annotation."""

DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=8))
"""The deployment of every sequence that a scene describes, unless a test names others."""

DEPLOYMENT_CODE: Final = "ST07 CAM 009 2030-01-01"
"""The code of that deployment."""

MEDIA_BYTES: Final = 1_000_000
"""The size of each batch's media, unless a test gives another."""

FIRST_DAY: Final = dt.datetime(2030, 1, 1, 9, 0, tzinfo=dt.UTC)
"""When the first sequence of a scene was taken."""

NAMED: Final = FieldValueId(uuid.UUID(int=71))
"""The value that a seeded answer names on a Final list field."""

ANOTHER: Final = FieldValueId(uuid.UUID(int=72))
"""The value that the field takes where her seeded answer does not match it."""


@dataclass(frozen=True)
class FinalSeed:
    """Where one seeded answer on a Final field lies.

    Attributes:
        answer: The answer's identifier.
        sequence: Its sequence.
        field: The observation field.
    """

    answer: str
    sequence: SequenceId
    field: ObservationFieldId


@dataclass
class OfferScene:
    """A scene whose batches the offer can describe.

    Attributes:
        scene: The wired module with the people it made.
    """

    scene: Scene

    def describe(
        self,
        sequences: Iterable[SequenceId],
        *,
        night: bool = False,
        proposals: bool = False,
        deployments: Mapping[DeploymentId, str] | None = None,
    ) -> None:
        """Tell the fake reads the facts of some sequences, one medium each.

        Args:
            sequences: The sequences.
            night: Whether their media were taken at night.
            proposals: Whether the model ran on them, so that they carry a proposal.
            deployments: The deployments that the sequences come from, each with its code, in the
                order that the sequences take them in turn; without it, every sequence comes from
                one deployment.
        """
        stood = deployments or {DEPLOYMENT: DEPLOYMENT_CODE}
        self.scene.world.reads.codes.update(stood)
        turns = list(stood)
        for number, sequence in enumerate(sequences):
            self.scene.world.reads.facts[sequence] = SequenceFacts(
                sequence=sequence,
                survey=SURVEY,
                station=StationId(uuid.UUID(int=7)),
                station_code="ST07",
                deployment=turns[number % len(turns)],
                camera=CameraId(uuid.UUID(int=9)),
                card="ST07_R1",
                card_id=CardId(uuid.UUID(int=10)),
                captured_at=FIRST_DAY + dt.timedelta(days=number),
                media=(MediumFacts(FileState.AVAILABLE, night),),
                withdrawn=False,
                confidence=0.9 if proposals else None,
            )

    def batch(  # pylint: disable=too-many-arguments  # A batch has these parts.
        self,
        *,
        sequences: int = 3,
        night: bool = False,
        proposals: bool = False,
        readers: FieldReaders = FieldReaders.EVERY_MEMBER,
        size: int = MEDIA_BYTES,
    ) -> Offer:
        """Cut an annotation batch on offer and describe its sequences.

        Args:
            sequences: How many sequences it holds.
            night: Whether its media were taken at night.
            proposals: Whether its sequences carry proposals.
            readers: Who may answer the field it asks.
            size: The size of its media, in bytes.

        Returns:
            The batch.
        """
        offer = self.scene.annotation_batch(sequences=sequences, readers=readers)
        self.describe(offer.sequences, night=night, proposals=proposals)
        self.scene.world.media.sizes[offer.batch] = size
        return offer

    def review(
        self, *, doubts: int = 2, readers: FieldReaders = FieldReaders.EVERY_MEMBER
    ) -> Offer:
        """Cut a review batch on offer and describe the sequences of its doubtful fields.

        Args:
            doubts: How many doubtful fields it holds, one per sequence.
            readers: Who may answer the field.

        Returns:
            The batch.
        """
        offer = self.scene.review_batch(doubts=doubts, readers=readers)
        self.describe(offer.sequences)
        self.scene.world.media.sizes[offer.batch] = MEDIA_BYTES
        return offer

    def timed(  # pylint: disable=too-many-arguments  # A timed answer has these parts.
        self,
        person: PersonId,
        *,
        count: int,
        seconds: float,
        proposals: bool,
        fields: int = 1,
    ) -> list[str]:
        """Seed answers of a person on new sequences, each with its time on her screen.

        Args:
            person: Who answered.
            count: How many sequences she answered.
            seconds: How long each sequence stayed on her screen.
            proposals: Whether those sequences carried proposals.
            fields: How many fields she answered on each sequence; the answers given together
                share the sequence's time (D-414).

        Returns:
            The identifier of each answer, in the order of the sequences and fields.
        """
        made = [SequenceId(uuid.uuid4()) for _ in range(count)]
        self.describe(made, proposals=proposals)
        asked = [ObservationFieldId(uuid.uuid4()) for _ in range(fields)]
        for observation_field in asked:
            self.scene.world.give_field(observation_field, FieldReaders.EVERY_MEMBER)
        micros = round(seconds * 1_000_000)
        seeded = []
        for sequence in made:
            for observation_field in asked:
                answer = self.scene.seed_answer(person, sequence, observation_field)
                seeded.append(answer)
                with self.scene.world.own.transaction() as connection:
                    connection.execute(
                        "UPDATE answer SET time_taken = ? WHERE id = ?", (micros, answer)
                    )
        return seeded

    def final_answer(
        self,
        person: PersonId,
        given: GivenAnswer,
        outcome: FinalOutcome,
        *,
        night: bool = False,
        sequence: SequenceId | None = None,
    ) -> FinalSeed:
        """Seed her answer on a new field that became Final, as the rule leaves it.

        Args:
            person: Who answered.
            given: What her answer says.
            outcome: What the field took; its ranks, if any, are those of a species field.
            night: Whether the medium of a new sequence was taken at night.
            sequence: The sequence of an earlier answer, for a second field of it; None seeds a
                new sequence.

        Returns:
            Where the answer lies.
        """
        if sequence is None:
            sequence = SequenceId(uuid.uuid4())
            self.describe([sequence], night=night)
        asked = ObservationFieldId(uuid.uuid4())
        self.scene.world.give_field(asked, FieldReaders.EVERY_MEMBER)
        row = self._field_row(sequence, asked)
        answer = self.scene.seed_answer(person, sequence, asked)
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final', final_kind = ?, final_number = ?"
                " WHERE id = ?",
                (outcome.kind.value, outcome.number, row),
            )
            connection.executemany(
                "INSERT INTO field_of_a_sequence_final_values (field_of_a_sequence, field_value)"
                " VALUES (?, ?)",
                [(row, str(value)) for value in outcome.values],
            )
            connection.executemany(
                "INSERT INTO field_of_a_sequence_final_ranks (field_of_a_sequence, rank, taxon,"
                " field_value) VALUES (?, ?, ?, NULL)",
                [
                    (row, each.rank.value, each.taxon)
                    for each in (outcome.taxa.ranks if outcome.taxa else ())
                ],
            )
            connection.execute(
                "UPDATE answer SET answer_kind = ? WHERE id = ?", (given.kind.value, answer)
            )
            connection.execute(
                "UPDATE observation SET number_value = ? WHERE id = ?", (given.number, answer)
            )
            connection.executemany(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                [(answer, str(value)) for value in given.values],
            )
        return FinalSeed(answer, sequence, asked)

    def judged(self, person: PersonId, *, count: int, night: bool, matched: int) -> None:
        """Seed her answers on Final list fields, of which the first ones match the field.

        Args:
            person: Who answered.
            count: How many answers on fields that are Final.
            night: Whether their sequences were taken at night.
            matched: How many of them name the value that the field took.
        """
        for number in range(count):
            self.final_answer(
                person,
                GivenAnswer(AnswerKind.VALUE, frozenset({NAMED})),
                FinalOutcome(FinalKind.VALUE, frozenset({NAMED if number < matched else ANOTHER})),
                night=night,
            )

    def give_values(
        self,
        observation_field: ObservationFieldId,
        values: Mapping[FieldValueId, str],
        *,
        added_at: str = "2030-01-01T09:00:00.000000+00:00",
    ) -> None:
        """Seed values of a field's list, with the moment they joined the list.

        Args:
            observation_field: The field.
            values: Each value with its name.
            added_at: When they joined the list, in the form that the file keeps.
        """
        with self.scene.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO field_value (id, name, shown_first, added_at, retired, field,"
                " position) VALUES (?, ?, 0, ?, 0, ?, 0)",
                [
                    (str(value), f'{{"es": "{name}"}}', added_at, str(observation_field))
                    for value, name in values.items()
                ],
            )

    def give_species(
        self,
        observation_field: ObservationFieldId,
        species: Mapping[FieldValueId, tuple[str, TaxonRank]],
        *,
        family: str,
    ) -> None:
        """Seed the species list of a species field, each value with its scientific name and rank.

        Args:
            observation_field: The field, which becomes a species field.
            species: Each value with its scientific name and its own rank.
            family: The family that every value belongs to.
        """
        self.give_values(observation_field, {v: name for v, (name, _) in species.items()})
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = 'species' WHERE id = ?",
                (str(observation_field),),
            )
            connection.executemany(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, ?, 0, 0)",
                [(str(v), name, rank.value) for v, (name, rank) in species.items()],
            )
            connection.executemany(
                "INSERT INTO species_taxonomic_group (species, rank, taxonomic_group)"
                " VALUES (?, 'family', ?)",
                [(str(v), family) for v in species],
            )

    def take(self, person: PersonId, offer: Offer) -> Record:
        """Take the batch for a person, and land the take as counted in the cloud store.

        Args:
            person: Who takes it.
            offer: The batch.

        Returns:
            The take's record.
        """
        world = self.scene.world
        landed = {item.record.identifier for item in world.history.arrivals.values()}
        world.arrive(*(r for r in self.scene.written() if r.identifier not in landed))
        world.service.take_batch(person, offer.batch)
        (taken,) = world.outbox.appended[-1]
        world.arrive(taken)
        return taken

    def queue_as_sensitive(
        self, sequence: SequenceId, observation_field: ObservationFieldId
    ) -> None:
        """Send one field of a sequence to the experts with the reason «Especie sensible».

        Args:
            sequence: The sequence.
            observation_field: The species field.
        """
        self.queue(sequence, observation_field, ReviewReason.SENSITIVE_SPECIES, waiting=True)

    def queue(
        self,
        sequence: SequenceId,
        observation_field: ObservationFieldId,
        reason: ReviewReason,
        *,
        waiting: bool,
    ) -> None:
        """Seed an entry of the experts' review queue on one field of a sequence.

        An entry waits until a review batch that holds its field gets the expert answers that its
        reason needs (ReviewQueueEntry.waiting, D-343).

        Args:
            sequence: The sequence.
            observation_field: The field.
            reason: Why the field went to the experts.
            waiting: Whether the entry still waits for an expert.
        """
        self._enter_queue(self._field_row(sequence, observation_field), reason, waiting=waiting)

    def flag_another_animal(
        self, sequence: SequenceId, observation_field: ObservationFieldId
    ) -> None:
        """Seed the row of one more animal of a field, whose flag waits for an expert.

        Args:
            sequence: The sequence.
            observation_field: The field, which the review batch holds with another animal's row.
        """
        row = insert_row(self.scene.world, sequence, observation_field, TrackId(uuid.uuid4()))
        self._enter_queue(str(row), ReviewReason.FLAG, waiting=True)

    def _enter_queue(self, row: str, reason: ReviewReason, *, waiting: bool) -> None:
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence) VALUES (?, ?, '2030-01-07T09:30:00.000000+00:00', ?,"
                " NULL, ?)",
                (str(uuid.uuid4()), reason.value, int(waiting), row),
            )

    def escalate_to_nobody(
        self, expert: PersonId, sequence: SequenceId, observation_field: ObservationFieldId
    ) -> None:
        """Seed an expert's escalation of a field to nobody, which marks it for the coordinators.

        Args:
            expert: The expert who escalated it.
            sequence: The sequence.
            observation_field: The field.
        """
        row = self._field_row(sequence, observation_field)
        self._seed_escalation(expert, expert, row)
        self._mark(row, needs_another_expert=True)

    def escalate_to(
        self,
        expert: PersonId,
        holder: PersonId,
        sequence: SequenceId,
        observation_field: ObservationFieldId,
    ) -> None:
        """Seed an expert's escalation of a field to another expert, who then works it.

        The field gets no mark for the coordinators, because the expert named may answer it
        (UC-19 main.1, D-941).

        Args:
            expert: The expert who escalated it.
            holder: The expert she named.
            sequence: The sequence.
            observation_field: The field.
        """
        self._seed_escalation(expert, holder, self._field_row(sequence, observation_field))

    def answer_escalated(
        self, expert: PersonId, sequence: SequenceId, observation_field: ObservationFieldId
    ) -> None:
        """Seed another expert's answer on a field escalated to nobody, which clears its mark.

        The field stays Open, as it does when its consensus rule needs one more answer.

        Args:
            expert: The expert who answered.
            sequence: The sequence.
            observation_field: The field.
        """
        self.scene.seed_answer(expert, sequence, observation_field)
        self._mark(self._field_row(sequence, observation_field), needs_another_expert=False)

    def hold_track_row(
        self,
        offer: Offer,
        sequence: SequenceId,
        observation_field: ObservationFieldId,
        *,
        answers_still_needed: int,
    ) -> None:
        """Seed the row of one animal's track in a doubtful field that the review batch holds.

        A field answered per animal has one row per track, each with its own count of answers
        still needed. The new row joins the batch for the period of the field's first row.

        Args:
            offer: The review batch.
            sequence: The sequence.
            observation_field: The field.
            answers_still_needed: How many answers the animal's row still needs.
        """
        first = self._field_row(sequence, observation_field)
        row = str(uuid.uuid4())
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, refused, arrived_at, sequence, shown_by, field, track)"
                " VALUES (?, 'Open', 0.0, ?, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
                (
                    row,
                    answers_still_needed,
                    SEEDED_ARRIVAL,
                    str(sequence),
                    str(observation_field),
                    str(uuid.uuid4()),
                ),
            )
            connection.execute(
                "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
                " SELECT ?, period, 1, review_batch, ? FROM held_field"
                " WHERE review_batch = ? AND field_of_a_sequence = ?",
                (str(uuid.uuid4()), row, str(offer.batch), first),
            )

    def _seed_escalation(self, expert: PersonId, holder: PersonId, row: str) -> None:
        # The escalation is an assignment that the expert issues to its holder (A8, A25, A94).
        escalation = str(uuid.uuid4())
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind,"
                " last_answer_at, completed_at, state, holder, assigned_by) VALUES (?,"
                " '2030-01-07T09:30:00.000000+00:00', NULL, NULL, 'escalation', NULL, NULL,"
                " 'Issued', ?, ?)",
                (escalation, str(holder), str(expert)),
            )
            connection.execute("INSERT INTO escalation (id, arrived) VALUES (?, 1)", (escalation,))
            connection.execute(
                "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
                " VALUES (?, ?)",
                (escalation, row),
            )

    def _mark(self, row: str, *, needs_another_expert: bool) -> None:
        # The mark puts the field on the coordinators' list «necesita otro experto o un
        # especialista» (D-941).
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET needs_another_expert = ? WHERE id = ?",
                (int(needs_another_expert), row),
            )

    def _field_row(self, sequence: SequenceId, observation_field: ObservationFieldId) -> str:
        # A doubt names the row without a track, as the subscriber of held fields finds it.
        statement = (
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
            " ORDER BY track IS NOT NULL, id"
        )
        found = self.scene.world.rows(statement, str(sequence), str(observation_field))
        if not found:
            self.scene.world.give_field_of_a_sequence(sequence, observation_field)
            found = self.scene.world.rows(statement, str(sequence), str(observation_field))
        return str(found[0][0])

    def expert(self, name: str) -> PersonId:
        """Make an active person who holds the expert role.

        Args:
            name: The name a test calls her by.

        Returns:
            Her identifier.
        """
        return self.scene.person(name, Role.EXPERT)
