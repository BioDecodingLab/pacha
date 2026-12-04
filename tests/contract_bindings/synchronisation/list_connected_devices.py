"""The contract binding of list_connected_devices, read in the scene of the people queries.

The call reads the founder's one computer, in use, synchronised once.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ConnectedDevice
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people_queries import Scene, exists, key_registered, open_people_world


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
        lambda scene: {"person": scene.founder, "this_computer": scene.key},
        {"P1": exists("person"), "P2": key_registered("this_computer")},
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del world, arguments  # The scene gives the expected computer.
    assert isinstance(result, list)
    (device,) = result
    return (
        isinstance(device, ConnectedDevice)
        and device.computer == scene.computer
        and device.in_use
        and not device.revoked
    )
