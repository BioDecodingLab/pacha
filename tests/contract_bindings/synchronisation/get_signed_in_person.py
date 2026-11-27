"""The contract binding of get_signed_in_person: the founder on the computer that founded.

The binding founds the organisation through the service, then reads the result against the
founder's row, her grants and the key that the fake secure store holds.
The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import SignedInPerson
from pacha.shared_kernel.enumerations import Role
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import DETAILS, FoundingWorld, founder_id, founding_world
from tests.support.people import organisation_of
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
            world, arguments=lambda _world: {}, result=_the_founder_of_this_computer, founded=True
        )


def _the_founder_of_this_computer(
    world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    """Read the founder's row and the key that the secure store holds, as the fields give them."""
    founder = founder_id(world)
    keys = world.own.connection.execute(
        'SELECT "computer_key" FROM "computer_key" WHERE "person" = ?', (str(founder),)
    ).fetchall()
    held = [key for (key,) in keys if key in world.secrets.private_keys]
    return isinstance(result, SignedInPerson) and result == SignedInPerson(
        organisation=organisation_of(world),
        organisation_name=DETAILS.organisation_name,
        person=founder,
        display_name=DETAILS.display_name,
        roles=frozenset({Role.COORDINATOR}),
        this_computer=held[0],
    )
