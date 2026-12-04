"""The contract binding of get_people_listing, read in the scene of the people queries.

The call reads the people of the scene with the annotator role.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import PeopleListing
from pacha.shared_kernel.enumerations import Role
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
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
        lambda scene: {"coordinator": scene.founder, "role": Role.ANNOTATOR, "status": None},
        {"P1": exists("coordinator"), "P2": coordinator("coordinator")},
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected people.
    return (
        isinstance(result, PeopleListing)
        and [item.person for item in result.people] == [scene.nuno]
        and result.coordinators_folder_holders == 1
        and result.only_active_coordinator
    )
