"""Two animals of one sequence, which annotators answer and an expert reviews.

Every act runs on PACHA's own operations and lands its records, so the consensus rule judges the
fields and fills the review queue itself, as on every computer that receives the records (D-1091).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.domain import Audit, AuditDisagreement
from pacha.annotation.doubt_reads import DoubtRows, RowInReview
from pacha.shared_kernel.dtos import (
    Answer,
    Doubt,
)
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AnswerKind,
    AssignmentKind,
    AuditModel,
    FieldKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, make_record, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.consensus import (
    FakeExperts,
    FoundedBatch,
    Voter,
    take_batch,
)
from tests.support.review_cut import SCOPE, request_for_every_doubt
from tests.support.take import Offer, Scene


@dataclass(frozen=True)
class AnimalsUnderReview:  # pylint: disable=too-many-public-methods  # One for each act.
    """Two animals of one sequence, which annotators answer and an expert reviews.

    Attributes:
        batch: The annotation batch, over the first animal.
        second: The same batch, over the second animal.
        annotators: Two annotators who hold the annotation batch.
        her: The expert, who is an annotator too and holds the annotation batch.
    """

    batch: FoundedBatch
    second: FoundedBatch
    annotators: tuple[Voter, Voter]
    her: Voter

    @classmethod
    @contextmanager
    def open(cls, folder: Path, *, experts: FakeExperts | None = None) -> Iterator[Self]:
        """Found the scene in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.
            experts: The grants that the people view gives, or None to waive no expert.

        Yields:
            The scene, whose three people hold the annotation batch and answered nothing.
        """
        with PartitionWorld.open(folder, experts=experts) as world:
            batch = FoundedBatch.found(world)
            give_facts(world, [batch.sequence])
            first, second = batch.with_more_animals(1)
            her = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR, Role.EXPERT)
            voters = batch.take(), batch.take(), take_batch(world, batch.offer, her)
            batch.arrive_waiting()
            yield cls(first, second, voters[:2], voters[2])

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.batch.world

    def annotate(self, animal: FoundedBatch, kind: str, *voters: Voter) -> None:
        """Let annotators give an animal the same observation type, and land their acts."""
        for voter in voters:
            animal.answer(voter, kind, "Camina")
        self.batch.arrive_waiting()

    def flag(self, animal: FoundedBatch, annotator: Voter) -> None:
        """Let an annotator flag the observation type of an animal, and land her act."""
        animal.flag(annotator, "Camina")
        self.batch.arrive_waiting()

    def doubt_in_an_analysis(self, animal: FoundedBatch, expert: PersonId | None = None) -> None:
        """Let an expert, a new one when None, doubt an animal's type, and land it (UC-21 V16)."""
        doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
        self.world.service.doubt_field(expert or self.another_expert(), animal.kind_row, doubt)
        self.batch.arrive_waiting()

    def audit(self, animal: FoundedBatch, preferred: str) -> None:
        """Land an audit whose model prefers another type for an animal (UC-47 V3.2)."""
        self.world.arrive(self.audit_record(animal, preferred))

    def audit_record(self, animal: FoundedBatch, preferred: str) -> Record:
        """Make the record of that audit, without landing it."""
        ((organisation, rule),) = self.world.rows("SELECT organisation, id FROM consensus_rule")
        disagreement = AuditDisagreement(
            found_by=AuditModel.MACE,
            confidence=0.8,
            field_of_a_sequence=animal.kind_row,
            preferred_value=self.batch.kinds[1][preferred],
        )
        return make_record(
            self.world.clock,
            record_type=Audit.record_type,
            version=1,
            author=PersonId(uuid.uuid4()),
            key=self.world.key,
            body=Audit(
                id=RecordId(uuid.uuid4()),
                organisation=OrganisationId(uuid.UUID(str(organisation))),
                made_at=self.world.clock.now(),
                ran_under=RecordId(uuid.UUID(str(rule))),
                disagreements=(disagreement,),
            ).body(),
        )

    def make_species(self, *, sensitive: str, plain: str) -> None:
        """Make the observation type the species field, with two of its values as species.

        Args:
            sensitive: The Spanish name of the value that the rule marks sensitive (D-696).
            plain: The Spanish name of a value that it does not mark.
        """
        field, values = self.batch.kinds
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(field)),
            )
            connection.executemany(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, ?, 'species', ?, 0)",
                [
                    (str(values[sensitive]), "Tapirus inventus", 1),
                    (str(values[plain]), "Odocoileus inventus", 0),
                ],
            )

    def dispute_a_sensitive_species(self) -> Offer:
        """Send the first animal to the experts, and cut its review batch (D-944).

        Two annotators name a sensitive species and two others name another species, so one
        expert's agreement leaves the animal Open.

        Returns:
            The review batch.
        """
        self.make_species(sensitive="Animal", plain="Persona")
        dissenting = self.batch.take(), self.batch.take()
        self.batch.arrive_waiting()
        self.annotate(self.batch, "Animal", *self.annotators)
        self.annotate(self.batch, "Persona", *dissenting)
        return self.cut(ReviewReason.SENSITIVE_SPECIES)

    def cut(self, reason: ReviewReason = ReviewReason.FLAG) -> Offer:
        """Cut the review batch over the observation type of the sequence, and land it."""
        offer = Scene(self.world).review_batch_over(
            ((self.batch.sequence, self.batch.kinds[0]),), reason
        )
        self.batch.arrive_waiting()
        return offer

    def another_expert(self) -> PersonId:
        """Make one more expert, who has answered nothing."""
        return self.world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)

    def take(self, review: Offer, person: PersonId | None = None) -> Voter:
        """Let an expert take the review batch, the scene's own when None, and land her take."""
        taken = take_batch(self.world, review, person or self.her.person)
        self.batch.arrive_waiting()
        return taken

    def review(
        self, animal: FoundedBatch, person: PersonId | None = None, kind: str = "Animal"
    ) -> None:
        """Let an expert, the scene's own when None, answer the observation type of an animal."""
        self.write_review(animal, person or self.her.person, kind)
        self.batch.arrive_waiting()

    def write_review(self, animal: FoundedBatch, person: PersonId, kind: str) -> None:
        """Let an expert answer the observation type of an animal, without landing her answer."""
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(self.batch.kinds[1][kind]),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        self.world.service.record_answer(person, animal.kind_row, answer)

    def needs_offered_to(self, person: PersonId) -> list[int]:
        """Give the answers that each doubtful field on offer to an expert still needs."""
        offers = self.world.service.list_offered_review_batches(person, local_media_only=False)
        return [need.answers_still_needed for each in offers for need in each.doubtful_fields]

    def needs_to_distribute(self, review: Offer, coordinator: PersonId) -> list[int]:
        """Give the answers that the review batch still needs, once if a coordinator sees it."""
        listed = self.world.service.list_batches_to_distribute(coordinator)
        return [each.answers_needed for each in listed if each.batch == review.batch]

    def rows_held(
        self, review: Offer, discarded: frozenset[ObservationId] = frozenset()
    ) -> tuple[RowInReview, ...]:
        """Read the rows that count in the review batch, once some answers are discarded."""
        connection = self.world.own.connection
        without = FieldStates(connection).without(discarded)
        return DoubtRows(connection).held_by(review.batch, without)

    def asking(self, rows: tuple[RowInReview, ...]) -> set[str]:
        """Name the animals that ask an expert for an answer, by the rows that count."""
        asking = {each.identifier for each in rows if each.waits_in_queue or not each.is_final}
        named = {"first": self.batch, "second": self.second}
        return {name for name, animal in named.items() if animal.kind_row in asking}

    def answers_of(self, expert: Voter) -> frozenset[ObservationId]:
        """Give the answers of an expert in the review batch that she took."""
        found = self.world.rows(
            "SELECT id FROM answer WHERE assignment = ?", str(expert.assignment)
        )
        return frozenset(ObservationId(uuid.UUID(str(answer))) for (answer,) in found)

    def discard(self, expert: Voter) -> None:
        """Let an expert end her batch and a coordinator discard her answers, and land both acts."""
        coordinator = self.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        service = self.world.service
        service.end_batch(expert.person, expert.assignment)
        service.discard_assignment_answers(
            coordinator, expert.assignment, "she mistook the species", {self.batch.kinds[0]}
        )
        self.batch.arrive_waiting()

    def shown(self) -> list[FieldOfASequenceId]:
        """Give the rows of the next doubtful field that PACHA shows her."""
        found = self.world.service.get_next_doubtful_field(
            self.her.person, None, local_media_only=False
        )
        return [] if found is None else [each.field for each in found.fields]

    def waiting(self) -> set[ReviewReason]:
        """Give the reasons for which the first animal waits for an expert (UC-52 V2)."""
        return {
            entry.reason
            for entry in ConsultRows(self.world.own.connection).waiting_queue()
            if entry.row == self.batch.kind_row
        }

    def reasons_of_batch(self, review: Offer) -> list[ReviewReason]:
        """Give the reason that the list of created batches shows for each field of a batch."""
        coordinator = self.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        ((lock,),) = self.world.rows(
            "SELECT partition_lock FROM batch WHERE id = ?", str(review.batch)
        )
        created = self.world.service.list_created_batches(
            coordinator, PartitionLockId(uuid.UUID(str(lock)))
        )
        return [each.reason for summary in created for each in summary.doubtful_fields]

    def on_the_coordinators_list(self) -> bool:
        """Tell whether the first animal needs another expert or a specialist (D-941)."""
        ((listed,),) = self.world.rows(
            "SELECT needs_another_expert FROM field_of_a_sequence WHERE id = ?",
            str(self.batch.kind_row),
        )
        return bool(listed)

    def proposed_again(self, held: Offer, reason: ReviewReason) -> bool:
        """Cancel a review batch, and tell whether the next partition proposes its field.

        Args:
            held: The batch that holds the field.
            reason: The one reason for which the partition takes a field.
        """
        coordinator = self.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        service = self.world.service
        service.cancel_batch(coordinator, held.batch, "too few experts", AnswerDisposition.KEEP)
        self.batch.arrive_waiting()
        self.world.cover(SCOPE, self.batch.sequence)
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        service.lock_partition(coordinator, lock, SCOPE)
        request = request_for_every_doubt().model_copy(
            update={"doubt_reasons": frozenset({reason})}
        )
        proposal = service.get_partition_proposal(coordinator, lock, request)
        doubts = {
            (each.sequence, each.field) for b in proposal.batches for each in b.doubtful_fields
        }
        return (self.batch.sequence, self.batch.kinds[0]) in doubts

    def sequences_left(self) -> int:
        """Give the sequences that her open review assignment still has for her."""
        held = self.world.service.get_open_assignment(self.her.person, AssignmentKind.REVIEW)
        assert held is not None
        assert held.sequences_left is not None
        return held.sequences_left
