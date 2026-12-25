"""The contract bindings of record_answer, escalate_fields, set_aside_field and keep_partial_work.

The world is a review batch of two doubtful fields that an expert took (tests/support/
review_answers.py). Each exception clause breaks one condition of the contract and leaves the
others true, and each postcondition is read from the rows that the subscriber derived from the
act's records (tests/contracts/operations/contract.py).
"""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self, cast

from pacha.shared_kernel.dtos import Answer, Doubt, UnsavedWork
from pacha.shared_kernel.enumerations import AnswerKind, PersonStatus, Role, TrackKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.review_answers import ReviewScene

_DOUBT: Final = "la cola parece demasiado larga"
_COMMENT: Final = "las manchas se ven en la segunda foto"
_DAYS: Final = 7
_MICROSECONDS_A_DAY: Final = 86_400 * 1_000_000
_SPECIALIST_CLAUSES: Final = {"Q6"}
_KEEP_HER_WORK: Final = {"set_aside_field", "keep_partial_work"}


@dataclass
class ReviewBinding:
    """Arranges and reads the clauses of the four commands of an expert's review.

    Attributes:
        scene: The taken review batch.
        operation: The operation that the binding serves.
        holder: The person to whom the fields go, for escalate_fields.
    """

    scene: ReviewScene
    operation: str
    holder: PersonId | None = None

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(ReviewScene.take(world), operation)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, a guard gives its answer.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        breaks = {
            "X1": self._break_first,
            "X2": self._break_second,
            "X3": self._close_her_assignment,
            "X4": self._lock_her_earlier_answer,
        }.get(clause.identifier)
        if breaks is not None:
            breaks()
        if self.operation in _KEEP_HER_WORK:
            return Call(
                self.world.service,
                {
                    "member": scene.expert,
                    "field_of_a_sequence": scene.field,
                    "work": UnsavedWork(
                        tracks=(), track_answers=(), chosen_value=str(scene.values[0])
                    ),
                },
            )
        if self.operation == "escalate_fields":
            return self._escalation(clause)
        return Call(
            self.world.service,
            {
                "member": scene.expert,
                "field_of_a_sequence": scene.field,
                "answer": self._answer_for(clause.identifier),
            },
        )

    def _break_first(self) -> None:
        # X1 of set_aside_field and of keep_partial_work closes the assignment, and X1 of
        # escalate_fields makes the person named inactive, so none of the fields can reach her.
        if self.operation == "escalate_fields":
            self.world.people.give(self._holder(), Role.EXPERT, status=PersonStatus.INACTIVE)
        else:
            self._close_her_assignment()

    def _break_second(self) -> None:
        # X2 of record_answer takes her roles away, and X2 of escalate_fields closes her
        # assignment, so she holds no field any more.
        if self.operation == "escalate_fields":
            self._close_her_assignment()
        else:
            self.world.people.give(self.scene.expert)

    def _close_her_assignment(self) -> None:
        self.scene.close(self.scene.assignment, "Handed back")

    def _lock_her_earlier_answer(self) -> None:
        scene = self.scene
        earlier = scene.scene.seed_answer(scene.expert, scene.sequence, scene.observation_field)
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE answer SET locked = 1 WHERE id = ?", (earlier,))

    def _holder(self) -> PersonId:
        if self.holder is None:
            self.holder = self.scene.another_expert()
        return self.holder

    def _escalation(self, clause: Clause) -> Call:
        scene = self.scene
        holder = self._holder()
        if clause.identifier in _SPECIALIST_CLAUSES:
            self.world.people.give(holder, Role.SPECIALIST)
            self.world.time_limits.days[holder] = _DAYS
        return Call(
            self.world.service,
            {
                "member": scene.expert,
                "fields_of_a_sequence": set(scene.fields),
                "doubt": Doubt(reason=None, text=_DOUBT),
                "holder": holder,
            },
        )

    def _answer_for(self, identifier: str) -> Answer:
        scene = self.scene
        if identifier == "Q5":
            return scene.kind_answer(AnswerKind.NOT_VISIBLE)
        if identifier == "Q7":
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE observation_field SET kind = 'number' WHERE id = ?",
                    (str(scene.observation_field),),
                )
            return scene.value_answer().model_copy(update={"value": None, "count": 2})
        if identifier == "Q8":
            return scene.value_answer(comment=_COMMENT)
        if identifier in {f"Q{n}" for n in range(9, 14)}:
            return scene.value_answer(tracks=(scene.drawn(),))
        if identifier in {"Q14", "Q15", "Q16"}:
            return scene.value_answer(tracks=(scene.drawn(TrackKind.PERSON),))
        return scene.value_answer()

    def meets(self, precondition: Clause, call: Call) -> bool:  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One branch per precondition.
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        scene = self.scene
        found = precondition.identifier
        if found == "P1":
            return scene.expert in self.world.people.readings
        if found == "P2":
            return all(self._exists(row) for row in self._named_fields(call))
        if found == "P3" and self.operation == "escalate_fields":
            return self.holder is None or self.holder in self.world.people.readings
        if found == "P3":
            return self._tracks_belong(call)
        if found == "P4" and self.operation == "escalate_fields":
            return Role.EXPERT in self.world.people.readings[scene.expert].roles_in_force
        if found == "P4":
            # She holds the field through an assignment of hers, closed or not (UC-16 pre).
            return bool(
                self.world.rows(
                    "SELECT 1 FROM assignment a JOIN batch_assignment b ON b.id = a.id"
                    " JOIN held_field h ON h.review_batch = b.batch"
                    " WHERE a.holder = ? AND h.field_of_a_sequence = ?",
                    str(scene.expert),
                    str(scene.field),
                )
            )
        if found == "P5" and self.operation == "escalate_fields":
            # Nobody escalated a field to her, so no person named is her sender.
            return not self.world.rows(
                "SELECT 1 FROM assignment WHERE holder = ? AND kind = 'escalation'",
                str(scene.expert),
            )
        if found == "P5":
            # The design lists no consistency rule for a field's answer yet, so none breaks.
            return True
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    def _named_fields(self, call: Call) -> list[str]:
        arguments = call.arguments
        if self.operation == "escalate_fields":
            named = arguments["fields_of_a_sequence"]
            assert isinstance(named, set)
            return [str(each) for each in named]
        return [str(arguments["field_of_a_sequence"])]

    def _exists(self, row: str) -> bool:
        return bool(self.world.rows("SELECT 1 FROM field_of_a_sequence WHERE id = ?", row))

    def _tracks_belong(self, call: Call) -> bool:
        named = call.arguments["work" if self.operation in _KEEP_HER_WORK else "answer"]
        edits = cast("UnsavedWork | Answer", named).tracks
        return all(
            edit.track is None
            or self.world.rows(
                "SELECT 1 FROM track WHERE id = ? AND sequence = ?",
                str(edit.track),
                str(self.scene.sequence),
            )
            for edit in edits
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        del call
        assert result is None
        reads = {
            "record_answer": self._answer_holds,
            "escalate_fields": self._escalation_holds,
            "set_aside_field": self._opened_holds,
        }
        return reads[self.operation](clause.identifier)

    def _opened_row(self) -> tuple[object, ...]:
        return self.world.rows(
            "SELECT opened_at, state FROM assignment WHERE id = ?", str(self.scene.assignment)
        )[0]

    def _opened_holds(self, found: str) -> bool:
        assert found == "Q1"
        kept = [work for _, field, work in self.world.work.field_work if field == self.scene.field]
        return (
            self._opened_row() == (self.scene.now(), "Being worked")
            and len(kept) == 1
            and kept[0].chosen_value == str(self.scene.values[0])
        )

    def _answer_holds(self, found: str) -> bool:
        scene = self.scene
        answers = scene.rows_of_answers()
        if found == "Q18":
            return self._opened_row() == (scene.now(), "Being worked")
        if found == "Q1":
            return len(answers) == 1
        if len(answers) != 1:
            return False
        answer = answers[0]
        identifier = str(answer[0])
        boxes = self.world.rows(
            "SELECT box, kind, medium FROM bounding_box WHERE observation = ?", identifier
        )
        marks = self.world.rows("SELECT medium, set_by FROM not_public_mark")
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: answer[1] == str(scene.expert),
            "Q3": lambda: answer[2] == str(scene.field),
            "Q4": lambda: answer[4] == scene.now(),
            "Q5": lambda: answer[5] == AnswerKind.NOT_VISIBLE.value,
            "Q6": lambda: self._values_of(identifier) == {str(scene.values[0])},
            "Q7": lambda: answer[6] == 2.0,
            "Q8": lambda: answer[7] == _COMMENT,
            "Q9": lambda: len(boxes) == len(scene.media),
            "Q10": lambda: len(boxes) == len(scene.media),
            "Q11": lambda: {str(box[2]) for box in boxes} == {str(m) for m in scene.media},
            "Q12": lambda: [json.loads(str(box[0])) for box in boxes] == [[0.2, 0.3, 0.4, 0.5]] * 2,
            "Q13": lambda: {box[1] for box in boxes} == {"placed"},
            "Q14": lambda: len(marks) == len(scene.media),
            "Q15": lambda: {str(mark[0]) for mark in marks} == {str(m) for m in scene.media},
            "Q16": lambda: {str(mark[1]) for mark in marks} == {identifier},
            "Q17": lambda: answer[3] == str(scene.assignment),
        }
        return checks[found]()

    def _values_of(self, answer: str) -> set[object]:
        rows = self.world.rows(
            "SELECT field_value FROM observation_values WHERE observation = ?", answer
        )
        return {row[0] for row in rows}

    def _escalation_holds(self, found: str) -> bool:
        scene = self.scene
        escalations = self.world.rows(
            "SELECT a.id, a.holder, a.assigned_by, a.issued_at, a.time_limit, a.state"
            " FROM assignment a JOIN escalation e ON e.id = a.id"
        )
        messages = self.world.rows(
            "SELECT field_of_a_sequence, author, written_at, author_role, text, escalation"
            " FROM message"
        )
        holdings = self.world.rows("SELECT field_of_a_sequence, held, period FROM held_field")
        wanted = {str(each) for each in scene.fields}
        if found == "Q1":
            return len(escalations) == 1 and escalations[0][5] == "Issued"
        if len(escalations) != 1:
            return False
        escalation = escalations[0]
        checks: dict[str, Callable[[], bool]] = {
            "Q2": lambda: escalation[1] == str(self.holder),
            "Q3": lambda: escalation[2] == str(scene.expert),
            "Q4": lambda: escalation[3] == scene.now(),
            "Q5": lambda: self._escalated_fields(str(escalation[0])) == wanted,
            "Q6": lambda: escalation[4] == _DAYS * _MICROSECONDS_A_DAY,
            "Q7": lambda: len(messages) == len(wanted),
            "Q8": lambda: {str(m[0]) for m in messages} == wanted,
            "Q9": lambda: {str(m[1]) for m in messages} == {str(scene.expert)},
            "Q10": lambda: {m[2] for m in messages} == {scene.now()},
            "Q11": lambda: {m[3] for m in messages} == {Role.EXPERT.value},
            "Q12": lambda: {m[4] for m in messages} == {_DOUBT},
            "Q13": lambda: {str(m[5]) for m in messages} == {str(escalation[0])},
            "Q14": lambda: (
                {str(h[0]) for h in holdings if h[1] == 0} == wanted
                and {json.loads(str(h[2]))["end"] for h in holdings} == {scene.now()}
            ),
        }
        return checks[found]()

    def _escalated_fields(self, escalation: str) -> set[str]:
        rows = self.world.rows(
            "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
            escalation,
        )
        return {str(row[0]) for row in rows}

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the kept work."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(len(self.world.work.field_work)).encode())
        return digest.digest()
