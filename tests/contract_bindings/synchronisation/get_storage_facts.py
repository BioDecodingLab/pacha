"""The contract binding of get_storage_facts: a personal Google account and a network drive.

The query reads a table of the module and no file, so the binding reads the result against the
numbers that the use case gives (UC-46 main.1, E2). The binding never calls the operation under
test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import StorageFacts
from pacha.shared_kernel.enumerations import AccountKind, StorageKind
from pacha.synchronisation.guide import has_accounts
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder picked a personal Google account.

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
            },
            preconditions={"P1": _accounts_match},
            result=_facts_of_a_personal_google_account,
        )


def _accounts_match(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    storage, kind = arguments["storage"], arguments["account_kind"]
    assert isinstance(storage, StorageKind)
    return has_accounts(storage) == (kind is not None)


def _facts_of_a_personal_google_account(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == StorageFacts(
        storage=StorageKind.GOOGLE_DRIVE,
        account_kind=AccountKind.PERSONAL,
        needs_client=True,
        needs_join_code=True,
        keeps_own_login=False,
        quota=15_000_000_000,
        people_limit=100,
        item_limit=500_000,
        files_per_season=390_000,
        alert_share=0.8,
        required_account=None,
    )
