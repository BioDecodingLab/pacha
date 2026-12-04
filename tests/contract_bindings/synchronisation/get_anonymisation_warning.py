"""The contract binding of get_anonymisation_warning, read in the scene of the people queries.

The call reads the warning before anonymising Nuno, inactive.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import AnonymisationWarning
from pacha.shared_kernel.enumerations import DestructiveEffect
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import person_row
from tests.support.people_queries import BACKUP, Scene, coordinator, exists, open_people_world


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
        {
            "P1": exists("coordinator"),
            "P2": exists("person"),
            "P3": lambda world, scene, _arguments: (
                (person_row(world, scene.nuno) or {}).get("status") == "Inactive"
            ),
            "P4": coordinator("coordinator"),
        },
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, scene, arguments  # The scene gives the expected warning.
    return result == AnonymisationWarning(
        effects=tuple(DestructiveEffect), backups_holding_files=(BACKUP,)
    )
