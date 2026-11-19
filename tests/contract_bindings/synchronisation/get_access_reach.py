"""The contract binding of get_access_reach: the wording of Google's access.

The wording is the storage's, which the binding scripts, and the binding reads the result against
the script. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import StorageKind
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld
from tests.support.storage_console import DRIVE_ACCESS


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder asks what Google's access reaches.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda _: {"storage": StorageKind.GOOGLE_DRIVE},
            result=_the_wording_of_the_script,
        )


def _the_wording_of_the_script(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == DRIVE_ACCESS
