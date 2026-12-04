"""The contract binding of get_person_invitation, read in the scene of the people queries.

The call reads the invitation to Nuno, with the join code of the organisation.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import PersonInvitation
from pacha.synchronisation.domain import read_join_code
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import CLIENT, FoundingWorld
from tests.support.people import NUNO
from tests.support.people_queries import Scene, coordinator, exists, open_people_world


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene of the people queries.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with open_people_world(
        folder,
        lambda scene: {"coordinator": scene.founder, "contact": NUNO.contact},
        {
            "P1": exists("coordinator"),
            "P2": lambda world, _scene, arguments: (
                world.service.get_person_by_contact(_scene.founder, str(arguments["contact"]))
                is not None
            ),
            "P3": coordinator("coordinator"),
        },
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected invitation.
    return (
        isinstance(result, PersonInvitation)
        and result.person == scene.nuno
        and result.join_code is not None
        and read_join_code(result.join_code).client_id == CLIENT.client_id
    )
