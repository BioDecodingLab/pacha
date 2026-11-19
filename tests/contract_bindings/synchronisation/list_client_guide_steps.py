"""The contract binding of list_client_guide_steps: the guide of a personal Google account.

The query reads a table of the module, so the binding reads the result against the five pages that
UC-46 main.1 names. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ClientGuideStep
from pacha.shared_kernel.enumerations import AccountKind, StorageKind
from pacha.synchronisation.guide import has_accounts
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder has a personal Google account.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda _: {
                "storage": StorageKind.GOOGLE_DRIVE,
                "account_kind": AccountKind.PERSONAL,
                "audience": None,
            },
            preconditions={"P1": _has_accounts_and_no_audience},
            result=_the_five_pages,
        )


def _has_accounts_and_no_audience(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    storage = arguments["storage"]
    assert isinstance(storage, StorageKind)
    return has_accounts(storage) and arguments["audience"] is None


def _the_five_pages(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return isinstance(result, list) and [
        step.instruction for step in result if isinstance(step, ClientGuideStep)
    ] == [
        "GoogleCreateProject",
        "GoogleSwitchOnDriveInterface",
        "GoogleSetUpExternalConsentScreen",
        "GoogleCreateDesktopClient",
        "GooglePublishClient",
    ]
