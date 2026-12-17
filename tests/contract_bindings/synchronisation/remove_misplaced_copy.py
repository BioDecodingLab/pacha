"""The contract binding of remove_misplaced_copy: a coordinator's computer removes a copy.

Someone copied file 1 of the coordinators' folder into the shared folder, and Lena's computer
received the copy before her coordinator role arrived (UC-10 E22). The binding never calls the
operation: the contract test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import FolderKind, Role
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.incoming import OTHER_FOLDER
from pacha.synchronisation.misplaced_copies import has_wider_readers
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.exchange_world import PERSON
from tests.support.misplaced_copy import COORDINATORS, KINDS, MisplacedScene, copy_found
from tests.support.store_room import grant_role


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open Lena's computer, a coordinator's, with the copy found in the shared folder.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with copy_found(folder) as scene:
        grant_role(scene.lena.own, PERSON, Role.COORDINATOR)
        yield _Removing(scene)


class _Removing:
    """The world of a coordinator's computer that removes a copy, as the contract test reads it."""

    def __init__(self, scene: MisplacedScene) -> None:
        self._scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        scene = self._scene
        arguments = {
            "coordinator": PERSON,
            "misplaced_copy": scene.copy,
            "found_in": FolderKind.SHARED_FOLDER,
        }
        return Call(scene.lena.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        scene = self._scene
        rows = MembershipRows(scene.lena.own.connection)
        roles = rows.roles_in_force(PERSON, scene.world.clock.now())
        if precondition.identifier == "P1":
            return call.arguments["coordinator"] == PERSON and bool(roles)
        if precondition.identifier == "P2":
            # The arrival check found the copy in the listing of the shared folder.
            row = ExchangeStore(scene.lena.own).file_at(scene.path)
            return (
                scene.path in scene.world.store.files
                and row is not None
                and row.reason == OTHER_FOLDER
                and (row.key, row.folder, row.number)
                == (scene.copy.computer_key, scene.copy.folder, scene.copy.number)
            )
        if precondition.identifier == "P3":
            found_in = call.arguments["found_in"]
            named = KINDS[scene.copy.folder]
            return isinstance(found_in, FolderKind) and has_wider_readers(found_in, named)
        if precondition.identifier == "P4":
            return Role.COORDINATOR in roles
        message = f"remove_misplaced_copy has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the cloud store and from the record that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        scene = self._scene
        if clause.identifier == "Q1":
            return scene.path not in scene.world.store.files
        if clause.identifier != "Q2":
            message = f"remove_misplaced_copy has no postcondition {clause.identifier}"
            raise ValueError(message)
        (record,) = [
            record
            for record in scene.lena.outbox.records_for(COORDINATORS)
            if record.type == MISPLACED_COPY_REMOVAL
        ]
        return record.author == PERSON and record.body == {
            "computer_key": scene.copy.computer_key,
            "folder": scene.copy.folder,
            "number": scene.copy.number,
            "found_in": FolderKind.SHARED_FOLDER.value,
        }

    def snapshot(self) -> bytes:
        """Digest the computers' files, the waiting records and the cloud store."""
        return self._scene.world.digest()
