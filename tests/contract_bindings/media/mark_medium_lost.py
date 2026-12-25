"""The contract binding of mark_medium_lost: a formatted card leaves a photo lost (UC-14 E13)."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media import restore_rows
from pacha.media.tables import MediaRow
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene, restore_scene_in

PHOTO = "IMG_0002.JPG"
"""The second photo of the card's first sequence, which the first photo keeps company."""

REASON = "tarjeta formateada"
"""The reason the coordinator gives, as UC-14 E13 shows it on screen."""


def _file_of(row: MediaRow) -> tuple[object, ...]:
    return (row.file_state, row.file_state_reason, row.file_state_since)


class LostWorld:
    """A world whose card has no backup and whose second photo became unreadable."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene, and the photo's file as the call finds it."""
        self.scene = scene
        self.before = _file_of(scene.row(PHOTO))

    def arrange(self, clause: Clause) -> Call:
        """Damage the photo, or erase it for Q5, and give the call; Q4 withdraws the sequence."""
        scene = self.scene
        if clause.identifier == "Q5":
            scene.set_state(PHOTO, FileState.ERASED, "foto antigua")
        else:
            scene.set_state(PHOTO, FileState.UNREADABLE, "no se abre")
        decision = (
            LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION
            if clause.identifier in {"Q4", "Q5"}
            else LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA
        )
        arguments = {
            "coordinator": scene.world.coordinator,
            "medium": scene.medium(PHOTO),
            "reason": REASON,
            "sequence_decision": decision,
        }
        self.before = _file_of(scene.row(PHOTO))
        return Call(scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the coordinator, the medium, a damaged file without a copy or one gone."""
        world = self.scene.world
        medium = call.arguments["medium"]
        with world.own.bound():
            found = restore_rows.find_medium(self.scene.medium(PHOTO))
            held = restore_rows.held_anywhere(MediaId(uuid.UUID(str(medium))))
        damaged = found is not None and found[1].file_state in {
            FileState.UNVERIFIED.value,
            FileState.UNREADABLE.value,
        }
        gone = found is not None and found[1].file_state in {
            FileState.IN_THE_RECYCLE_BIN.value,
            FileState.ERASED.value,
        }
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": found is not None and found[0].id == str(medium),
            "P3": gone or (damaged and not held),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q5: lost, with reason and time, or gone as before, and the withdrawal."""
        del call  # The scene names the photo that the call was about.
        row = self.scene.row(PHOTO)
        now = to_column(self.scene.world.shell.clock.now())
        return (
            result is None
            and {
                "Q1": row.file_state == FileState.LOST.value,
                "Q2": row.file_state_reason == REASON,
                "Q3": row.file_state_since == now,
                "Q4": bool(self.scene.sequence_of(PHOTO).withdrawn),
                "Q5": _file_of(row) == self.before
                and bool(self.scene.sequence_of(PHOTO).withdrawn),
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[LostWorld]:
    """Open a world in the folder."""
    with restore_scene_in(folder) as scene:
        yield LostWorld(scene)
