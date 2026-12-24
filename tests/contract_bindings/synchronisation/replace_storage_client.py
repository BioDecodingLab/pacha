"""The contract binding of replace_storage_client: a founded organisation and a new client.

The binding founds an organisation through the service itself, so the founding record, the
coordinator's key and her grant are the real ones, and then reads the clause in the module's rows
and the waiting records. The binding never calls the operation under test (D-1047).
"""

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import StorageClient
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ClientId, PersonId
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.records import CLIENT_RECORD
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import (
    DETAILS,
    NEW_CLIENT,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founding_world,
)


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose organisation is founded, in the folder of one arranged state.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founding_world(folder) as world:
        yield _Replacement(world)


class _Replacement:
    """The world of one replacement of a client."""

    def __init__(self, world: FoundingWorld) -> None:
        self._world = world
        self._founding_client: ClientId | None = None

    def arrange(self, clause: Clause) -> Call:
        """Found the organisation, let 30 days pass, and give the coordinator's call."""
        del clause  # The contract has no exception and no guard.
        world = self._world
        world.service.found_organisation(access(), PLACE, DETAILS)
        world.clock.advance(dt.timedelta(days=30))
        with world.own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            self._founding_client = None if founding is None else founding.client
            person = connection.execute('SELECT "id" FROM "person"').fetchone()[0]
        return Call(world.service, {"coordinator": PersonId(UUID(person)), "client": NEW_CLIENT})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        coordinator = call.arguments["coordinator"]
        client = call.arguments["client"]
        assert isinstance(coordinator, UUID)  # A NewType is no class, so the check reads its base.
        assert isinstance(client, StorageClient)
        with self._world.own.transaction() as connection:
            match precondition.identifier:
                case "P1":
                    row = connection.execute(
                        'SELECT 1 FROM "person" WHERE "id" = ?', (str(coordinator),)
                    ).fetchone()
                    return row is not None
                case "P2":
                    roles = MembershipRows(connection).roles_in_force(
                        PersonId(coordinator), self._world.clock.now()
                    )
                    return Role.COORDINATOR in roles
                case "P3":
                    # PACHA's check of the client belongs to get_client_check, which the
                    # provider's adapter will serve; the binding states the part it can read.
                    return client.client_id != ""
        message = f"replace_storage_client has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the new client is current, and the founding record is as it was."""
        del clause, result  # The only postcondition is Q1, and the operation returns nothing.
        client = call.arguments["client"]
        assert isinstance(client, StorageClient)
        world = self._world
        with world.own.transaction() as connection:
            rows = MembershipRows(connection)
            founding = rows.founding_record()
            in_force = ClientRows(connection).in_force()
            replaced = in_force is not None and in_force.client_id == client.client_id
        waiting = [r for r in world.outbox.records_for(SHARED) if r.type == CLIENT_RECORD]
        return (
            replaced
            and founding is not None
            and founding.client == self._founding_client
            and len(waiting) == 1
            and waiting[0].superseded_record is None
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()
