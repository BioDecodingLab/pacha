"""The contract binding of send_sequence_to_repair: a photo of Nora's sequence fails to open."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import UnsavedWork
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from tests.contract_bindings.media.repair_scene import (
    FIRST,
    SECOND,
    fails,
    is_gone,
    open_scene,
    sequence_of,
    spoil,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene
from tests.support.waiting_clause import WaitingArguments

NO_WORK = UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
"""The work that Nora had done, which names no track and no medium."""


class RepairWorld:
    """A world whose second photo fails to open."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Break the second photo, or erase it for Q3, then give the call."""
        waits = clause.identifier == "Q3"
        if waits:
            self.scene.set_state(SECOND, FileState.ERASED, "foto antigua")
        else:
            spoil(self.scene, SECOND)
        world = self.scene.world
        arguments = {
            "member": world.shell.member,
            "sequence": sequence_of(self.scene, FIRST),
            "unsaved_work": NO_WORK,
        }
        return Call(
            world.service,
            WaitingArguments(arguments, "Q3 of send_sequence_to_repair", "M-ERASE")
            if waits
            else arguments,
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4: the member, the sequence, the work and a photo that fails or is gone."""
        scene = self.scene
        return {
            "P1": call.arguments["member"] == scene.world.shell.member,
            "P2": call.arguments["sequence"] == sequence_of(scene, FIRST),
            "P3": not NO_WORK.tracks and not NO_WORK.track_answers,
            "P4": fails(scene, SECOND) or is_gone(scene, SECOND),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2: the photo that failed is unreadable since the time of the call."""
        del call
        row = self.scene.row(SECOND)
        now = to_column(self.scene.world.shell.clock.now())
        return (
            result is None
            and {
                "Q1": row.file_state == FileState.UNREADABLE.value,
                "Q2": row.file_state_since == now,
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[RepairWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield RepairWorld(scene)
