"""The contract bindings of the two queries that read a batch change: its result and its preview.

The result's world is a batch that an annotator took and a coordinator cancelled; the preview's
world is a batch that nobody holds. A binding lands the act's records after the call, as the cloud
store does, since an act shows only once its records arrived as the earliest (D-370)
(tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import hashlib
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.enumerations import AnswerDisposition, BatchState, ChangeKind
from pacha.shared_kernel.files import database_digest
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.batch_acts import REASON, ActScene, batch_change


@dataclass
class ChangeQueryBinding:
    """The contract binding of get_batch_change_result and list_batches_after_change.

    Attributes:
        operation: The query under test.
        act: The coordinator's scene of one batch.
    """

    operation: str
    act: ActScene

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
                held = operation == "get_batch_change_result"
                act = (
                    ActScene.taken(world, sequences=2) if held else ActScene.cut(world, sequences=3)
                )
                # The summary of a batch reads the facts of its sequences, which the test gives.
                give_facts(world, act.offer.sequences)
                yield cls(operation, act)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.act.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the query reads, and give its call.

        Args:
            clause: The clause; every clause of these queries reads the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        batch = self.act.offer.batch
        if self.operation == "get_batch_change_result":
            self.world.service.cancel_batch(
                self.act.coordinator, batch, REASON, AnswerDisposition.KEEP
            )
            self.act.land()
            return Call(self.world.service, {"coordinator": self.act.coordinator, "batch": batch})
        sequences = self.act.offer.sequences
        change = batch_change(ChangeKind.SPLIT, (batch,), parts=(sequences[:2], sequences[2:]))
        return Call(self.world.service, {"coordinator": self.act.coordinator, "change": change})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        del call
        if precondition.param == "coordinator":
            return self.act.coordinator in self.world.people.readings
        if precondition.identifier == "P2":
            return bool(
                self.world.rows("SELECT 1 FROM batch WHERE id = ?", str(self.act.offer.batch))
            )
        # P3 of the preview: nobody holds the batch and it has no answers.
        return not self.world.rows("SELECT 1 FROM batch_assignment") and not self.world.rows(
            "SELECT 1 FROM answer"
        )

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
        if self.operation == "get_batch_change_result":
            return (
                getattr(result, "counted", None) is True
                and getattr(result, "earlier_act", 0) is None
                and [each.state for each in getattr(result, "batches", ())]
                == [BatchState.CANCELLED]
                and len(getattr(result, "assignments_closed", ())) == 1
                and getattr(result, "answers_discarded", None) == 0
            )
        return (
            isinstance(result, list)
            and [each.sequences for each in result] == [2, 1]
            and all(each.state is BatchState.OPEN for each in result)
            and len({each.code for each in result}) == 2
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
