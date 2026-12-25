"""The contract binding of get_late_acts_effect: a late answer would make a field Final.

The scene holds a field that two annotators answered alike. A third answered it too, and her answer
arrived after she had handed her batch back, so the field would become Final if it counted.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.dtos import RuleEffect
from pacha.shared_kernel.enumerations import FieldState, NotCountedReason
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.late_answers import LateAnswerScene


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the scene in a folder of the test's own.

    Args:
        folder: The folder.

    Yields:
        The world.
    """
    with LateAnswerScene.open(folder) as scene:
        yield _Previewing(scene)


@dataclass
class _Previewing:
    """The world of a coordinator who reads what a late answer would change."""

    scene: LateAnswerScene

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause
        arguments = {"coordinator": self.scene.coordinator, "records": {self.scene.late}}
        return Call(self.scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read the coordinator's role, or the reason that keeps the answer from counting."""
        if precondition.identifier == "P1":
            person = PersonId(uuid.UUID(str(call.arguments["coordinator"])))
            return person in self.scene.world.people.readings
        return self.scene.verdict() == (0, NotCountedReason.ASSIGNMENT_CLOSED.value)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the one field that would become Final, which the file still holds Open."""
        del clause, call
        assert isinstance(result, RuleEffect)
        (moved,) = result.becoming_final
        return (
            (moved.sequence, moved.field) == (self.scene.sequence, self.scene.field)
            and result.leaving_final == ()
            and self.scene.state() is not FieldState.FINAL
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, which the preview leaves as it was."""
        return str(database_digest(self.scene.world.own.connection)).encode()
