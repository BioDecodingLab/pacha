"""The contract binding of list_client_audiences: a Google Workspace account (UC-46 V4).

The query reads a table of the module, so the binding reads the result against the two clients
that V4 describes. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import AudienceOption
from pacha.shared_kernel.enumerations import (
    AccountKind,
    AdmittedAccounts,
    ClientAudience,
    StorageKind,
)
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder has a Google Workspace account.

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
                "account_kind": AccountKind.ORGANISATION,
            },
            preconditions={"P1": _is_a_google_workspace_account},
            result=_internal_and_external,
        )


def _is_a_google_workspace_account(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    return (
        arguments["storage"] is StorageKind.GOOGLE_DRIVE
        and arguments["account_kind"] is AccountKind.ORGANISATION
    )


def _internal_and_external(
    _world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    return result == [
        AudienceOption(
            audience=ClientAudience.INTERNAL,
            shows_warning=False,
            people_limit=None,
            admits=AdmittedAccounts.WORKSPACE_ACCOUNTS_ONLY,
        ),
        AudienceOption(
            audience=ClientAudience.EXTERNAL,
            shows_warning=True,
            people_limit=100,
            admits=AdmittedAccounts.ANY_GOOGLE_ACCOUNT,
        ),
    ]
