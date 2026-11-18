"""The contract binding of get_join_code: the code of an organisation just founded on Google Drive.

The binding founds the organisation through the service, then reads the code against the client
the founder brought and the outbox's own fingerprint of the founding record's line.
The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import JoinCodeContent, read_join_code
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import (
    CLIENT,
    FoundingWorld,
    founder_id,
    founding_world,
    waiting_fingerprint_of_founding,
)
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer that founds an organisation when the test arranges its call.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda founded: {"coordinator": founder_id(founded)},
            preconditions={"P1": _person_exists, "P2": _holds_the_coordinator_role},
            result=_the_code_of_the_organisation,
            founded=True,
        )


def _person_exists(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "person" WHERE "id" = ?', (str(arguments["coordinator"]),)
    ).fetchone()
    return bool(row[0])


def _holds_the_coordinator_role(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    person = PersonId(UUID(str(arguments["coordinator"])))
    now = world.clock.now()
    with world.own.transaction() as connection:
        return Role.COORDINATOR in MembershipRows(connection).roles_in_force(person, now)


def _the_code_of_the_organisation(
    world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    assert isinstance(result, str)
    return read_join_code(result) == JoinCodeContent(
        client_id=CLIENT.client_id,
        secret=CLIENT.secret,
        founding_fingerprint=Fingerprint(waiting_fingerprint_of_founding(world)),
    )
