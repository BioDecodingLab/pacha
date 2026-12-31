"""The contract binding of decide_late_acts: the founder counts two late acts of Iker's."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.enumerations import FolderKind, LateActsChoice
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.late_counts import count_decided
from pacha.synchronisation.records import LATE_ACTS_DECISION, LateActsDecisionBody, read_body
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.exchange_queries import at
from tests.support.founding import SHARED, FoundingWorld
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.late_list import LATE, arrange_late_acts, coordinator_in_force
from tests.support.people import founded_world


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founded_world(folder) as (world, founder):
        arrange_late_acts(world)
        arguments = {
            "coordinator": founder,
            "records": {record.identifier for record in LATE},
            "choice": LateActsChoice.COUNT,
        }
        yield _Deciding(world, Call(world.service, arguments))


@dataclass
class _Deciding:
    """The world of a coordinator who counts a group of late acts."""

    world: FoundingWorld
    call: Call

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause
        return self.call

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read the coordinator's role, or the refusals that a coordinator may count."""
        if precondition.identifier == "P1":
            return coordinator_in_force(self.world, call.arguments)
        rows = self.world.own.connection.execute(
            "SELECT id FROM refused_act WHERE coordinator_may_count = 1"
        )
        return {row[0] for row in rows} == {str(record.identifier) for record in LATE}

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the one decision that waits, and land it to read what counts from its arrival."""
        del result
        decision = self._decision()
        if clause.identifier == "Q1":
            body = read_body(LateActsDecisionBody, decision)
            return (
                decision.author == call.arguments["coordinator"]
                and set(body.records) == call.arguments["records"]
                and body.choice is LateActsChoice.COUNT
                and body.folder is FolderKind.SHARED_FOLDER
            )
        arrived = at(10, 20)
        keep_arrived_in_file(self.world.own, decision, decision.key, arrived_at=arrived)
        with self.world.own.transaction() as connection:
            count_decided(connection)
            found = connection.execute(
                "SELECT late_count.id, counted_from, verdict FROM late_count"
                " JOIN record ON record.id = late_count.id"
            ).fetchall()
        return {tuple(row) for row in found} == {
            (str(record.identifier), to_column(arrived), Verdict.COUNTS.value) for record in LATE
        }

    def snapshot(self) -> bytes:
        """Digest the founder's file, the waiting records, the cloud store and the secure store."""
        return self.world.snapshot()

    def _decision(self) -> Record:
        waiting = self.world.outbox.records_for(SHARED)
        (decision,) = [record for record in waiting if record.type == LATE_ACTS_DECISION]
        return decision
