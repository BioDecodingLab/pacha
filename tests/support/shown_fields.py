"""A sequence that two annotators answered, and a coordinator who shows their answers (UC-52).

The scene founds an organisation, cuts a batch of one sequence that asks a list field and a
count, lets two annotators take it and answer it through the real service, and lands their
records through the real bus (tests/support/consensus.py). A coordinator then exists in the
people view. The two annotators disagree on the list field and agree on the count, so a test
reads which fields «people disagree» picks.
"""

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from typing import Final, Self

from pacha.annotation.domain import ShownField
from pacha.shared_kernel.dtos import AgreementScope
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import KEY, PartitionWorld
from tests.support.consensus import Voter, VoteScene

OPEN_SCOPE: Final = AgreementScope(
    surveys=frozenset(),
    deployments=frozenset(),
    batches=frozenset(),
    people=frozenset(),
    period_start=None,
    period_end=None,
)
"""A scope that names nothing; the fake reads give each test its own sequences for it."""


@dataclass
class ShownScene:
    """The answered sequence and the coordinator who may show its answers.

    Attributes:
        votes: The founded organisation, its batch and the records that arrived.
        coordinator: The coordinator, who holds the roles that the test gave her.
        first: The annotator who answered the first value of the list field.
        second: The annotator who answered the second value, or the first when they agree.
        herself: The coordinator as a person who took the batch, when she has to answer it too.
    """

    votes: VoteScene
    coordinator: PersonId
    first: Voter
    second: Voter
    herself: Voter | None = None

    @classmethod
    def found(
        cls,
        world: PartitionWorld,
        *,
        roles: tuple[Role, ...] = (Role.COORDINATOR,),
        disagree: bool = True,
        answering: bool = False,
    ) -> Self:
        """Found the scene: the two answers have arrived, and the coordinator exists.

        Args:
            world: A fresh world.
            roles: The roles of the coordinator.
            disagree: Whether the two annotators answer different values of the list field.
            answering: Whether the coordinator also took the batch and has not answered yet, as a
                coordinator who still has to answer a sequence does (D-1018).

        Returns:
            The scene, with the scope of the sequence arranged in the fake reads.
        """
        votes = VoteScene.found(world)
        first = votes.first
        second = votes.annotator()
        values = votes.answers.values
        votes.answer(first, values[0])
        votes.answer(second, values[1] if disagree else values[0])
        votes.arrive_written()
        world.reads.agreed[OPEN_SCOPE] = frozenset({votes.answers.sequence})
        if answering:
            herself = votes.annotator()
            world.people.give(herself.person, Role.ANNOTATOR, *roles)
            return cls(votes, herself.person, first, second, herself)
        coordinator = world.people.give(PersonId(uuid.uuid4()), *roles)
        return cls(votes, coordinator, first, second)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.votes.world

    @property
    def her(self) -> Voter:
        """The coordinator as a person who took the batch.

        Raises:
            ValueError: When the scene was founded without an answering coordinator.
        """
        if self.herself is None:
            message = "the scene was founded without a coordinator who answers"
            raise ValueError(message)
        return self.herself

    @property
    def sequence(self) -> SequenceId:
        """The one sequence."""
        return self.votes.answers.sequence

    @property
    def listed(self) -> ObservationFieldId:
        """The observation field of the list, where the annotators disagree."""
        return self.votes.answers.listed

    @property
    def listed_field(self) -> FieldOfASequenceId:
        """The field of the sequence for the list, on the sequence's track."""
        return FieldOfASequenceId(uuid.UUID(str(self.votes.field_row()["id"])))

    @property
    def count_field(self) -> FieldOfASequenceId:
        """The field of the sequence for the count, where the annotators agree."""
        return FieldOfASequenceId(uuid.UUID(str(self.votes.field_row(count=True)["id"])))

    def shown_by(self, field: FieldOfASequenceId) -> set[str]:
        """Read the people who showed the field, from the column of its row.

        Args:
            field: The field of the sequence.

        Returns:
            Their identifiers as text.
        """
        (row,) = self.world.rows(
            "SELECT shown_by FROM field_of_a_sequence WHERE id = ?", str(field)
        )
        return set(json.loads(str(row[0])))

    def written_shown(self) -> list[Record]:
        """List the shown fields that the service wrote to the outbox, in the order written.

        Returns:
            Their records.
        """
        return [
            record
            for batch in self.world.outbox.appended
            for record in batch
            if record.type == ShownField.record_type
        ]

    def shown_rows(self, field: FieldOfASequenceId) -> list[tuple[object, ...]]:
        """Read the shown fields of one field: their person, time and mark of the sequence.

        Args:
            field: The field of the sequence.

        Returns:
            One row for each shown field, in the order of their identifiers.
        """
        return self.world.rows(
            "SELECT person, shown_at, closes_answers FROM shown_field"
            " WHERE field_of_a_sequence = ? ORDER BY id",
            str(field),
        )

    def answer_flags(self, voter: Voter) -> list[tuple[object, ...]]:
        """Read the locked and not-blind marks of each answer of one person, by field.

        Args:
            voter: Whose answers.

        Returns:
            The locked mark and the not-blind mark of each answer, in the order of its field.
        """
        return self.world.rows(
            "SELECT a.locked, a.not_blind FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ? ORDER BY o.field_of_a_sequence",
            str(voter.person),
        )

    def answer_as_herself(self, value: FieldValueId, *, count: str | None = "2") -> None:
        """Let the coordinator answer the sequence through the service, and land her records.

        Args:
            value: The value of the list field that she answers.
            count: The count she gives, or None to leave the count unanswered.

        Raises:
            ValueError: When the scene was founded without an answering coordinator.
        """
        self.votes.answer(self.her, value, count=count)
        self.votes.arrive_written()

    def shown_record(
        self,
        field: FieldOfASequenceId,
        shown_at: dt.datetime,
        *,
        author: PersonId | None = None,
        closes_answers: bool = False,
        sequence: SequenceId | None = None,
    ) -> Record:
        """Make the record of a shown field that another computer wrote, without landing it.

        Args:
            field: The field of the sequence whose answers she showed.
            shown_at: When she showed them.
            author: Who showed them; None gives the scene's coordinator.
            closes_answers: Whether she showed the whole sequence.
            sequence: The sequence that the record names; None gives the scene's sequence.

        Returns:
            The record, which no verdict judges yet.
        """
        person = author or self.coordinator
        shown = ShownField(
            RecordId(new_record_id(shown_at)),
            field,
            sequence or self.sequence,
            person,
            shown_at,
            closes_answers=closes_answers,
        )
        return Record(
            identifier=shown.id,
            type=ShownField.record_type,
            version=1,
            author=person,
            key=KEY,
            time=shown_at,
            superseded_record=None,
            body=shown.body(),
        )
