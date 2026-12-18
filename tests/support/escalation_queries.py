"""The world of the escalation queries: an expert's review batch and the people around its fields.

The scene is the review queue of tests/support/review_queries.py. A contract binding arranges the
answers, the escalation or the discard that one query reads, and reads each clause back
(tests/contracts/operations/contract.py).
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import Doubt, FieldLeavingFinal, RefusedField
from pacha.shared_kernel.enumerations import (
    AnswerPlace,
    HoldingLostReason,
    PersonStatus,
    RefusalReason,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

DOUBT: Final = "the head is hidden by a branch"
"""The words of the doubt that the expert writes when she escalates."""


@dataclass
class EscalationQueue:
    """An expert's review batch whose first field has been answered, escalated or left alone.

    Attributes:
        queue: The expert's review batch of three doubtful fields.
        other: Another active expert, who receives what the expert escalates.
    """

    queue: ReviewQueue
    other: PersonId

    @classmethod
    def take(cls, world: PartitionWorld) -> Self:
        """Found the organisation, take the batch and give the expert a colleague.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        queue = ReviewQueue.take(world)
        return cls(queue, queue.scene.another_expert())

    @property
    def expert(self) -> PersonId:
        """The expert who holds the review batch."""
        return self.queue.scene.expert

    @property
    def field(self) -> FieldOfASequenceId:
        """The first doubtful field."""
        return self.queue.scene.field

    def settle_with_her_vote(self) -> None:
        """Seed an annotator's vote and the expert's, which together make the first field Final.

        The annotator's vote alone does not meet the rule's lead, so the field leaves Final when
        the expert's answer no longer counts (UC-36 V12.1).
        """
        votes = ReviewVotes(self.queue)
        annotator = self.queue.scene.scene.person("annotator-vote", Role.ANNOTATOR)
        value = self.queue.scene.values[0]
        votes.cast(annotator, value, role=Role.ANNOTATOR)
        votes.cast(self.expert, value, role=Role.EXPERT)
        votes.settle()

    def escalate(self, holder: PersonId | None = None, text: str = DOUBT) -> None:
        """Let the expert escalate the first field with her doubt, and let the records arrive.

        Args:
            holder: The person who receives it; the colleague when None.
            text: The words of her doubt.
        """
        self.queue.world.service.escalate_fields(
            self.expert, {self.field}, Doubt(reason=None, text=text), holder or self.other
        )
        self.queue.land()


@dataclass
class EscalationBinding:
    """The contract binding of the queries about a doubtful field and the people who may take it.

    Attributes:
        operation: The query under test.
        scene: The expert's review batch with her colleague.
    """

    operation: str
    scene: EscalationQueue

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
                yield cls(operation, EscalationQueue.take(world))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query reads, and give its call.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene, queue = self.scene, self.scene.queue
        if self.operation == "list_answers_on_field":
            queue.answer()
            queue.other_answer()
        if self.operation in {"list_escalation_history", "get_field_holding"}:
            scene.escalate()
        if self.operation == "list_refused_fields":
            queue.world.people.give(scene.other, Role.EXPERT, status=PersonStatus.INACTIVE)
        if self.operation == "list_escalation_candidates":
            # An inactive specialist and an annotator may not take it; the colleague may.
            queue.world.people.give(
                scene.queue.scene.another_expert(), Role.SPECIALIST, status=PersonStatus.INACTIVE
            )
        if self.operation == "list_fields_leaving_final":
            scene.settle_with_her_vote()
        return Call(queue.world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        scene = self.scene
        by_field: dict[str, object] = {"member": scene.expert, "field_of_a_sequence": scene.field}
        arguments: dict[str, dict[str, object]] = {
            "get_answer_place": {"expert": scene.expert, "field_of_a_sequence": scene.field},
            "list_answers_on_field": {"expert": scene.expert, "field_of_a_sequence": scene.field},
            "list_escalation_history": by_field,
            "get_field_holding": by_field,
            "list_refused_fields": {
                "member": scene.expert,
                "fields_of_a_sequence": {scene.field},
                "holder": scene.other,
            },
            "list_escalation_candidates": {
                "member": scene.expert,
                "fields_of_a_sequence": {scene.field},
            },
            "list_fields_leaving_final": {
                "coordinator": scene.expert,
                "person": scene.expert,
                "role": Role.EXPERT,
            },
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
        world, scene = self.scene.queue.world, self.scene
        arguments = call.arguments
        match precondition.param:
            case "expert" | "member" | "coordinator" | "holder" | "person":
                return arguments[precondition.param] in world.people.readings
            case "field_of_a_sequence":
                return bool(
                    world.rows("SELECT 1 FROM field_of_a_sequence WHERE id = ?", str(scene.field))
                )
            case "fields_of_a_sequence":
                return bool(
                    world.rows("SELECT 1 FROM field_of_a_sequence WHERE id = ?", str(scene.field))
                )
            case _:
                # P3 of list_answers_on_field: she answered; P3 of get_field_holding: she no longer
                # holds the field; P3 of list_escalation_candidates: no field is Final.
                return self._state_precondition(precondition)

    def _state_precondition(self, precondition: Clause) -> bool:
        world, scene = self.scene.queue.world, self.scene
        match self.operation:
            case "list_answers_on_field":
                return bool(
                    world.rows("SELECT 1 FROM answer WHERE classified_by = ?", str(scene.expert))
                )
            case "get_field_holding":
                return not world.rows(
                    "SELECT 1 FROM held_field WHERE field_of_a_sequence = ? AND held = 1",
                    str(scene.field),
                )
            case "list_escalation_candidates":
                return not world.rows(
                    "SELECT 1 FROM field_of_a_sequence WHERE id = ? AND state = 'Final'",
                    str(scene.field),
                )
            case _:
                del precondition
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
        scene = self.scene
        checks: dict[str, Callable[[object], bool]] = {
            "get_answer_place": lambda r: r is AnswerPlace.REVIEW_BATCH,
            "list_answers_on_field": lambda r: (
                isinstance(r, list)
                and {each.author for each in r}
                == {str(scene.expert), *(str(p) for p in self._annotators())}
            ),
            "list_escalation_history": lambda r: (
                isinstance(r, list)
                and [(h.assigned_by, h.holder, h.doubt) for h in r]
                == [(str(scene.expert), str(scene.other), Doubt(reason=None, text=DOUBT))]
            ),
            "get_field_holding": lambda r: (
                getattr(r, "reason", None) is HoldingLostReason.ESCALATED_FROM_ANOTHER_COMPUTER
                and getattr(r, "holder", None) == str(scene.other)
            ),
            "list_refused_fields": lambda r: (
                r == [RefusedField(field=scene.field, reason=RefusalReason.PERSON_INACTIVE)]
            ),
            "list_escalation_candidates": lambda r: (
                isinstance(r, list)
                and [(c.person, c.role) for c in r] == [(scene.other, Role.EXPERT)]
            ),
            "list_fields_leaving_final": lambda r: (
                r
                == [
                    FieldLeavingFinal(
                        sequence=scene.queue.scene.sequence,
                        field=scene.queue.scene.observation_field,
                    )
                ]
            ),
        }
        return checks[self.operation](result)

    def _annotators(self) -> list[PersonId]:
        world = self.scene.queue.world
        expert = str(self.scene.expert)
        return [
            PersonId(uuid.UUID(str(row[0])))
            for row in world.rows("SELECT classified_by FROM answer")
            if str(row[0]) != expert
        ]

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        world = self.scene.queue.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()
