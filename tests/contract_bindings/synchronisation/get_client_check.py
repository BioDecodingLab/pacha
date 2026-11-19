"""The contract binding of get_client_check: a published client that the console accepts.

The query asks the storage's console, which the binding scripts, and the binding reads the result
against the script. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ClientCheck, StorageClient
from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.guide import has_accounts
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import CLIENT, FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder pasted a published client.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda _: {"storage": StorageKind.GOOGLE_DRIVE, "client": CLIENT},
            preconditions={"P1": _client_is_named_and_published, "P2": _storage_has_accounts},
            result=_the_console_finds_nothing,
        )


def _client_is_named_and_published(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    client = arguments["client"]
    assert isinstance(client, StorageClient)
    return client.client_id != "" and client.published_confirmed


def _storage_has_accounts(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    storage = arguments["storage"]
    assert isinstance(storage, StorageKind)
    return has_accounts(storage)


def _the_console_finds_nothing(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == ClientCheck(problems=frozenset(), page_to_open=None)
