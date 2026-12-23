"""The contract binding of get_storage_client: the client of a founding on Google Drive.

The binding founds the organisation through the service, then reads the result against the client
that the founder brought, whose secret no field may hold (D-772).
The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import ClientInForce
from pacha.shared_kernel.enumerations import Role, StorageKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import CLIENT, FoundingWorld, founder_id, founding_world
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
            result=_the_client_in_force_without_its_secret,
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


def _the_client_in_force_without_its_secret(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    assert isinstance(result, ClientInForce)
    assert CLIENT.secret is not None, "the founder brought a secret, which the result leaves out"
    in_force = ClientInForce(
        storage=StorageKind.GOOGLE_DRIVE,
        client_id=CLIENT.client_id,
        audience=CLIENT.audience,
        secret_expiry=CLIENT.secret_expiry,
    )
    return (
        result == in_force
        and set(ClientInForce.model_fields) == {"storage", "client_id", "audience", "secret_expiry"}
        and CLIENT.secret not in result.model_dump_json()
    )
