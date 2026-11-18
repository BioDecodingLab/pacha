"""The contract binding of get_connection_state: a network and a storage that answer.

The state is the storage's, which the binding scripts, and the binding reads the result against
the script. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ConnectionState
from pacha.shared_kernel.enumerations import StorageKind
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose network and storage both answer.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda _: {"storage": StorageKind.GOOGLE_DRIVE},
            result=_both_answer,
        )


def _both_answer(_world: FoundingWorld, _arguments: Mapping[str, object], result: object) -> bool:
    return result == ConnectionState(network_answers=True, storage_answers=True)
