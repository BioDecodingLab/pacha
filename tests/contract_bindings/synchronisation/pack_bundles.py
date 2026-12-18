"""The contract binding of pack_bundles: a coordinator's computer packs last week's files.

Greta's computer sent one record file a day for a week, and Monday has come (UC-10 V4). The
binding never calls the operation: the contract test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import Role
from pacha.synchronisation.domain import BundleHash
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.bundles import bundle_bodies, bundle_world, coordinator, send_days
from tests.support.exchange_world import PERSON, Computer, World


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open Greta's computer, a coordinator's, with a past week of files not yet bundled.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with bundle_world(folder) as (world, _):
        greta = coordinator(world, "greta")
        sent = send_days(world, greta, 7)
        yield _Packing(world, greta, sent)


class _Packing:
    """The world of a coordinator's computer that packs, as the contract test reads it."""

    def __init__(self, world: World, greta: Computer, sent: list[str]) -> None:
        self._world = world
        self._greta = greta
        self._sent = sent

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        return Call(self._greta.service, {"coordinator": PERSON})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        rows = MembershipRows(self._greta.own.connection)
        roles = rows.roles_in_force(PERSON, self._world.clock.now())
        if precondition.identifier == "P1":
            return call.arguments["coordinator"] == PERSON and bool(roles)
        if precondition.identifier == "P2":
            return Role.COORDINATOR in roles
        message = f"pack_bundles has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 from the cloud store and from the Bundle record that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"pack_bundles has no postcondition {clause.identifier}"
            raise ValueError(message)
        (body,) = bundle_bodies(self._greta)
        stored = self._world.store.files.get(body.path)
        return (
            stored is not None
            and BundleHash.of(stored).digest == body.hash
            and [f"shared/{file.path}" for file in body.files] == self._sent
        )

    def snapshot(self) -> bytes:
        """Digest the computers' files, the waiting records and the cloud store."""
        return self._world.digest()
