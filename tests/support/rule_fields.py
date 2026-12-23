"""A founded organisation whose people answer its fields and hold its batches, in the real file.

The preview and the warning of the rule page judge the fields that the file holds (UC-37 main.2,
E4). This scene seeds annotators' arrived answers as the answer tasks write them, judges each
field under the version in force, and cuts and takes batches through the coordinator's and the
annotator's commands, so a field of a held batch can leave Final under new values.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.enumerations import FieldState, ReviewReason, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    SequenceId,
)
from tests.support.annotation import PartitionWorld
from tests.support.assign_queries import seed_vote
from tests.support.offer_scene import OfferScene
from tests.support.rule_contract import RuleScene
from tests.support.take import Offer, Scene


@dataclass(frozen=True)
class HeldBatch:
    """A batch that people took, with each person's assignment.

    Attributes:
        offer: The batch as its coordinator cut it.
        code: The batch's code.
        assignments: Each holder's assignment.
    """

    offer: Offer
    code: str
    assignments: dict[PersonId, AssignmentId]


@dataclass
class AnsweredFields:
    """A founded organisation whose annotators answer the fields of its sequences.

    Attributes:
        rule: The founded organisation, with version 1 in force.
        people: The people the scene makes.
    """

    rule: RuleScene
    people: Scene

    @classmethod
    def found(cls, world: PartitionWorld) -> Self:
        """Found the organisation in a fresh world.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        return cls(RuleScene.found(world), Scene(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.rule.world

    def annotators(self, count: int) -> list[PersonId]:
        """Make active annotators.

        Args:
            count: How many.

        Returns:
            Their identifiers.
        """
        return [
            self.people.person(f"annotator {uuid.uuid4()}", Role.ANNOTATOR) for _ in range(count)
        ]

    def experts(self, count: int) -> list[PersonId]:
        """Make active experts.

        Args:
            count: How many.

        Returns:
            Their identifiers.
        """
        return [self.people.person(f"expert {uuid.uuid4()}", Role.EXPERT) for _ in range(count)]

    def answered(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # An answer has these parts.
        self,
        voters: int | Iterable[PersonId],
        *,
        sequence: SequenceId | None = None,
        value: FieldValueId | None = None,
        role: FieldRole = FieldRole.SPECIES,
        batch: HeldBatch | None = None,
        author: Role = Role.ANNOTATOR,
    ) -> SequenceId:
        """Seed agreeing people's arrived answers on one field and judge it.

        Args:
            voters: How many new annotators answer, or the people who answer.
            sequence: The sequence; a new one by default.
            value: The value they give; the scene's species by default.
            role: The default field they answer.
            batch: The batch they answer through, which each of them holds.
            author: The role that each answer carries.

        Returns:
            The sequence.
        """
        sequence = SequenceId(uuid.uuid4()) if sequence is None else sequence
        people = self.annotators(voters) if isinstance(voters, int) else list(voters)
        field = self.rule.field(role)
        for person in people:
            answer = seed_vote(
                self.people,
                person,
                sequence,
                field,
                FieldValueId(self.rule.species) if value is None else value,
                assignment=None if batch is None else batch.assignments[person],
                role=author,
            )
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE observation SET arrived_at = ? WHERE id = ?",
                    (to_column(self.world.clock.now()), answer),
                )
        with self.world.own.transaction() as connection:
            FieldStates(connection).derive(self.row(sequence, role))
        return sequence

    def held_batch(
        self,
        sequences: int,
        holders: Iterable[PersonId],
        asked: Iterable[FieldRole] = (FieldRole.SPECIES,),
    ) -> HeldBatch:
        """Cut a batch that asks default fields of its sequences, and let each holder take it.

        Args:
            sequences: How many sequences it holds.
            holders: The annotators who take it.
            asked: The default fields that it asks; the species alone by default.

        Returns:
            The batch.
        """
        offer = self.people.annotation_batch(
            sequences=sequences, founded=tuple(self.rule.field(role) for role in asked)
        )
        return self._taken(offer, holders)

    def held_review(
        self, sequences: Iterable[SequenceId], holders: Iterable[PersonId]
    ) -> HeldBatch:
        """Cut a review batch over the species field of answered sequences, and let each take it.

        Args:
            sequences: The sequences whose species field it holds, each answered already.
            holders: The experts who take it.

        Returns:
            The batch.
        """
        field = self.rule.field(FieldRole.SPECIES)
        offer = self.people.review_batch_over(
            tuple((sequence, field) for sequence in sequences), ReviewReason.ANSWERS_DISAGREE
        )
        return self._taken(offer, holders)

    def _taken(self, offer: Offer, holders: Iterable[PersonId]) -> HeldBatch:
        offers = OfferScene(self.people)
        assignments = {
            person: AssignmentId(offers.take(person, offer).identifier) for person in holders
        }
        ((code,),) = self.world.rows("SELECT code FROM batch WHERE id = ?", str(offer.batch))
        return HeldBatch(offer, str(code), assignments)

    def row(self, sequence: SequenceId, role: FieldRole = FieldRole.SPECIES) -> FieldOfASequenceId:
        """Give the row of one default field of a sequence.

        Args:
            sequence: The sequence.
            role: The default field.

        Returns:
            The field of the sequence.
        """
        ((row,),) = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(sequence),
            str(self.rule.field(role)),
        )
        return FieldOfASequenceId(uuid.UUID(str(row)))

    def state(self, sequence: SequenceId) -> FieldState:
        """Read the state that the file holds for a sequence's species field.

        Args:
            sequence: The sequence.

        Returns:
            The stored state.
        """
        ((state,),) = self.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self.row(sequence))
        )
        return FieldState(str(state))
