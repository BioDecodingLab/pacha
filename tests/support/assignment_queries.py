"""The contract bindings of the queries that read an assignment: its closing and its hand-back.

Each world is an annotator who took a batch and answered its two fields
(tests/support/assignment_acts.py). A binding arranges the state that a clause needs, hands the
act's records to the module as the cloud store does, and reads each result against the rows that
the subscriber derived (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import AssignmentFilter, BatchHistory, ClosingView
from pacha.shared_kernel.enumerations import AssignmentState, HandBackReason, ReadBy
from pacha.shared_kernel.files import database_digest
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene

SPACE: Final = 7_340_032
"""The bytes of the batch's media that the world's local store holds."""

_ARGUMENTS: Final = {
    "get_assignment_closing": ("holder", "assignment"),
    "get_hand_back_preview": ("holder", "assignment"),
    "get_hand_back_result": ("holder", "assignment"),
}


@dataclass
class AssignmentQueryBinding:
    """The contract binding of the five queries that read assignments.

    Attributes:
        operation: The query under test.
        scene: The annotator, her assignment and the records landed.
    """

    operation: str
    scene: AssignmentActScene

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
                yield cls(operation, AssignmentActScene.open(world))

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the clause needs, and give the call.

        Args:
            clause: The clause. X1 of the preview completes her assignment; X2 hands it back.

        Returns:
            The service and the query's arguments.
        """
        scene = self.scene
        closes = self.operation in {"get_assignment_closing", "get_hand_back_result"}
        if clause.identifier == "X1":
            self.world.service.end_batch(scene.holder, scene.assignment)
        elif clause.identifier == "X2" or closes or self.operation == "list_batch_histories":
            scene.hand_back()
        if self.operation == "get_hand_back_result":
            self.world.media.local[scene.act.offer.batch] = SPACE
        scene.act.land()
        return Call(self.world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        scene = self.scene
        if self.operation in _ARGUMENTS:
            return {"holder": scene.holder, "assignment": scene.assignment}
        return {
            "coordinator": scene.coordinator,
            "filter": AssignmentFilter(
                read_by=ReadBy.PERSON, batch=None, person=None, state=None, period=None
            ),
        }

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        arguments = call.arguments
        if precondition.identifier == "P1":
            person = arguments.get("holder", arguments.get("coordinator"))
            return person in self.world.people.readings
        if precondition.param == "filter" or "assignment" not in arguments:
            return True
        found = self.world.rows(
            "SELECT holder FROM assignment WHERE id = ?", str(arguments["assignment"])
        )
        if precondition.identifier == "P2":
            return bool(found)
        return bool(found) and str(found[0][0]) == str(arguments["holder"])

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
        checks: dict[str, Callable[[object], bool]] = {
            "get_assignment_closing": self._closing_holds,
            "get_hand_back_preview": lambda r: (
                getattr(r, "answered", None) == 1
                and getattr(r, "open_sequence", 0) is None
                and getattr(r, "set_aside", None) == ()
                and getattr(r, "outbox_warning", None) is False
                and HandBackReason.HER_TIME_RAN_OUT not in getattr(r, "reasons", ())
                and HandBackReason.NO_TIME in getattr(r, "reasons", ())
            ),
            "get_hand_back_result": lambda r: (
                getattr(r, "state", None) is AssignmentState.HANDED_BACK
                and getattr(r, "answers_kept", None) == 2
                and getattr(r, "space_freed", None) == SPACE
                and getattr(r, "batch_on_offer", None) is self._on_offer()
            ),
            "list_assignments": lambda r: (
                isinstance(r, list)
                and [row.state for row in r] == [AssignmentState.BEING_WORKED]
                and [row.progress.answered for row in r] == [1]
            ),
            "list_batch_histories": self._histories_hold,
        }
        return checks[self.operation](result)

    def _closing_holds(self, result: object) -> bool:
        stored = self.world.rows("SELECT closed_at FROM assignment_closing")
        return (
            isinstance(result, ClosingView)
            and result.state is AssignmentState.HANDED_BACK
            and result.reason == HandBackReason.NO_TIME.value
            and result.closed_at == dt.datetime.fromisoformat(str(stored[0][0]))
        )

    def _histories_hold(self, result: object) -> bool:
        return (
            isinstance(result, list)
            and len(result) == 1
            and isinstance(result[0], BatchHistory)
            and [h.reason for h in result[0].hand_backs] == [HandBackReason.NO_TIME]
        )

    def _on_offer(self) -> bool:
        rows = self.world.rows("SELECT on_offer FROM batch")
        return bool(rows[0][0])

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the kept work."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(len(self.world.work.field_work)).encode())
        return digest.digest()
