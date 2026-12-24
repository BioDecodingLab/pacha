"""Service tests of get_storage_client through the composed core and the local API.

The card «Cliente del almacenamiento» asks this address before a coordinator renews the client's
secret (UC-46 V3.1). The address answers only a request that carries the key of the launch (S9 of
D-1061), and its reply never holds the secret, which this computer's secure store keeps (D-772).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.domain import read_join_code
from tests.support.annotation import KEY
from tests.support.clock import FakeClock
from tests.support.founding import CLIENT, SHARED
from tests.support.people import founded_world
from tests.support.synchronisation import InMemoryKeyring

_THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
_ADDRESS: Final = "/synchronisation/get_storage_client"
_SECRET: Final = "an-invented-secret-of-the-client"  # noqa: S105  # An invented value.


@pytest.fixture(name="founder")
def _founder(data_folder: Path) -> PersonId:
    # The founder founds on Google Drive and closes PACHA, so the core opens the files she left.
    with founded_world(data_folder) as (_world, founder):
        return founder


@pytest.fixture(name="api")
def _api(
    data_folder: Path, founder: PersonId, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    del founder  # The founding comes before the core opens its files.
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    secure_store = InMemoryKeyring()
    KeyringSecretStore(secure_store).keep_client_secret(CLIENT.client_id, _SECRET)
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    feed = ChangeFeed()
    ports = KernelPorts(None, None, OneFolder(SHARED), FakeClock(), KEY)
    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(_THE_KEY), core, feed)) as client,
    ):
        yield client


def test_the_address_gives_the_client_in_force_without_its_secret(
    api: TestClient, founder: PersonId
) -> None:
    headers = {"Authorization": f"Bearer {_THE_KEY}"}
    asked = {"coordinator": str(founder)}

    response = api.post(_ADDRESS, json=asked, headers=headers)
    join_code = api.post("/synchronisation/get_join_code", json=asked, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "storage": "GoogleDrive",
        "client_id": CLIENT.client_id,
        "audience": "External",
        "secret_expiry": "2031-06-01",
    }
    # The core holds the secret, since the join code carries it, and the reply leaves it out.
    assert read_join_code(join_code.json()).secret == _SECRET
    assert _SECRET not in response.text


def test_the_address_refuses_a_request_without_the_key_of_the_launch(
    api: TestClient, founder: PersonId
) -> None:
    response = api.post(_ADDRESS, json={"coordinator": str(founder)})

    assert response.status_code == 401
