"""The contract binding of remove_sequence_from_batch: both photos of Nora's sequence are gone."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import BatchId
from tests.contract_bindings.media.repair_scene import (
    FIRST,
    SECOND,
    is_gone,
    open_scene,
    sequence_of,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.media import FakeAssignments
from tests.support.restores import RestoreScene

BATCH = BatchId(uuid.UUID(int=51))
"""Nora's batch, which holds the sequence."""


class GoneWorld:
    """A world whose first sequence holds two photos, one in «Papelera» and one erased."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Send one photo to «Papelera», erase the other, and open Nora's assignment."""
        del clause
        scene = self.scene
        scene.set_state(FIRST, FileState.IN_THE_RECYCLE_BIN)
        scene.set_state(SECOND, FileState.ERASED)
        sequence = sequence_of(scene, FIRST)
        member = scene.world.shell.member
        assignments = self._assignments()
        assignments.open.add((member, BATCH))
        assignments.batches[BATCH] = {sequence}
        return Call(scene.world.service, {"annotator": member, "sequence": sequence})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4: the annotator, the sequence, its gone photos and her open batch."""
        scene = self.scene
        assignments = self._assignments()
        sequence = sequence_of(scene, FIRST)
        member = call.arguments["annotator"]
        return {
            "P1": member == scene.world.shell.member,
            "P2": call.arguments["sequence"] == sequence,
            "P3": is_gone(scene, FIRST) and is_gone(scene, SECOND),
            "P4": (member, BATCH) in assignments.open
            and sequence in assignments.sequences_of(BATCH),
        }[precondition.identifier]

    def _assignments(self) -> FakeAssignments:
        """Give the fake of Annotation's takes and batches that the world's service reads."""
        assignments = self.scene.world.ports.assignments
        assert isinstance(assignments, FakeAssignments)
        return assignments

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the sequence is withdrawn from annotation."""
        del clause, call
        return result is None and bool(self.scene.sequence_of(FIRST).withdrawn)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[GoneWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield GoneWorld(scene)
