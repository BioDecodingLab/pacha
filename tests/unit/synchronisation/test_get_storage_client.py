"""get_storage_client: the client that the organisation uses now, for the card that renews it.

Each test founds an organisation, or none, over the real SQLite file and the fakes, and reads the
client as the coordinator's window does before she renews it (UC-46 V3.1, D-772). The contract test
reads the client of a founding on Google Drive, so the tests here found on OneDrive.
"""

import datetime as dt
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest

from pacha.shared_kernel.dtos import ClientInForce, StorageAccess, StorageClient
from pacha.shared_kernel.enumerations import ClientAudience, StorageKind
from pacha.shared_kernel.identifiers import ClientId, PersonId, StorageAccountId
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.ports import CloudStoreError
from tests.support.founding import (
    DETAILS,
    NEW_CLIENT,
    PLACE,
    FoundingWorld,
    NotedExchange,
    access,
    founder_id,
    founding_world,
)
from tests.support.people import sign_up_request
from tests.support.sign_up_queries import share_folders

_ONE_MONTH: Final = dt.timedelta(days=30)
_ACCOUNT: Final = StorageAccountId("ana@example.org")
_ON_ONE_DRIVE: Final = StorageAccess(
    storage=StorageKind.ONE_DRIVE,
    client=StorageClient(
        client_id=ClientId("an-invented-entra-application"),
        secret="an invented secret",  # noqa: S106  # An invented value for a fake client.
        secret_expiry=dt.date(2032, 11, 30),
        audience=None,
        published_confirmed=True,
    ),
    account=_ACCOUNT,
    login=None,
)
_FOUNDING_CLIENT: Final = ClientInForce(
    storage=StorageKind.ONE_DRIVE,
    client_id=ClientId("an-invented-entra-application"),
    audience=None,
    secret_expiry=dt.date(2032, 11, 30),
)


def _found_on_one_drive(world: FoundingWorld) -> PersonId:
    world.service.found_organisation(_ON_ONE_DRIVE, PLACE, DETAILS)
    return founder_id(world)


def _replace(world: FoundingWorld, coordinator: PersonId, client: StorageClient) -> None:
    world.clock.advance(_ONE_MONTH)
    world.service.replace_storage_client(coordinator, client)


def test_a_computer_of_no_organisation_has_no_client(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        client = world.service.get_storage_client(PersonId(UUID(int=1)))

    assert client is None


def test_an_organisation_on_a_network_drive_has_no_client(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        client = world.service.get_storage_client(founder_id(world))

    assert client is None


def test_a_client_record_gives_no_client_to_an_organisation_on_a_network_drive(
    tmp_path: Path,
) -> None:
    # The window offers no renewal there; the founding record decides alone, as for the join
    # code (D-812).
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)
        _replace(world, founder_id(world), NEW_CLIENT)

        client = world.service.get_storage_client(founder_id(world))

    assert client is None


def test_a_founding_gives_its_own_client_with_the_storage_and_the_expiry_day(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _found_on_one_drive(world)

        client = world.service.get_storage_client(coordinator)

    assert client == _FOUNDING_CLIENT


def test_the_newest_of_two_replacements_is_in_force(tmp_path: Path) -> None:
    # A renewed secret keeps its client's identifier (UC-46 V3) and may expire before an earlier
    # one, so neither the identifier nor the day may choose the client in force.
    newest = NEW_CLIENT.model_copy(
        update={
            "client_id": _FOUNDING_CLIENT.client_id,
            "secret_expiry": dt.date(2032, 1, 31),
            "audience": ClientAudience.INTERNAL,
        }
    )
    with founding_world(tmp_path) as world:
        coordinator = _found_on_one_drive(world)
        _replace(world, coordinator, NEW_CLIENT)
        _replace(world, coordinator, newest)

        client = world.service.get_storage_client(coordinator)

    assert client == ClientInForce(
        storage=StorageKind.ONE_DRIVE,
        client_id=newest.client_id,
        audience=newest.audience,
        secret_expiry=newest.secret_expiry,
    )


def test_a_restarted_core_still_knows_the_storage(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _found_on_one_drive(world)

    with founding_world(tmp_path) as restarted:
        client = restarted.service.get_storage_client(coordinator)

    assert client == _FOUNDING_CLIENT


def test_a_sign_up_keeps_the_storage_that_shared_the_folder(tmp_path: Path) -> None:
    with founding_world(tmp_path, exchange=NotedExchange()) as laptop:
        laptop.console.shares_on = StorageKind.ONE_DRIVE
        scene = share_folders(laptop, _ACCOUNT)
        laptop.service.list_organisations_found(_ACCOUNT, {scene.code})

        laptop.service.sign_up(_ACCOUNT, sign_up_request(scene.organisation))

        with laptop.own.transaction() as connection:
            storage = ClientRows(connection).folder_storage()

    assert storage is StorageKind.ONE_DRIVE


def test_a_computer_that_lost_its_folder_refuses_the_question(tmp_path: Path) -> None:
    # An update that rebuilds the module's file clears the folder's row and keeps the records
    # (S2 of D-1061); None would say that the organisation has no client.
    with founding_world(tmp_path) as world:
        coordinator = _found_on_one_drive(world)
        KeptOrganisationFolder(world.own).forget()

        with pytest.raises(CloudStoreError, match="keeps no folder"):
            world.service.get_storage_client(coordinator)
