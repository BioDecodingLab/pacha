"""The contract binding of change_file_state: a coordinator restores a photo from «Papelera»."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media import restore_rows
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene, restore_scene_in

PHOTO: Final = "IMG_0002.JPG"
"""The photo of the act, whose file did not open before a coordinator sent it to the bin."""

REASON: Final = "solicitud de la persona fotografiada"
"""The reason of the erasure, as UC-10 V7 shows it on screen."""


class StateWorld:
    """A world whose second photo waits in «Papelera» for Q1, and is in use for the rest."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Give a restore for Q1, whose state only the bin's history knows, and else an erasure."""
        world, medium = self.scene.world, self.scene.medium(PHOTO)
        selection = MediaSelection(media=frozenset({medium}), card=None, deployment=None)
        state, reason = FileState.ERASED, REASON
        self.scene.set_state(PHOTO, FileState.UNREADABLE)
        if clause.identifier == "Q1":
            world.shell.later()
            world.service.change_file_state(
                world.coordinator, selection, FileState.IN_THE_RECYCLE_BIN, "foto antigua"
            )
            state = FileState.AVAILABLE
        world.shell.later()
        return Call(
            world.service,
            {
                "coordinator": world.coordinator,
                "media": selection,
                "state": state,
                "reason": None if state is FileState.AVAILABLE else reason,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4: the coordinator, the photo, the change and the reason."""
        world = self.scene.world
        with world.own.bound():
            found = restore_rows.find_medium(self.scene.medium(PHOTO))
        present = None if found is None else found[1].file_state
        restores = call.arguments["state"] is FileState.AVAILABLE
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": found is not None,
            "P3": present
            == (FileState.IN_THE_RECYCLE_BIN if restores else FileState.UNREADABLE).value,
            "P4": (call.arguments["reason"] is None) == restores,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q3: the state before the bin, the reason, and the time of the act."""
        del call  # The scene names the photo that the call was about.
        row = self.scene.row(PHOTO)
        now = to_column(self.scene.world.shell.clock.now())
        return (
            result is None
            and {
                "Q1": row.file_state == FileState.UNREADABLE.value,
                "Q2": (row.file_state, row.file_state_reason) == (FileState.ERASED.value, REASON),
                "Q3": row.file_state_since == now,
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[StateWorld]:
    """Open a world in the folder."""
    with restore_scene_in(folder) as scene:
        yield StateWorld(scene)
