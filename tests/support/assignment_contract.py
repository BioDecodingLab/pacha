"""The contract bindings of cancel_assignment, discard_assignment_answers and reassign_assignment.

Each world is an annotator who took a batch and answered its two fields (tests/support/
assignment_acts.py). A binding lands the act's records after the call, as the cloud store does,
since a closing counts only once its record arrives while the assignment still works (D-370).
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

from pacha.shared_kernel.enumerations import AssignmentState, PersonStatus, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import DISCARD_REASON, AssignmentActScene
from tests.support.batch_acts import REASON


@dataclass
class _AssignmentBinding:
    """What both bindings share: the scene, the snapshot and the readings of the rows."""

    scene: AssignmentActScene

    working_states: ClassVar[frozenset[AssignmentState]]
    """The states in which the command takes an assignment."""

    numbered: ClassVar[dict[str, str]]
    """The reading that each precondition of the command is about, by its number."""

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

    def readings(self, call: Call) -> dict[str, bool]:
        """Read what each precondition of the commands is about, before the call.

        Args:
            call: The call that the binding arranged.

        Returns:
            Whether the coordinator exists, the assignment exists, the batch asks every field
            named and the assignment is in a state that the command takes.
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
        return {
            "coordinator": arguments["coordinator"] in self.world.people.readings,
            "assignment": bool(
                self.world.rows(
                    "SELECT 1 FROM assignment WHERE id = ?", str(arguments["assignment"])
                )
            ),
            "asked": {str(field) for field in named} <= asked,
            "working": self.scene.state() in self.working_states,
        }

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The call that the binding arranged.

        Returns:
            Whether it holds; the commands number their preconditions apart, so the class names
            the reading that each number stands for.
        """
        return self.readings(call)[self.numbered[precondition.identifier]]

    def discarded(self) -> set[object]:
        """Read the answers that the one discard names."""
        return {row[0] for row in self.rows("SELECT answer FROM discard_discarded_answers")}


@dataclass
class CancelAssignmentBinding(_AssignmentBinding):
    """The contract binding of cancel_assignment: an annotator who answered, and her assignment."""

    working_states: ClassVar[frozenset[AssignmentState]] = frozenset(
        {AssignmentState.ISSUED, AssignmentState.BEING_WORKED}
    )
    numbered: ClassVar[dict[str, str]] = {
        "P1": "coordinator",
        "P2": "assignment",
        "P3": "asked",
        "P4": "working",
    }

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
    numbered: ClassVar[dict[str, str]] = {
        "P1": "coordinator",
        "P2": "assignment",
        "P3": "asked",
        "P4": "working",
    }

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


@dataclass
class ReassignAssignmentBinding(_AssignmentBinding):
    """The contract binding of reassign_assignment: a working annotator and a person to replace her.

    Attributes:
        replacement: The annotator whom the coordinator names in her place.
    """

    replacement: PersonId

    working_states: ClassVar[frozenset[AssignmentState]] = frozenset(
        {AssignmentState.ISSUED, AssignmentState.BEING_WORKED}
    )
    numbered: ClassVar[dict[str, str]] = {
        "P1": "coordinator",
        "P2": "assignment",
        "P3": "replacement",
        "P4": "asked",
        "P5": "working",
    }

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with an annotator who answered both fields and an annotator to replace her.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = AssignmentActScene.open(world)
            yield cls(scene, scene.act.scene.person("replacement", Role.ANNOTATOR))

    def readings(self, call: Call) -> dict[str, bool]:
        """Read what each precondition is about, and whether the person named exists.

        Args:
            call: The call that the binding arranged.

        Returns:
            The readings that both commands share, and whether the person named exists.
        """
        return {
            **super().readings(call),
            "replacement": call.arguments["new_holder"] in self.world.people.readings,
        }

    def arrange(self, clause: Clause) -> Call:
        """Arrange the replacement; an exception breaks one condition and leaves the others true.

        Every clause names her list field, since the guards of Q11 to Q14 ask only that a field is
        named, and the clauses Q1 to Q10 hold whatever she names.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        breaks = {
            "X1": self._she_is_inactive,
            "X2": self._she_holds_it,
            "X3": self._she_answered_everything,
            "X4": self._another_person_fills_the_last_place,
        }.get(clause.identifier)
        if breaks is not None:
            breaks()
        arguments = {
            "coordinator": self.scene.coordinator,
            "assignment": self.scene.assignment,
            "new_holder": self.replacement,
            "reason": REASON,
            "discarded_fields": {self.scene.listed},
        }
        return Call(self.world.service, arguments)

    def _she_is_inactive(self) -> None:
        self.world.people.give(self.replacement, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    def _she_holds_it(self) -> None:
        self.world.service.take_batch(self.replacement, self.scene.act.offer.batch)
        self.scene.act.land()

    def _she_answered_everything(self) -> None:
        for sequence in self.scene.act.offer.sequences:
            for field in (self.scene.listed, self.scene.number):
                self.scene.act.scene.seed_answer(self.replacement, sequence, field)

    def _another_person_fills_the_last_place(self) -> None:
        # With a limit of one person, the annotator who stays on the batch fills its only place,
        # and the replacement would be a second one (UC-07 E7).
        other = self.scene.act.scene.person("other annotator", Role.ANNOTATOR)
        self.world.service.take_batch(other, self.scene.act.offer.batch)
        self.scene.act.land()
        self.world.limits.allowed[self.scene.act.offer.batch] = 1

    def _new_assignment(self) -> list[tuple[object, ...]]:
        """Read the new assignment: its identifier, batch, holder, issuer and time of issue."""
        return self.rows(
            "SELECT a.id, b.batch, a.holder, a.assigned_by, a.issued_at FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ?",
            str(self.replacement),
        )

    def _from_new_assignment(self, column: int, expected: object) -> bool:
        new = self._new_assignment()
        return len(new) == 1 and new[0][column] == expected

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
        # Only the closing that a reassignment made, never another closing of the world.
        closing = "SELECT {} FROM assignment_closing x JOIN reassignment r ON r.id = x.id"
        new = self._new_assignment()
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(self.rows("SELECT id FROM reassignment")) == 1,
            "Q2": lambda: (
                self.rows(closing.format("x.assignment")) == [(str(self.scene.assignment),)]
                and self.scene.state() is AssignmentState.REASSIGNED
            ),
            "Q3": lambda: self.rows(closing.format("x.closed_at")) == [(self.now(),)],
            "Q4": lambda: self.rows("SELECT reason FROM reassignment") == [(REASON,)],
            "Q5": lambda: len(new) == 1,
            "Q6": lambda: self._from_new_assignment(1, str(self.scene.act.offer.batch)),
            "Q7": lambda: self._from_new_assignment(2, str(self.replacement)),
            "Q8": lambda: self._from_new_assignment(3, str(self.scene.coordinator)),
            "Q9": lambda: self._from_new_assignment(4, self.now()),
            "Q10": lambda: (
                len(new) == 1
                and self.rows("SELECT replacement FROM reassignment") == [(new[0][0],)]
            ),
            "Q11": lambda: len(self.rows("SELECT id FROM discard")) == 1,
            "Q12": lambda: bool(named) and self.discarded() == named,
            "Q13": lambda: self.rows("SELECT discarded_at FROM discard") == [(self.now(),)],
            "Q14": lambda: self.rows("SELECT reason FROM discard") == [(REASON,)],
        }
        if clause.identifier not in reads:
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return reads[clause.identifier]()
