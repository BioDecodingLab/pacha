"""The shared contract worlds of the queries that show an assignment's next sequence (UC-02).

The Annotation world holds the annotator's taken batch of one sequence with one track and two
asked fields (tests/support/answers.py). A query that reads her answers finds one answer
recorded, and the notice finds her batch ended. The Media world imports a card of two sequences
and gives an assignment and a review field the last one (tests/support/change_queries.py).
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.answering import MISSING_FIELD
from pacha.media.wait_rows import STORE_FLOOR_BYTES
from pacha.shared_kernel.dtos import (
    AnswerCounts,
    AssignmentNotice,
    CommentPreview,
    FieldNeed,
    FieldToAnswer,
    MediaFile,
    MediaWait,
    RuleViolation,
    SequenceAnswer,
    SequenceToAnswer,
)
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldState,
    MediaKind,
    NoticeKind,
    Role,
    ViolationSeverity,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    SequenceId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.change_queries import CARD
from tests.support.fake_people import FakePeople
from tests.support.media import FakeAssignments
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst

COMMENT: Final = "the tail looks long"
"""The comment of the preview."""

LOCAL_BYTES: Final = 1_000
"""The bytes of the batch's media that this computer holds."""

_RECORDED: Final = frozenset(
    {
        "get_current_answer",
        "get_answer_counts",
        "list_sequences_answered_in_assignment",
    }
)
"""The queries whose world holds her answer, recorded."""


