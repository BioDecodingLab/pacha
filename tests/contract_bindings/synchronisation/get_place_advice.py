"""The contract binding of get_place_advice: the advice for a shared drive.

The query reads a table of the module, so the binding reads the result against the four warnings
that UC-46 main.1 gives for a shared drive. The binding never calls the operation under test
(D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import PlaceAdvice
from pacha.shared_kernel.enumerations import PlaceKind
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder picked a shared drive.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda _: {"place_kind": PlaceKind.SHARED_DRIVE},
            result=_advice_for_a_shared_drive,
        )


def _advice_for_a_shared_drive(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == PlaceAdvice(
        kind=PlaceKind.SHARED_DRIVE,
        warnings=(
            "SharedDriveMembersOpenEveryFolder",
            "SharedDriveMembersOnlyCoordinators",
            "SharedDriveOthersAreContributors",
            "SharedDriveExpertsGetRestrictedFolder",
        ),
    )
