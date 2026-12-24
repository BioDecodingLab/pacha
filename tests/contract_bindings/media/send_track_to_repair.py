"""The contract binding of send_track_to_repair: a view of Olga's animal fails to open."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import TrackId
from tests.contract_bindings.media.repair_scene import (
    SECOND,
    fails,
    is_gone,
    open_scene,
    spoil,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene
from tests.support.waiting_clause import WaitingArguments

TRACK = TrackId(uuid.UUID(int=77))
"""The track of the animal that the view shows, an invented one."""


class ViewWorld:
    """A world whose second photo, a view of the animal, fails to open."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Break the view, or erase it for Q3, then give the call."""
        waits = clause.identifier == "Q3"
        if waits:
            self.scene.set_state(SECOND, FileState.ERASED, "foto antigua")
        else:
            spoil(self.scene, SECOND)
        world = self.scene.world
        arguments = {
            "member": world.shell.member,
            "track": TRACK,
            "medium": self.scene.medium(SECOND),
            "unsaved_choice": None,
        }
        return Call(
            world.service,
            WaitingArguments(arguments, "Q3 of send_track_to_repair", "M-ERASE")
            if waits
            else arguments,
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5: the member, the track, the view, the choice and a view that fails."""
        scene = self.scene
        return {
            "P1": call.arguments["member"] == scene.world.shell.member,
            "P2": call.arguments["track"] == TRACK,
            "P3": call.arguments["medium"] == scene.medium(SECOND),
            "P4": call.arguments["unsaved_choice"] is None,
            "P5": fails(scene, SECOND) or is_gone(scene, SECOND),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2: the view is unreadable since the time of the call."""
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
def open_world(folder: Path) -> Iterator[ViewWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield ViewWorld(scene)
