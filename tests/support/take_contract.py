"""The contract binding of take_batch: it arranges each clause and reads it back from the rows.

The world is a batch on offer, cut by a coordinator through the commands of UC-06, and an
annotator who may take it. Each exception clause breaks one condition of the contract and leaves
the others true, and each postcondition is read from the rows that the subscriber derived from the
take's record (tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import ROOM_FLOOR_BYTES
from pacha.shared_kernel.enumerations import AssignmentKind, PersonStatus, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PartitionLockId, PersonId
from pacha.shared_kernel.records import new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.take import Offer, Scene

_MEDIA_BYTES: Final = 1_000_000
_GIB: Final = 1024**3


@dataclass
class TakeBatchBinding:
    """The contract binding of take_batch.

    Attributes:
        scene: The world, with the people it made.
        holder: The annotator who takes the batch.
        offer: The batch on offer.
    """

    scene: Scene
    holder: PersonId
    offer: Offer

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with a batch on offer, and close it at the end of the with block.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            scene = Scene(world)
            holder = scene.person("holder", Role.ANNOTATOR)
            offer = scene.annotation_batch()
            world.media.sizes[offer.batch] = _MEDIA_BYTES
            yield cls(scene, holder, offer)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, any other clause breaks none.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        breaks = {
            "X1": self._she_answered_everything,
            "X2": self._she_is_inactive,
            "X3": self._the_media_do_not_fit,
            "X4": self._a_lock_covers_the_batch,
        }.get(clause.identifier)
        if breaks is not None:
            breaks()
        return Call(self.world.service, {"holder": self.holder, "batch": self.offer.batch})

    def _she_answered_everything(self) -> None:
        for sequence in self.offer.sequences:
            for observation_field in self.offer.fields:
                self.scene.seed_answer(self.holder, sequence, observation_field)

    def _she_is_inactive(self) -> None:
        self.world.people.give(self.holder, Role.ANNOTATOR, status=PersonStatus.INACTIVE)

    def _the_media_do_not_fit(self) -> None:
        # 3 GiB free leave 1 GiB above the floor, so 4 GiB of media do not fit (UC-01 E5).
        self.world.media.sizes[self.offer.batch] = 4 * _GIB
        self.world.store.free = ROOM_FLOOR_BYTES + _GIB

    def _a_lock_covers_the_batch(self) -> None:
        # Another coordinator locks the level of the batch to change it (UC-06 V2, UC-01 E7).
        scope = station_scope(self.offer.station)
        self.world.cover(scope, *self.offer.sequences)
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(PersonId(uuid.uuid4()), lock, scope)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call  # The binding keeps the call's arguments.
        found = precondition.identifier
        if found == "P1":
            return self.holder in self.world.people.readings
        if found == "P2":
            return bool(self.world.rows("SELECT 1 FROM batch WHERE id = ?", str(self.offer.batch)))
        if found == "P3":
            return not self.world.rows(
                "SELECT 1 FROM assignment WHERE holder = ? AND kind = ?"
                " AND state IN ('Issued', 'Being worked')",
                str(self.holder),
                AssignmentKind.ANNOTATION.value,
            )
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        del call
        assert result is None
        rows = self.world.rows(
            "SELECT a.holder, a.assigned_by, a.issued_at, b.batch FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE a.holder = ?",
            str(self.holder),
        )
        found = clause.identifier
        if found == "Q1":
            return len(rows) == 1
        if len(rows) != 1:
            return False
        holder, assigned_by, issued_at, batch = rows[0]
        if found == "Q2":
            return batch == str(self.offer.batch)
        if found == "Q3":
            return holder == str(self.holder)
        if found == "Q4":
            return assigned_by == str(self.holder)
        if found == "Q5":
            now = self.world.clock.now().astimezone(dt.UTC)
            return issued_at == now.isoformat(timespec="microseconds")
        message = f"no binding reads the postcondition {found}"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