@dataclass
class SequenceBinding:
    """The contract binding of one Annotation query of the annotation screen.

    Attributes:
        operation: The query under test.
        scene: The annotator's taken batch.
    """

    operation: str
    scene: AnswerScene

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
                yield cls(operation, AnswerScene.take(world))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query reads, and give its call.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = self.scene
        scene.world.media.orders[scene.sequence] = scene.media
        scene.world.media.local[scene.offer.batch] = LOCAL_BYTES
        if self.operation in _RECORDED:
            scene.record()
        if self.operation == "get_assignment_notice":
            scene.world.service.end_batch(scene.holder, scene.assignment)
        return Call(scene.world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        scene = self.scene
        by_sequence: dict[str, object] = {"annotator": scene.holder, "sequence": scene.sequence}
        by_assignment: dict[str, object] = {"assignment": scene.assignment}
        arguments: dict[str, dict[str, object]] = {
            "count_sequences_left": {"holder": scene.holder, **by_assignment},
            "get_next_sequence": {"annotator": scene.holder, **by_assignment},
            "list_fields_to_answer": {"annotator": scene.holder, **by_assignment},
            "get_answer_counts": {"annotator": scene.holder, **by_assignment},
            "get_assignment_notice": {"annotator": scene.holder, **by_assignment},
            "get_space_freed": {"annotator": scene.holder, **by_assignment},
            "list_sequences_answered_in_assignment": {"annotator": scene.holder, **by_assignment},
            "get_current_answer": by_sequence,
            "list_field_needs": by_sequence,
            "list_rule_violations": {**by_sequence, "answer": scene.answer(number=None)},
            "get_comment_preview": {**by_sequence, "comment": COMMENT},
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
        world = self.scene.world
        match precondition.param:
            case "annotator" | "holder":
                return call.arguments[precondition.param] in world.people.readings
            case "assignment":
                return bool(
                    world.rows("SELECT 1 FROM assignment WHERE id = ?", str(self.scene.assignment))
                )
            case "sequence":
                return bool(
                    world.rows(
                        "SELECT 1 FROM field_of_a_sequence WHERE sequence = ?",
                        str(self.scene.sequence),
                    )
                )
            case _:
                # P3 of get_current_answer: one computer answered; P3 of list_rule_violations: the
                # answer names the scene's own track, fields and values.
                return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause R.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        scene = self.scene
        checks: dict[str, Callable[[object], bool]] = {
            "count_sequences_left": lambda r: r == 1,
            "get_next_sequence": self._next,
            "list_fields_to_answer": self._fields,
            "get_answer_counts": lambda r: r == AnswerCounts(answered=1, flagged=0, blank=0),
            "get_assignment_notice": lambda r: (
                r
                == AssignmentNotice(
                    assignment=scene.assignment,
                    kind=NoticeKind.COMPLETED,
                    reason=None,
                    sequences_left=1,
                    answers_counted=True,
                )
            ),
            "get_space_freed": lambda r: r == LOCAL_BYTES,
            "list_sequences_answered_in_assignment": lambda r: r == [scene.sequence],
            "get_current_answer": self._current,
            "list_field_needs": lambda r: (
                r
                == [
                    FieldNeed(field=scene.listed, state=FieldState.OPEN, answers_still_needed=1),
                    FieldNeed(field=scene.number, state=FieldState.OPEN, answers_still_needed=1),
                ]
            ),
            "list_rule_violations": lambda r: (
                r
                == [
                    RuleViolation(
                        rule=MISSING_FIELD,
                        track=scene.track,
                        field=scene.number,
                        severity=ViolationSeverity.ERROR,
                    )
                ]
            ),
            "get_comment_preview": lambda r: (
                r
                == CommentPreview(
                    text=COMMENT, readers=(Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST)
                )
            ),
        }
        return checks[self.operation](result)

    def _next(self, result: object) -> bool:
        scene = self.scene
        return (
            isinstance(result, SequenceToAnswer)
            and result.sequence == scene.sequence
            and result.sequences_left == 1
            and [m.medium for m in result.media] == list(scene.media)
            and [t.track for t in result.tracks] == [scene.track]
            and {f.field for f in result.fields} == {scene.listed, scene.number}
        )

    def _fields(self, result: object) -> bool:
        # The scene's batch asks the list field with its three values and the number field,
        # which holds no value to choose (UC-02 main.1).
        scene = self.scene
        if not isinstance(result, list) or not all(isinstance(r, FieldToAnswer) for r in result):
            return False
        by_field = {each.field: each for each in result}
        listed, number = by_field.get(scene.listed), by_field.get(scene.number)
        return (
            len(result) == len(by_field) == 2
            and listed is not None
            and number is not None
            and {c.value for c in listed.choices}
            == {str(value) for value in (*scene.values, scene.person)}
            and number.kind is FieldKind.NUMBER
            and number.choices == ()
        )

    def _current(self, result: object) -> bool:
        scene = self.scene
        if not isinstance(result, SequenceAnswer):
            return False
        (track,) = result.track_answers
        given = {(g.field, g.value) for g in track.field_answers}
        return track.track == scene.track and given == {
            (scene.listed, str(scene.values[0])),
            (scene.number, "2"),
        }

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(f"{len(world.outbox.appended)}:{len(world.work.kept)}".encode())
        return digest.digest()


@dataclass
class MediaWaitBinding:
    """The contract binding of one Media query of the annotation screen.

    Attributes:
        operation: The query under test.
        world: Media's world, with a card of four photos imported.
        assignment: The annotator's assignment, whose batch holds the card's first sequence.
    """

    operation: str
    world: MediaWorld
    assignment: AssignmentId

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
            with MediaWorld.open(folder) as world:
                yield cls(operation, world, AssignmentId(uuid.uuid4()))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Import a card of two sequences and give its last one to a batch and a review field.

        The last sequence's one photo then leaves this computer, so it waits for its media.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        world = self.world
        # The gaps of 10 s, 50 s and 10 s cut two sequences of two photos (D-260).
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10]))
        world.import_card(CARD)
        sequence = max(world.sequences(), key=lambda row: row.captured_at).id
        batch = BatchId(uuid.uuid4())
        assignments = self._assignments()
        assignments.batches[batch] = {_sequence(sequence)}
        assignments.assignment_batches[self.assignment] = batch
        assignments.review_fields[world.coordinator] = {
            FieldOfASequenceId(uuid.uuid4()): _sequence(sequence)
        }
        self._people().give(world.coordinator, Role.COORDINATOR)
        world.store.copies.pop(max(world.store.copies))
        arguments: dict[str, dict[str, object]] = {
            "get_medium": {"member": world.coordinator, "medium": self._medium()},
            "get_media_wait": {"annotator": world.coordinator, "assignment": self.assignment},
            "count_fields_waiting_for_media": {"member": world.coordinator},
        }
        return Call(world.service, arguments[self.operation])

    def _assignments(self) -> FakeAssignments:
        assignments = self.world.ports.assignments
        assert isinstance(assignments, FakeAssignments)
        return assignments

    def _people(self) -> FakePeople:
        people = self.world.ports.people
        assert isinstance(people, FakePeople)
        return people

    def _medium(self) -> MediaId:
        return MediaId(uuid.UUID(min(self.world.card_media(), key=lambda r: r.file_name).id))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        match precondition.param:
            case "member" | "annotator":
                return call.arguments[precondition.param] in self._people().readings
            case "medium":
                return bool(self.world.media())
            case _:
                return self.assignment in self._assignments().assignment_batches

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause R.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause
        world = self.world
        match self.operation:
            case "get_medium":
                return (
                    isinstance(result, MediaFile)
                    and result.medium == call.arguments["medium"]
                    and result.kind is MediaKind.STILL
                    and result.content is not None
                    and result.opens
                )
            case "get_media_wait":
                return (
                    isinstance(result, MediaWait)
                    and (
                        result.sequences_waiting,
                        result.free_above_floor,
                    )
                    == (1, world.store.free_space() - STORE_FLOOR_BYTES)
                    and result.room_needed > 0
                )
            case _:
                return result == 1

    def snapshot(self) -> bytes:
        """Digest Media's file and what the world's fakes kept."""
        return self.world.snapshot()


def _sequence(text: str) -> SequenceId:
    return SequenceId(uuid.UUID(text))
