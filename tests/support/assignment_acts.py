"""An annotator's assignment that a coordinator cancels, reassigns or whose answers she discards.

The scene cuts a batch through the commands of UC-06, lets an annotator take it and answer its two
fields through the commands of UC-01 and UC-02, and lands each act's records as one file that
reaches the module, as the exchange lands another computer's file (D-370). Only what no operation
writes yet is seeded.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Self

from pacha.shared_kernel.enumerations import AssignmentState, HandBackReason, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    ObservationFieldId,
    PersonId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import record_seeded_fields
from tests.support.batch_acts import REASON, ActScene

DISCARD_REASON: Final = "she counted from the wrong photos"
"""The coordinator's reason in the scenes of UC-07 V2 and V5."""


@dataclass
class AssignmentActScene:
    """A coordinator, an annotator who answered the batch's two fields, and the records landed.

    Attributes:
        act: The scene that cut the batch, took it and landed its records.
        holder: The annotator.
        assignment: Her assignment.
        listed: The batch's list field, which she answered.
        number: The batch's number field, which she answered.
    """

    act: ActScene
    holder: PersonId
    assignment: AssignmentId
    listed: ObservationFieldId
    number: ObservationFieldId

    @classmethod
    def open(  # pylint: disable=too-many-arguments  # Each flag names one case of UC-07.
        cls,
        world: PartitionWorld,
        *,
        complete: bool = False,
        together: bool = True,
        sequences: int = 1,
        answered: bool = True,
    ) -> Self:
        """Cut a batch, let an annotator take it and answer, and land every record.

        Args:
            world: A fresh world.
            complete: Whether she ends her batch, which makes her assignment Complete.
            together: Whether each act lands as one file; false lands each record on its own
                minute, as a replay of the records lands them.
            sequences: How many sequences the batch holds. She answers the first through the
                commands and the scene seeds her answers to the others.
            answered: Whether she answers at all; false leaves her assignment Issued.

        Returns:
            The scene, with her assignment Issued, Being worked or Complete.
        """
        act = ActScene.taken(world, sequences=sequences, together=together)
        assert act.answers is not None
        scene = cls(
            act, act.answers.holder, act.answers.assignment, act.answers.listed, act.answers.number
        )
        if answered:
            act.answer()
            scene.answer_the_other_sequences()
        if complete:
            world.service.end_batch(scene.holder, scene.assignment)
            act.land()
        return scene

    def answer_the_other_sequences(self) -> None:
        """Seed her answer to each field of every sequence after the first, as task A6 will write.

        The take answers only the first sequence, and the commands that record the others wait for
        the tasks of UC-02, so a discard that must reach every sequence needs these rows.
        """
        for sequence in self.act.offer.sequences[1:]:
            for field in (self.listed, self.number):
                self.act.scene.seed_answer(self.holder, sequence, field, assignment=self.assignment)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.act.world

    @property
    def coordinator(self) -> PersonId:
        """The coordinator who acts."""
        return self.act.coordinator

    def cancel(self, *fields: ObservationFieldId, reason: str = REASON) -> None:
        """Let the coordinator cancel her assignment and discard the answers on some fields.

        Args:
            *fields: The fields whose answers she discards; none keeps every answer.
            reason: Her reason.
        """
        self.world.service.cancel_assignment(self.coordinator, self.assignment, reason, set(fields))

    def discard(self, *fields: ObservationFieldId, reason: str = DISCARD_REASON) -> None:
        """Let the coordinator discard the answers of her Complete assignment on some fields.

        Args:
            *fields: The fields whose answers she discards.
            reason: Her reason.
        """
        self.world.service.discard_assignment_answers(
            self.coordinator, self.assignment, reason, set(fields)
        )

    def reassign(
        self, new_holder: PersonId, *fields: ObservationFieldId, reason: str = REASON
    ) -> None:
        """Let the coordinator replace the annotator with another person.

        Args:
            new_holder: The person named in her place.
            *fields: The fields whose answers she discards; none keeps every answer.
            reason: Her reason.
        """
        self.world.service.reassign_assignment(
            self.coordinator, self.assignment, new_holder, reason, set(fields)
        )

    def annotator(self, name: str) -> PersonId:
        """Make an active annotator of this world, as the person whom a coordinator names.

        Args:
            name: The name a test calls her by.

        Returns:
            Her identifier.
        """
        return self.act.scene.person(name, Role.ANNOTATOR)

    def hand_back(self) -> None:
        """Let the annotator hand her assignment back, as her own computer does."""
        self.world.service.hand_back_assignment(
            self.holder, self.assignment, HandBackReason.NO_TIME, None
        )

    def elsewhere(self, act: Callable[[], None]) -> list[Record]:
        """Run an act whose records stay off this computer, as if another computer wrote them.

        Args:
            act: The act.

        Returns:
            Its records, which the test lands when it chooses.
        """
        with self.world.outbox.held() as records:
            act()
        return list(records)  # pylint: disable=not-an-iterable  # held() yields a list.

    def receive(self, records: Sequence[Record], order: Sequence[int]) -> None:
        """Stamp records one minute apart after the last arrival, then land them in another order.

        The scene never reads the clock here, so the stamps follow the last record that landed.
        A record that lands before the checkpoint makes the subscriber clear its derived rows and
        replay every arrived record, as a file that comes late does (D-597, D-1091). The records
        of the seeded fields therefore land first.

        Args:
            records: The records, in the order of their stamps.
            order: Their positions in the order this computer receives them.
        """
        record_seeded_fields(self.world)
        self.world.receive(records, order)

    def state(self) -> AssignmentState:
        """Read the state that the file derives for her assignment."""
        rows = self.world.rows("SELECT state FROM assignment WHERE id = ?", str(self.assignment))
        return AssignmentState(str(rows[0][0]))

    def counted(self) -> dict[ObservationFieldId, bool]:
        """Read whether her answer on each field counts.

        Returns:
            One entry for each field that she answered.
        """
        rows = self.world.rows(
            "SELECT f.field, a.counted FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE a.assignment = ?",
            str(self.assignment),
        )
        return {ObservationFieldId(uuid.UUID(str(row[0]))): bool(row[1]) for row in rows}

    def answers_on(self, field: ObservationFieldId) -> list[str]:
        """Read the identifiers of her answers on a field."""
        rows = self.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.assignment = ? AND f.field = ? ORDER BY a.id",
            str(self.assignment),
            str(field),
        )
        return [str(row[0]) for row in rows]

    def second_annotator(self) -> Self:
        """Let a second annotator take the same batch and answer the same two fields.

        Returns:
            A scene of the second annotator's assignment, over the same world.
        """
        other = self.act.scene.person("second annotator", Role.ANNOTATOR)
        self.world.service.take_batch(other, self.act.offer.batch)
        assignment = AssignmentId(self.act.scene.written()[-1].identifier)
        answers = self.act.answers
        assert answers is not None
        self.act.land()
        self.world.service.record_sequence_answers(
            other, assignment, answers.sequence, answers.answer()
        )
        self.act.land()
        return type(self)(self.act, other, assignment, self.listed, self.number)
