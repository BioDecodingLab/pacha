"""The contract binding of list_active_coordinators, read in the scene of the people queries.

The call reads the founder, the one active coordinator of the scene.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import PersonListItem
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
        lambda scene: {"coordinator": scene.founder},
        {"P1": exists("coordinator"), "P2": coordinator("coordinator")},
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected coordinator.
    assert isinstance(result, list)
    return [item.person for item in result if isinstance(item, PersonListItem)] == [scene.founder]
