"""The contract bindings of cancel_assignment and discard_assignment_answers.

Each world is an annotator who took a batch and answered its two fields (tests/support/
assignment_acts.py). A binding lands the act's records after the call, as the cloud store does,
since a cancellation counts only once its record arrives while the assignment still works (D-370).
Each postcondition is read from the rows that the subscriber derived
(tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from pacha.shared_kernel.enumerations import AssignmentState
from pacha.shared_kernel.files import database_digest, to_column
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import DISCARD_REASON, AssignmentActScene
from tests.support.batch_acts import REASON


@dataclass
class _AssignmentBinding:
    """What both bindings share: the scene, the snapshot and the readings of the rows."""

    scene: AssignmentActScene

    working_states: ClassVar[frozenset[AssignmentState]]
    """The states in which P4 of the command holds."""

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()

    def now(self) -> str:
        """Give the trusted time of the call in the form that the rows keep."""
        return str(to_column(self.world.clock.now()))

    def rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read rows of the module's file after the act's records arrived."""
        self.scene.act.land()
        return self.world.rows(statement, *parameters)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition that both commands share holds before the call.

        Args:
            precondition: The precondition.
            call: The call that the binding arranged.

        Returns:
            Whether it holds; P4 differs between the commands, so the subclass reads it.
        """
        arguments = call.arguments
        named = arguments["discarded_fields"]
        assert isinstance(named, set)
        asked = {
            str(row[0])
            for row in self.world.rows(
                "SELECT observation_field FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ?",
                str(self.scene.act.offer.batch),
            )
        }
        found = {
            "P1": arguments["coordinator"] in self.world.people.readings,
            "P2": bool(
                self.world.rows(
                    "SELECT 1 FROM assignment WHERE id = ?", str(arguments["assignment"])
                )
            ),
            "P3": {str(field) for field in named} <= asked,
            "P4": self.scene.state() in self.working_states,
        }
        return found[precondition.identifier]

    def discarded(self) -> set[object]:
        """Read the answers that the one discard names."""
        return {row[0] for row in self.rows("SELECT answer FROM discard_discarded_answers")}


@dataclass
class CancelAssignmentBinding(_AssignmentBinding):
    """The contract binding of cancel_assignment: an annotator who answered, and her assignment."""

    working_states: ClassVar[frozenset[AssignmentState]] = frozenset(
        {AssignmentState.ISSUED, AssignmentState.BEING_WORKED}
    )

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an annotator who took a batch and answered both its fields.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(AssignmentActScene.open(world))

    def arrange(self, clause: Clause) -> Call:
        """Arrange a cancellation that discards the answers on her list field.

        Every clause reads the same call, because the guards of Q5 to Q8 ask only that a field is
        named, and the clauses Q1 to Q4 hold whatever she names.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause
        arguments = {
            "coordinator": self.scene.coordinator,
            "assignment": self.scene.assignment,
            "reason": REASON,
            "discarded_fields": {self.scene.listed},
        }
        return Call(self.world.service, arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the act's records arrived.

        Args:
            clause: The postcondition.
            call: The call that the binding arranged.
            result: What the call returned.

        Returns:
            Whether it holds.
        """
        del call
        assert result is None
        named = set(self.scene.answers_on(self.scene.listed))
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(self.rows("SELECT id FROM cancellation")) == 1,
            "Q2": lambda: (
                self.rows("SELECT assignment FROM assignment_closing")
                == [(str(self.scene.assignment),)]
                and self.scene.state() is AssignmentState.CANCELLED
            ),
            "Q3": lambda: self.rows("SELECT closed_at FROM assignment_closing") == [(self.now(),)],
            "Q4": lambda: self.rows("SELECT reason FROM cancellation") == [(REASON,)],
            "Q5": lambda: len(self.rows("SELECT id FROM discard")) == 1,
            "Q6": lambda: bool(named) and self.discarded() == named,
            "Q7": lambda: self.rows("SELECT discarded_at FROM discard") == [(self.now(),)],
            "Q8": lambda: self.rows("SELECT reason FROM discard") == [(REASON,)],
        }
        if clause.identifier not in reads:
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return reads[clause.identifier]()


@dataclass
class DiscardAssignmentBinding(_AssignmentBinding):
    """The contract binding of discard_assignment_answers: a Complete assignment that answered."""

    working_states: ClassVar[frozenset[AssignmentState]] = frozenset({AssignmentState.COMPLETE})

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an annotator who answered both fields and ended her batch.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(AssignmentActScene.open(world, complete=True))

    def arrange(self, clause: Clause) -> Call:
        """Arrange the discard of the answers on her number field; the contract has no exception.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # Every clause of discard_assignment_answers reads the same discard.
        arguments = {
            "coordinator": self.scene.coordinator,
            "assignment": self.scene.assignment,
            "reason": DISCARD_REASON,
            "discarded_fields": {self.scene.number},
        }
        return Call(self.world.service, arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the discard arrived.

        Args:
            clause: The postcondition.
            call: The call that the binding arranged.
            result: What the call returned.

        Returns:
            Whether it holds.
        """
        del call
        assert result is None
        named = set(self.scene.answers_on(self.scene.number))
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(self.rows("SELECT id FROM discard")) == 1,
            "Q2": lambda: bool(named) and self.discarded() == named,
            "Q3": lambda: self.rows("SELECT discarded_at FROM discard") == [(self.now(),)],
            "Q4": lambda: self.rows("SELECT reason FROM discard") == [(DISCARD_REASON,)],
        }
        if clause.identifier not in reads:
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return reads[clause.identifier]()
