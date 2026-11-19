"""The contract binding of get_storage_account: a sign-in, and a login that holds another account.

The sign-in is the storage's, which the binding scripts. The exception arranges a login whose
secure store already holds another account (UC-46 E13). The binding never calls the operation
(D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import StorageClient
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import CLIENT, FoundingWorld, founding_world
from tests.support.query_world import QueryWorld

FOUNDER_ACCOUNT = StorageAccountId("ana@example.org")
OTHER_ACCOUNT = StorageAccountId("otra@example.org")


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose client signs in with the founder's account.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        world.console.accounts[CLIENT.client_id] = FOUNDER_ACCOUNT
        yield QueryWorld(
            world,
            arguments=lambda _: {"storage": StorageKind.GOOGLE_DRIVE, "client": CLIENT},
            preconditions={"P1": _client_is_named},
            result=_the_account_of_the_sign_in,
            preparations={"X1": _login_holds_another_account},
        )


def _client_is_named(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    client = arguments["client"]
    assert isinstance(client, StorageClient)
    return client.client_id != ""


def _login_holds_another_account(world: FoundingWorld) -> None:
    world.secrets.account_of_login = OTHER_ACCOUNT


def _the_account_of_the_sign_in(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == FOUNDER_ACCOUNT
