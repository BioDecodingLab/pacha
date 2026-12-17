"""The contract binding of list_refused_acts, read in the scene of the exchange queries.

The scene's refused acts are two answers of Iker's, in files 1 and 2 that his key signed in the
shared folder. The first to arrive came in file 1, stamped at 8:11, and the second in file 2,
stamped at 8:40, which the computer saw only at 9:00:30. The binding never calls the operation
under test (D-1047).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.enumerations import RefusedActReason, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import (
    FOLDER,
    IKER,
    IKER_KEY,
    STAMPED,
    at,
    member_exists,
    open_exchange_world,
)
from tests.support.founding import FoundingWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene of the exchange queries.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with open_exchange_world(
        folder, "coordinator", {"P1": member_exists, "P2": _coordinator_in_force}, _result
    ) as world:
        yield world


def _coordinator_in_force(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    person = PersonId(UUID(str(arguments["coordinator"])))
    with world.own.transaction() as connection:
        roles = MembershipRows(connection).roles_in_force(person, world.clock.now())
    return Role.COORDINATOR in roles


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    del world, arguments  # The scene gives the expected act.
    assert isinstance(result, list)
    files = [(act.record_file.folder, act.record_file.number) for act in result]
    return (
        [act.arrived_at for act in result] == [at(8, 11), STAMPED]
        and files == [(FOLDER, 1), (FOLDER, 2)]
        and all(
            act.author == IKER
            and act.computer_key == IKER_KEY == act.record_file.computer_key
            and act.reason is RefusedActReason.ACT_NOT_ALLOWED
            and act.record is not None
            for act in result
        )
    )
