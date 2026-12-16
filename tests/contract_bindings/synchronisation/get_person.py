"""The contract binding of get_person, read in the scene of the people queries.

The call reads Nuno's record, with his roles, status and folders. Nuno is inactive in the
scene, so he keeps his roles and holds no folder (UC-36 main-update.2).

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import PersonDetail
from pacha.shared_kernel.enumerations import PersonStatus, Role
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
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
        lambda scene: {"coordinator": scene.founder, "person": scene.nuno},
        {"P1": exists("coordinator"), "P2": exists("person"), "P3": coordinator("coordinator")},
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected record.
    return (
        isinstance(result, PersonDetail)
        and result.person == scene.nuno
        and result.contact == NUNO.contact
        and {held.role for held in result.roles} == {Role.ANNOTATOR, Role.EXPERT}
        and result.status is PersonStatus.INACTIVE
        and result.shared_folders == frozenset()
        and not result.devices
    )
