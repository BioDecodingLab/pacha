"""Service tests of get_signed_in_person through the local API.

The window asks this address at each start to learn whom it acts for, so the address takes no
person and answers only a request that carries the key of the launch (S9 of D-1061). One test
runs the composed core over an empty data folder; another runs the address over a computer that
founded an organisation, so the window's types meet the result as the core writes it.
"""

import asyncio
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import Operation, OperationInput
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.synchronisation.service import Synchronisation
from tests.support.founding import DETAILS, FoundingWorld
from tests.support.people import founded_world, organisation_of
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
ADDRESS: Final = "/synchronisation/get_signed_in_person"


class _OnService:
    """Runs each call on one service, on the one thread that opened its SQLite file.

    SQLite refuses a connection on any thread but its own, so the calls go to that thread, as
    the core's CoreThread sends them.
    """

    def __init__(self, service: Synchronisation, thread: ThreadPoolExecutor) -> None:
        self._service = service
        self._thread = thread

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run the call on the service's thread, with the input that the boundary checked."""
        arguments = operation.arguments_of(checked)
        call = self._thread.submit(operation.method, self._service, **arguments)
        return await asyncio.wrap_future(call)


@pytest.fixture
def founder_computer(tmp_path: Path) -> Iterator[tuple[FoundingWorld, ThreadPoolExecutor]]:
    """Found an organisation on a thread of its own, and close its files on that thread."""
    with ThreadPoolExecutor(max_workers=1) as thread, ExitStack() as files:
        world, _founder = thread.submit(files.enter_context, founded_world(tmp_path)).result()
        try:
            yield world, thread
        finally:
            thread.submit(files.close).result()


@pytest.fixture
def core_client(data_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # The core reads this computer's secure store, which no test may touch; each test gets an
    # empty one of its own (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.open(data_folder, BEFORE_SYNCHRONISATION, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        yield test_client


def test_the_core_answers_that_nobody_uses_pacha_before_a_founding(
    core_client: TestClient,
) -> None:
    response = core_client.post(ADDRESS, json={}, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() is None


def test_the_address_refuses_a_request_without_the_key_of_the_launch(
    core_client: TestClient,
) -> None:
    response = core_client.post(ADDRESS, json={})

    assert response.status_code == 401


def test_the_address_gives_the_founder_with_her_organisation_roles_and_key(
    founder_computer: tuple[FoundingWorld, ThreadPoolExecutor],
) -> None:
    world, thread = founder_computer
    organisation, founder = thread.submit(_organisation_and_founder, world).result()
    (key,) = world.secrets.private_keys

    with TestClient(create_app(LaunchKey(THE_KEY), _OnService(world.service, thread))) as client:
        response = client.post(ADDRESS, json={}, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {
        "organisation": str(organisation),
        "organisation_name": DETAILS.organisation_name,
        "person": str(founder),
        "display_name": DETAILS.display_name,
        "roles": [Role.COORDINATOR.value],
        "this_computer": key,
    }


def _organisation_and_founder(world: FoundingWorld) -> tuple[OrganisationId, PersonId]:
    row = world.own.connection.execute('SELECT "id" FROM "person"').fetchone()
    return organisation_of(world), PersonId(UUID(row[0]))
