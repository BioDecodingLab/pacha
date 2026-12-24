"""A sequence with one observation field and the people who talk about it (UC-45).

The scene seeds what no operation of its task writes yet: the sequence's field, its people, the
answer of an annotator who flagged the field and the doubt that her flag wrote. Everything the
conversation itself writes goes through the real operations, the outbox, the bus and the
subscriber, so the rows come from the records (D-1056).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import MediaReference, MessageDraft
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.consult_scene import DEPLOYMENT, describe
from tests.support.take import Scene

_FLAG_TIME = "2030-01-07T09:30:00.000000+00:00"
STATION_CODE = "INV01"


@dataclass
class ConversationScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """One sequence with one field, a coordinator, an expert, an annotator and a medium.

    Attributes:
        scene: The scene that made the people and seeds answers.
        world: The wired module.
        sequence: The sequence.
        field: The observation field that its one field of a sequence answers.
        row: The field of the sequence.
        medium: The one medium of the sequence.
        coordinator: A coordinator who holds no other role.
        expert: An expert.
        annotator: An annotator.
    """

    scene: Scene
    world: PartitionWorld
    sequence: SequenceId
    field: ObservationFieldId
    row: FieldOfASequenceId
    medium: MediaId
    coordinator: PersonId
    expert: PersonId
    annotator: PersonId

    @classmethod
    def open(
        cls, world: PartitionWorld, *, readers: FieldReaders = FieldReaders.EVERY_MEMBER
    ) -> Self:
        """Seed the sequence's field, its medium and the three people.

        Args:
            world: A fresh world.
            readers: Who may read and answer the observation field.

        Returns:
            The scene.
        """
        sequence = SequenceId(uuid.uuid4())
        field = ObservationFieldId(uuid.uuid4())
        medium = MediaId(uuid.uuid4())
        world.give_field(field, readers)
        world.give_field_of_a_sequence(sequence, field)
        world.media.orders[sequence] = (medium,)
        world.consult.descriptions[sequence] = describe(sequence, 1)
        world.reads.stations[DEPLOYMENT] = STATION_CODE
        scene = Scene(world)
        row = world.rows("SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence))[0][
            0
        ]
        return cls(
            scene=scene,
            world=world,
            sequence=sequence,
            field=field,
            row=FieldOfASequenceId(uuid.UUID(str(row))),
            medium=medium,
            coordinator=scene.person("coordinator", Role.COORDINATOR),
            expert=scene.person("expert", Role.EXPERT),
            annotator=scene.person("annotator", Role.ANNOTATOR),
        )

    def draft(
        self,
        text: str = "the trunk in photo 2 is a tapir's",
        *,
        addressed_to: PersonId | None = None,
        reply_to: MessageId | None = None,
        moment: dt.timedelta | None = None,
        cites_medium: bool = False,
    ) -> MessageDraft:
        """Make the draft of a message about the scene's field.

        Args:
            text: Her words.
            addressed_to: The person the message is for, or None.
            reply_to: The message it answers, or None.
            moment: The moment of a clip that it cites; it cites the scene's medium at once.
            cites_medium: Whether it cites the scene's medium with no moment.

        Returns:
            The draft.
        """
        cited = moment is not None or cites_medium
        return MessageDraft(
            sequence=self.sequence,
            field=self.field,
            text=text,
            addressed_to=addressed_to,
            reply_to=reply_to,
            reference=MediaReference(medium=self.medium, instant=moment) if cited else None,
        )

    def add_field(self, readers: FieldReaders = FieldReaders.EVERY_MEMBER) -> ObservationFieldId:
        """Give the sequence a second observation field, such as the count beside the species.

        Args:
            readers: Who may read and answer it.

        Returns:
            The field.
        """
        field = ObservationFieldId(uuid.uuid4())
        self.world.give_field(field, readers)
        self.world.give_field_of_a_sequence(self.sequence, field)
        return field

    def answer(self, person: PersonId, field: ObservationFieldId | None = None) -> None:
        """Seed a person's answer on a field, as a review batch would save it.

        Args:
            person: Who answers.
            field: The observation field; the scene's own by default.
        """
        self.scene.seed_answer(
            person,
            self.sequence,
            field or self.field,
            assignment=AssignmentId(uuid.uuid4()),
            identifier=new_record_id(self.world.clock.now()),
        )

    def write(self, author: PersonId, draft: MessageDraft | None = None) -> MessageId:
        """Let a person write a message about the field, and give the message's identifier.

        Args:
            author: Who writes.
            draft: What she writes; a plain message about the scene's field by default.

        Returns:
            The message just written.
        """
        before = {row[0] for row in self.world.rows("SELECT id FROM message")}
        self.world.service.write_message(author, draft or self.draft())
        [written] = [
            row[0] for row in self.world.rows("SELECT id FROM message") if row[0] not in before
        ]
        return MessageId(uuid.UUID(str(written)))

    def last_message(self) -> MessageId:
        """Give the identifier of the message most recently written."""
        rows = self.world.rows("SELECT id FROM message ORDER BY written_at DESC, id DESC LIMIT 1")
        return MessageId(uuid.UUID(str(rows[0][0])))

    def flag(
        self,
        annotator: PersonId | None = None,
        *,
        field: ObservationFieldId | None = None,
        row: FieldOfASequenceId | None = None,
        doubt: str = "two or three?",
    ) -> str:
        """Seed an annotator's flagged answer on a field and the doubt that her flag wrote.

        Args:
            annotator: The annotator; the scene's own by default.
            field: The observation field that she flags, which the sequence must hold; the
                scene's own by default.
            row: The row of a field answered per animal that her answer and her doubt lie on;
                the first row of the field by default.
            doubt: The words of the doubt that her flag wrote.

        Returns:
            The identifier of her answer.
        """
        person = annotator or self.annotator
        flagged = field or self.field
        found = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self.sequence),
            str(flagged),
        )[0][0]
        on_row = str(row) if row is not None else str(found)
        answer = self.scene.seed_answer(
            person,
            self.sequence,
            flagged,
            assignment=AssignmentId(uuid.uuid4()),
            identifier=new_record_id(self.world.clock.now()),
        )
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE answer SET flagged = 1 WHERE id = ?", (answer,))
            connection.execute(
                "UPDATE observation SET field_of_a_sequence = ? WHERE id = ?", (on_row, answer)
            )
            connection.execute(
                "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
                " sequence, author, addressed_to, points_to, replies_to, flagged_answer,"
                " escalation, field_of_a_sequence, counted) VALUES (?, ?, ?,"
                " 'annotator', NULL, 0, ?, ?, NULL, NULL, NULL, ?, NULL, ?, 1)",
                (
                    str(uuid.uuid4()),
                    doubt,
                    _FLAG_TIME,
                    str(self.sequence),
                    str(person),
                    answer,
                    on_row,
                ),
            )
        return answer

    def become_final(self) -> None:
        """Make the field Final, as the consensus rule would after enough answers."""
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?", (str(self.row),)
            )
