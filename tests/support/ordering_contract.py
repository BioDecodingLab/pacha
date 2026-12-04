"""The contract bindings of supersede_earlier_answer and mark_time_estimated.

The world is the batch of tests/support/answers.py. For mark_time_estimated, the annotator saved
an answer on her laptop and its record still waits in her outbox. For supersede_earlier_answer,
she answered the same field twice, an hour apart, and the later answer's record arrived first, as
UC-02 E12 has it. Each postcondition is read from the rows that the subscriber derived from the
act's records (tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation.domain import Answer
from pacha.shared_kernel.files import database_digest
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene

_AN_HOUR = dt.timedelta(hours=1)
_ANSWERS_OF_E12 = 2


def answer_ids_of(world: PartitionWorld, act: int) -> tuple[str, ...]:
    """Give the identifiers of the answers that one act of the outbox wrote.

    Args:
        world: The wired module.
        act: The position of the act among the acts that the outbox received, from 0.

    Returns:
        The identifiers of the act's Answer records.
    """
    return tuple(
        str(record.identifier)
        for record in world.outbox.appended[act]
        if record.type == Answer.record_type
    )


@dataclass
class OrderingBinding:
    """Arranges and reads the clauses of the two commands that order one annotator's answers.

    Attributes:
        scene: The taken batch.
        operation: The operation that the binding serves.
    """

    scene: AnswerScene
    operation: str

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                scene = AnswerScene.take(world)
                # The founding record gives the organisation its rule, which derives each state.
                world.arrive(founding_record(world.clock))
                if operation == "mark_time_estimated":
                    scene.record()
                else:
                    scene.record()
                    world.clock.advance(_AN_HOUR)
                    scene.record(scene.answer(scene.chose(scene.values[1])))
                    # The later answer arrives first, so the earlier one arrives last (E12).
                    world.arrive(*world.outbox.appended[-1])
                    world.arrive(*world.outbox.appended[-2])
                yield cls(scene, operation)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the state is the same for every clause, since neither command refuses.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause
        scene = self.scene
        return Call(
            self.world.service,
            {"annotator": scene.holder, "sequence": scene.sequence, "field": scene.listed},
        )

    def _answers(self) -> list[tuple[object, ...]]:
        # Her answers on the list field, in the order they were written.
        return self.world.rows(
            "SELECT a.id, a.state, a.time_estimated, o.arrived_at FROM answer a"
            " JOIN observation o ON o.id = a.id WHERE o.field_of_a_sequence = ?"
            " ORDER BY o.classification_timestamp",
            self.scene.row_of(self.scene.listed),
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call
        scene, answers = self.scene, self._answers()
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: scene.holder in self.world.people.readings,
            "P2": lambda: scene.sequence in scene.offer.sequences,
            "P3": lambda: bool(
                self.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(scene.listed))
            ),
            # E12 starts with two answers on the field, and a mark waits for an answer that
            # is Current and whose record has not arrived (UC-02 E12.2).
            "P4": lambda: (
                len(answers) == _ANSWERS_OF_E12
                if self.operation == "supersede_earlier_answer"
                else any(row[1] == "Current" and row[3] is None for row in answers)
            ),
        }
        if precondition.identifier not in checks:
            message = f"no binding reads the precondition {precondition.identifier}"
            raise AssertionError(message)
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the postcondition holds in the rows and the records after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows and the record show it.
        """
        del call
        assert result is None
        assert clause.identifier == "Q1"
        (version,) = self.world.outbox.appended[-1]
        assert version.type == Answer.record_type
        if self.operation == "mark_time_estimated":
            # The version supersedes the answer's first record and holds the mark; the first
            # record is the one that the act of the answer wrote.
            ((answer, _, estimated, _),) = self._answers()
            return (
                estimated == 1
                and str(version.superseded_record) == answer
                and version.body["time_estimated"] is True
            )
        first, second = self._answers()
        return (
            (first[1], second[1]) == ("Superseded", "Current")
            and str(version.superseded_record) == first[0]
            and version.body["superseded_by"] == second[0]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
