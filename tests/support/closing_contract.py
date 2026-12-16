"""The contract bindings of hand_back_assignment and hand_back_overdue_assignments.

Each world is a specialist named on a review batch with a time limit (tests/support/closings.py).
A binding lands the act's records after the call, as the cloud store does, since a hand-back
counts only once its record arrives while the assignment still works (D-370). Each postcondition
is read from the rows that the subscriber derived (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.enumerations import HandBackReason
from pacha.shared_kernel.files import database_digest, to_column
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.closings import NOTE, ClosingScene


@dataclass
class _HandBackBinding:
    """What both bindings share: the scene, the snapshot and the reading of the closing's row."""

    scene: ClosingScene

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()

    def read(self, clause: Clause, expected: dict[str, Callable[[], bool]]) -> bool:
        """Land the act's records and read the postcondition that the clause names.

        Args:
            clause: The postcondition.
            expected: The reading of each postcondition.

        Returns:
            Whether the postcondition holds.
        """
        self.scene.land()
        if clause.identifier not in expected:
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        return expected[clause.identifier]()

    def column(self, position: int) -> list[object]:
        """Read one column of the closing rows: the record, the moment, the reason or the note.

        Args:
            position: The column's position: 0 the record, 1 the moment, 2 the reason, 3 the note.

        Returns:
            The column's value in each closing row of her assignment.
        """
        return [row[position] for row in self.scene.closings()]

    def closes_her_assignment(self) -> bool:
        """Tell whether one closing names her assignment and moved it to Handed back."""
        named = self.world.rows("SELECT assignment FROM assignment_closing")
        return named == [(str(self.scene.assignment),)] and self.scene.state() == "Handed back"


@dataclass
class HandBackAssignmentBinding(_HandBackBinding):
    """The contract binding of hand_back_assignment: the specialist hands back her review batch."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world where a specialist holds a review batch.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(ClosingScene.open(world))

    def arrange(self, clause: Clause) -> Call:
        """Arrange her hand-back with a note; X1 lands an earlier hand-back of hers first.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        if clause.identifier == "X1":
            # Her other computer handed the batch back first (UC-05 E2).
            self.scene.hand_back(HandBackReason.TOO_HARD)
            self.scene.land()
        arguments = {
            "holder": self.scene.holder,
            "assignment": self.scene.assignment,
            "reason": HandBackReason.NO_TIME,
            "note": NOTE,
        }
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The call that the binding arranged.

        Returns:
            Whether it holds.
        """
        arguments = call.arguments
        holders = self.world.rows(
            "SELECT holder FROM assignment WHERE id = ?", str(arguments["assignment"])
        )
        found = {
            "P1": arguments["holder"] in self.world.people.readings,
            "P2": bool(holders),
            "P3": holders == [(str(arguments["holder"]),)],
            "P4": arguments["reason"] is not HandBackReason.ANOTHER_REASON
            or bool(arguments["note"]),
        }
        return found[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the hand-back arrived.

        Args:
            clause: The postcondition.
            call: The call that the binding arranged.
            result: What the call returned.

        Returns:
            Whether it holds.
        """
        del call
        assert result is None
        made_at = to_column(self.world.clock.now())
        return self.read(
            clause,
            {
                "Q1": lambda: len(self.column(0)) == 1,
                "Q2": self.closes_her_assignment,
                "Q3": lambda: self.column(1) == [made_at],
                "Q4": lambda: self.column(2) == [HandBackReason.NO_TIME.value],
                "Q5": lambda: self.column(3) == [NOTE],
            },
        )


@dataclass
class HandBackOverdueBinding(_HandBackBinding):
    """The contract binding of hand_back_overdue_assignments: PACHA hands back at the limit."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world where the coordinator's computer reads the specialist's time limit.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = ClosingScene.open(world)
            # Her laptop is offline, so the coordinator's computer hands back (UC-05 V4).
            scene.this_computer_belongs_to(scene.coordinator)
            yield cls(scene)

    def arrange(self, clause: Clause) -> Call:
        """Move the trusted clock one second past her time limit, and pass that time.

        Args:
            clause: The clause to arrange; every clause reads the same hand-back.

        Returns:
            The service and the arguments of the call.
        """
        del clause
        now = self.scene.overdue_at(dt.timedelta(seconds=1))
        return Call(self.world.service, {"now": now})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether P1 holds: the moment passed is the trusted clock's time.

        Args:
            precondition: The precondition.
            call: The call that the binding arranged.

        Returns:
            Whether it holds.
        """
        assert precondition.identifier == "P1"
        return call.arguments["now"] == self.world.clock.now()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the hand-back arrived.

        Args:
            clause: The postcondition.
            call: The call that the binding arranged.
            result: What the call returned.

        Returns:
            Whether it holds.
        """
        assert result is None
        now = to_column(call.arguments["now"])
        return self.read(
            clause,
            {
                "Q1": lambda: len(self.column(0)) == 1,
                "Q2": self.closes_her_assignment,
                "Q3": lambda: self.column(1) == [now],
                "Q4": lambda: self.column(2) == [HandBackReason.HER_TIME_RAN_OUT.value],
            },
        )
