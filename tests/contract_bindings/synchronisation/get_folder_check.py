"""The contract binding of get_folder_check: a place that holds no folder of the name.

The folder is the storage's, which the binding scripts, and the binding reads the result against
the script. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import FolderCheck, StorageAccess
from pacha.shared_kernel.enumerations import FolderState
from pacha.shared_kernel.identifiers import StoragePlaceId
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access, founding_world
from tests.support.query_world import QueryWorld
from tests.support.storage_console import OWN_DRIVE


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder signed in and picked her own drive.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        founder = access()
        assert founder.client is not None
        assert founder.account is not None
        world.console.accounts[founder.client.client_id] = founder.account
        yield QueryWorld(
            world,
            arguments=lambda _: {
                "founder": founder,
                "place": PLACE,
                "organisation_name": DETAILS.organisation_name,
            },
            preconditions={"P1": _account_is_confirmed, "P2": _place_is_offered},
            result=_no_folder_stands,
        )


def _account_is_confirmed(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    founder = arguments["founder"]
    assert isinstance(founder, StorageAccess)
    assert founder.client is not None
    return founder.account is None or founder.account == world.console.accounts.get(
        founder.client.client_id
    )


def _place_is_offered(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    place = arguments["place"]
    assert isinstance(place, str)
    return StoragePlaceId(place) == OWN_DRIVE.place


def _no_folder_stands(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == FolderCheck(state=FolderState.FREE, existing=None)
