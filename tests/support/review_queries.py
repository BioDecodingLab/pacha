"""The world of the review queries: an expert's review batch with the queue entries that make it.

The scene takes the review batch of tests/support/review_answers.py, founds the organisation so
that the consensus rule judges its fields, and gives each doubtful field a waiting entry in the
review queue, as the subscriber of an earlier task writes it. The contract binding arranges the
state that each query reads and reads each clause back (tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import Answer, AnswerLock, Doubt, PeopleAndVehicles
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    Direction,
    ReviewReason,
    Role,
    Severity,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    MessageId,
    ModelId,
    PersonId,
    SequenceId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import give_facts, insert_proposal
from tests.support.review_answers import ReviewScene

FIRST_ENTRY: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
"""The instant at which the first doubtful field entered the queue; each next one a minute later."""

_PAST_CLOSED: Final = AssignmentState.HANDED_BACK.value


@dataclass
class ReviewQueue:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """An expert's review batch of three doubtful fields, each waiting in the review queue.

    Attributes:
        scene: The taken batch; its fields are the rows, in the order of their entry.
        flagger: An annotator whose flag makes the first field doubtful.
        entries: The queue entry of each row.
    """

    scene: ReviewScene
    flagger: PersonId
    entries: dict[FieldOfASequenceId, str]
    landed: int = 0

    @classmethod
    def take(
        cls,
        world: PartitionWorld,
        *,
        doubts: int = 3,
        held: tuple[SequenceId, ...] = (),
        media: tuple[MediaId, MediaId] | None = None,
    ) -> Self:
        """Found the organisation, take the batch and queue every doubtful field.

        Args:
            world: A fresh world.
            doubts: How many doubtful fields the batch holds, one in each sequence.
            held: The first sequences of the batch, when Media's real world made them.
            media: The two media of the first sequence, when Media's real world made them.

        Returns:
            The scene; the first field waits for the reason «flag», the others for a
            disagreement of answers.
        """
        world.arrive(founding_record(world.clock))
        scene = ReviewScene.take(world, doubts=doubts, held=held, media=media)
        give_facts(world, scene.offer.sequences)
        flagger = scene.scene.person("flagger", Role.ANNOTATOR)
        made = cls(scene=scene, flagger=flagger, entries={})
        made.landed = made.written()
        for place, row in enumerate(scene.fields):
            made.queue(
                row,
                ReviewReason.FLAG if place == 0 else ReviewReason.ANSWERS_DISAGREE,
                raised_by=flagger if place == 0 else None,
            )
            # The first field is the least certain, so it is the next one to show (UC-16 main.1).
            made.set_lead(row, float(place + 1))
        return made

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def queue(
        self,
        row: FieldOfASequenceId,
        reason: ReviewReason,
        *,
        raised_by: PersonId | None = None,
        waiting: bool = True,
    ) -> None:
        """Add an entry of the review queue on one row.

        Args:
            row: The row of the field.
            reason: Why the field went to the experts.
            raised_by: The person who flagged it, or None.
            waiting: Whether the entry still waits for an expert.
        """
        entered = FIRST_ENTRY + dt.timedelta(minutes=len(self.entries))
        entry = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    entry,
                    reason.value,
                    entered.isoformat(timespec="microseconds"),
                    int(waiting),
                    None if raised_by is None else str(raised_by),
                    str(row),
                ),
            )
        self.entries.setdefault(row, entry)

    def set_lead(self, row: FieldOfASequenceId, lead: float) -> None:
        """Set how far the leading value of a row leads, which orders the fields (D-691).

        Args:
            row: The row.
            lead: The lead in points.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET lead = ? WHERE id = ?", (lead, str(row))
            )

    def written(self) -> int:
        """Count the records that the service wrote so far."""
        return sum(len(batch) for batch in self.world.outbox.appended)

    def answer(self, member: PersonId | None = None, row: FieldOfASequenceId | None = None) -> None:
        """Record her answer on a row through the service and let it arrive, as it would.

        Args:
            member: The expert; the scene's own when None.
            row: The row; the first doubtful field when None.
        """
        self.world.service.record_answer(
            member or self.scene.expert, row or self.scene.field, self.scene.value_answer()
        )
        self.land()

    def counted_answer(self, count: int) -> Answer:
        """Give an answer of the first plain value with a count, which a number field takes.

        Args:
            count: The count.

        Returns:
            The answer, with no comment and no box.
        """
        return Answer(
            kind=AnswerKind.VALUE,
            value=str(self.scene.values[0]),
            rank=None,
            count=count,
            comment=None,
            tracks=(),
        )

    def land(self) -> None:
        """Let every record that the service wrote since the last arrival arrive, in order."""
        written = [record for batch in self.world.outbox.appended for record in batch]
        self.world.arrive(*written[self.landed :])
        self.landed = len(written)

    def other_answer(self) -> PersonId:
        """Seed an annotator's answer on the first doubtful field, as another computer would.

        Returns:
            The annotator.
        """
        annotator = self.scene.scene.person(str(uuid.uuid4()), Role.ANNOTATOR)
        self.scene.scene.seed_answer(annotator, self.scene.sequence, self.scene.observation_field)
        return annotator

    def propose(self, model: ModelId, probability: float, value: FieldValueId | None = None) -> str:
        """Seed a model's proposal of a value on the first doubtful field.

        Args:
            model: The model that proposed.
            probability: How sure the model was.
            value: The value it proposed; the first plain value when None.

        Returns:
            The proposal's identifier.
        """
        return insert_proposal(
            self.world,
            self.scene.sequence,
            str(self.scene.field),
            (value or self.scene.values[0], probability, model),
        )

    def write_message(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One column each.
        self,
        author: PersonId,
        text: str,
        *,
        row: FieldOfASequenceId | None = None,
        addressed_to: PersonId | None = None,
        role: Role = Role.ANNOTATOR,
        erased: bool = False,
        points_to: MediaId | None = None,
        instant: dt.timedelta | None = None,
        counted: bool = True,
    ) -> MessageId:
        """Seed a message in the conversation of a row.

        Args:
            author: Who wrote it.
            text: Its words. An erased message keeps them here, to show that the view never
                passes them on.
            row: The row; the first doubtful field when None.
            addressed_to: The person it is addressed to, or None for everyone.
            role: The role she held when she wrote it.
            erased: Whether a coordinator erased its words.
            points_to: The medium it points to, or None.
            instant: The moment of that medium it points to, or None.
            counted: Whether the message counts; False for one that arrived refused.

        Returns:
            The message's identifier.
        """
        message = MessageId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
                " sequence, author, addressed_to, points_to, replies_to, flagged_answer,"
                " escalation, field_of_a_sequence, counted) VALUES (?, ?, ?, ?, ?, ?, ?, ?,"
                " ?, ?, NULL, NULL, NULL, ?, ?)",
                (
                    str(message),
                    text,
                    FIRST_ENTRY.isoformat(timespec="microseconds"),
                    role.value,
                    None if instant is None else instant // dt.timedelta(microseconds=1),
                    int(erased),
                    str(self.scene.sequence),
                    str(author),
                    None if addressed_to is None else str(addressed_to),
                    None if points_to is None else str(points_to),
                    str(row or self.scene.field),
                    int(counted),
                ),
            )
        return message

    def discard_answers_of(self, person: PersonId) -> None:
        """Discard every answer of a person, as a coordinator does, so each counts as none (D-521).

        Args:
            person: Whose answers.
        """
        answers = self.world.rows("SELECT id FROM answer WHERE classified_by = ?", str(person))
        discard = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
                " VALUES (?1, ?2, ?3, ?2)",
                (discard, "2030-01-08T09:30:00.000000+00:00", "the card was mislabelled"),
            )
            connection.executemany(
                "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
                [(discard, str(each[0])) for each in answers],
            )

    def lock_answer(self, member: PersonId | None = None) -> None:
        """Lock her answers, as showing her the earlier answers does (D-737).

        Args:
            member: The expert; the scene's own when None.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET locked = 1 WHERE classified_by = ?",
                (str(member or self.scene.expert),),
            )


@dataclass
class ReviewQueryBinding:
    """The contract binding of the review queries that an expert's screen reads.

    Attributes:
        operation: The query under test.
        queue: The expert's review batch.
        specialist: The specialist of list_review_assignments, once arranged.
    """

    operation: str
    queue: ReviewQueue
    specialist: PersonId | None = None

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(operation, ReviewQueue.take(world))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query reads, and give its call.

        Args:
            clause: The clause; the closed assignment breaks X1 of get_next_doubtful_field.

        Returns:
            The service and the query's arguments.
        """
        queue, scene = self.queue, self.queue.scene
        if clause.identifier == "X1":
            scene.close(scene.assignment, _PAST_CLOSED)
        if self.operation in {
            "get_answered_field",
            "get_field_outcome",
            "get_answer_lock",
        }:
            queue.answer()
            queue.lock_answer()
        if self.operation == "get_answered_field":
            queue.other_answer()
            queue.propose(ModelId(uuid.uuid4()), 0.54)
            queue.write_message(queue.flagger, "the tail looks long")
        if self.operation == "get_escalation_outcome":
            scene.world.service.escalate_fields(
                scene.expert,
                {scene.field},
                Doubt(reason=None, text="the head is hidden by a branch"),
                scene.another_expert(),
            )
        if self.operation == "get_next_blank":
            queue.queue(scene.fields[1], ReviewReason.DISPUTED_BLANK)
        if self.operation == "list_review_assignments":
            self.specialist = scene.another_expert(Role.SPECIALIST)
            scene.escalate_to(self.specialist, scene.field)
        return Call(scene.world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        scene = self.queue.scene
        member, row = scene.expert, scene.field
        by_field: dict[str, object] = {"member": member, "field_of_a_sequence": row}
        arguments: dict[str, dict[str, object]] = {
            "get_next_doubtful_field": {
                "member": member,
                "assignment": scene.assignment,
                "local_media_only": False,
            },
            "get_adjacent_doubtful_field": {**by_field, "direction": Direction.NEXT},
            "get_answer_lock": by_field,
            "get_answered_field": by_field,
            "get_escalation_outcome": {"member": member, "fields_of_a_sequence": {row}},
            "get_field_outcome": by_field,
            "get_next_blank": {"member": member},
            "get_review_progress": {"member": member, "assignment": scene.assignment},
            "list_broken_consistency_rules": {
                **by_field,
                "answer": self.queue.counted_answer(0),
            },
            "list_review_assignments": {"specialist": self.specialist},
            "get_people_and_vehicles": by_field,
        }
        return arguments[self.operation]

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        world, scene = self.queue.world, self.queue.scene
        arguments = call.arguments
        match precondition.param:
            case "member" | "specialist":
                person = arguments.get("member", arguments.get("specialist"))
                return person in world.people.readings
            case "field_of_a_sequence":
                return bool(
                    world.rows(
                        "SELECT 1 FROM field_of_a_sequence WHERE id = ?",
                        str(arguments["field_of_a_sequence"]),
                    )
                )
            case "assignment":
                return bool(
                    world.rows("SELECT 1 FROM assignment WHERE id = ?", str(scene.assignment))
                )
            case _:
                # P3 of get_answered_field and get_field_outcome: she answered; P3 of
                # get_adjacent_doubtful_field: a neighbour exists; P3 of get_review_progress: a
                # review assignment; P3 of list_broken_consistency_rules: tracks of the sequence.
                return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        scene = self.queue.scene
        checks: dict[str, Callable[[object], bool]] = {
            "get_next_doubtful_field": lambda r: (
                getattr(r, "sequence", None) == scene.sequence
                and getattr(r, "assignment", None) == scene.assignment
                and getattr(r, "batch", None) == scene.offer.batch
                and [f.field for f in getattr(r, "fields", ())] == [scene.field]
            ),
            "get_adjacent_doubtful_field": lambda r: (
                getattr(r, "sequence", None) == scene.offer.sequences[1]
            ),
            "get_answer_lock": lambda r: (
                r == AnswerLock(locked=True, may_add_comment=True, may_escalate=True)
            ),
            "get_answered_field": lambda r: (
                getattr(getattr(r, "outcome", None), "field", None) == scene.field
                and len(getattr(r, "earlier_answers", ())) == 1
                and len(getattr(r, "proposals", ())) == 1
                and len(getattr(r, "conversation", ())) == 1
            ),
            "get_escalation_outcome": lambda r: (
                getattr(r, "escalated_count", None) == 1 and getattr(r, "refused", None) == ()
            ),
            "get_field_outcome": lambda r: getattr(r, "field", None) == scene.field,
            "get_next_blank": lambda r: getattr(r, "field", None) == scene.fields[1],
            "get_review_progress": lambda r: (
                getattr(r, "assignment", None) == scene.assignment
                and getattr(r, "answered", None) == 0
                and getattr(r, "escalated", None) == 0
            ),
            "list_broken_consistency_rules": lambda r: (
                isinstance(r, list)
                and [(b.severity, b.part) for b in r] == [(Severity.ERROR, scene.observation_field)]
            ),
            "list_review_assignments": lambda r: isinstance(r, list) and len(r) == 1,
            "get_people_and_vehicles": lambda r: (
                r == PeopleAndVehicles(people=0, vehicles=0, media_not_public=())
            ),
        }
        return checks[self.operation](result)

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the kept work."""
        world = self.queue.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        digest.update(str(len(world.work.field_work)).encode())
        return digest.digest()
