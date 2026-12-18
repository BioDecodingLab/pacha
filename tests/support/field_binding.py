"""What the contract bindings of the observation fields share: a founded organisation and a digest.

A binding arranges each clause in a fresh world and reads the clause back from the rows that the
module's subscriber derived from the records (tests/contracts/operations/contract.py). The three
bindings of the acts on readers and the two of a merge and a split open the same world, compare the
same digest and land the same acts, so one base holds them (UC-43).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.contracts.operations.contract import Call
from tests.support.fields import FieldScene


@dataclass
class FieldBinding:
    """A founded organisation with its expert and its coordinator.

    Attributes:
        scene: The founded organisation.
    """

    scene: FieldScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation in a folder of the test's own."""
        with FieldScene.open(folder) as scene:
            yield cls(scene)

    def snapshot(self) -> bytes:
        """Digest the module's file with the count of the acts that the outbox took."""
        world = self.scene.world
        return f"{database_digest(world.own.connection)}/{len(world.outbox.appended)}".encode()

    def field_of(self, call: Call) -> ObservationFieldId:
        """Give the field that the call names."""
        found = call.arguments["field"]
        assert isinstance(found, uuid.UUID)  # A NewType is no class, so the check reads the base.
        return ObservationFieldId(found)

    def land(self) -> None:
        """Land every act of the world as the cloud store hands it to the module."""
        self.scene.world.arrive(*self.scene.acts_from())
