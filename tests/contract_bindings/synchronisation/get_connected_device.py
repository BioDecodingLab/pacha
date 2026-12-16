"""The contract binding of get_connected_device, read in the scene of the people queries.

The call reads the founder's computer, as she reads it on another computer.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ConnectedDevice
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people_queries import (
    Scene,
    coordinator,
    exists,
    key_registered,
    open_people_world,
)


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
        lambda scene: {
            "member": scene.founder,
            "person": scene.founder,
            "computer": scene.computer,
            "this_computer": scene.key,
        },
        {
            "P1": exists("member"),
            "P2": exists("person"),
            "P3": lambda world, scene, _arguments: (
                world.own.connection.execute(
                    'SELECT 1 FROM "computer_key" WHERE "computer" = ?', (str(scene.computer),)
                ).fetchone()
                is not None
            ),
            "P4": key_registered("this_computer"),
            "P5": coordinator("member"),
        },
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected computer.
    return (
        isinstance(result, ConnectedDevice)
        and result.computer == scene.computer
        and result.in_use
        and result.revoked_by is None
    )
