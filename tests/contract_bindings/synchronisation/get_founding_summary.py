"""The contract binding of get_founding_summary: an organisation just founded on Google Drive.

The binding founds the organisation through the service, then reads the result against the
founding record, the spare key's code, the outbox's own fingerprint of the founding record's line
and the scripted storage. The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ChecklistItem, FoundingSummary, StorageAccess
from pacha.shared_kernel.enumerations import DiskLockState, StorageKind
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import JoinCodeContent, read_join_code
from pacha.synchronisation.records import FOUNDING_RECORD, FoundingBody, read_body
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import (
    CLIENT,
    DETAILS,
    PLACE,
    FoundingWorld,
    access,
    founding_world,
    waiting_fingerprint_of_founding,
    waiting_records,
)
from tests.support.query_world import QueryWorld

_CHECKLIST = (
    "WriteConfidentialityCommitment",
    "InvitePeople",
    "GiveSpeciesTable",
    "ImportCameraRegister",
    "ConnectEpicollect",
    "ImportCardArchive",
    "ReviewConsensusRule",
)


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer that founds an organisation when the test arranges its call.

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
            preconditions={
                "P1": _account_is_confirmed,
                "P2": _place_is_offered,
                "P3": _organisation_exists,
            },
            result=_summary_of_the_founding,
            founded=True,
        )


def _account_is_confirmed(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    founder = arguments["founder"]
    assert isinstance(founder, StorageAccess)
    assert founder.client is not None
    return founder.account is None or founder.account == world.console.accounts.get(
        founder.client.client_id
    )


def _place_is_offered(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    return any(
        place.place == arguments["place"]
        for place in world.console.places[StorageKind.GOOGLE_DRIVE]
    )


def _organisation_exists(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "organisation" WHERE "name" = ?', (arguments["organisation_name"],)
    ).fetchone()
    return bool(row[0])


def _summary_of_the_founding(
    world: FoundingWorld, _arguments: Mapping[str, object], result: object
) -> bool:
    body = read_body(FoundingBody, waiting_records(world)[FOUNDING_RECORD])
    spare = world.secrets.recovery_codes_shown[0]
    assert CLIENT.secret is not None
    return result == FoundingSummary(
        organisation_name=DETAILS.organisation_name,
        folder_name=f"PACHA · {DETAILS.organisation_name}",
        first_trusted_key=body.computer_key,
        recovery_code=spare.recovery_code,
        join_code=_join_code(result),
        sharing_lock="Off",
        disk_lock=DiskLockState.NOT_LOCKED,
        checklist=tuple(ChecklistItem(step=step, marked=False) for step in _CHECKLIST),
    ) and _carries_the_client_and_the_fingerprint(world, result)


def _join_code(result: object) -> str | None:
    assert isinstance(result, FoundingSummary)
    return result.join_code


def _carries_the_client_and_the_fingerprint(world: FoundingWorld, result: object) -> bool:
    code = _join_code(result)
    return code is not None and read_join_code(code) == JoinCodeContent(
        client_id=CLIENT.client_id,
        secret=CLIENT.secret,
        founding_fingerprint=Fingerprint(waiting_fingerprint_of_founding(world)),
    )
