"""The composed core lists the late acts through the local API (CE-7).

The core wires Annotation's view of its uncounted answers to Synchronisation, and a computer whose
wiring failed would answer the call with an error. The founder is invented.
"""

from contextlib import closing
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from tests.support.annotation import KEY
from tests.support.core_founding import found_on_network_drive, world_services
from tests.support.exchange_world import HalfWritingStore, world_in
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-late-acts"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Marsh Group"
_PLACE: Final = "Shared drive"
_SHARED: Final = SharedFolder(
    folder=f"{_PLACE}/{folder_name_of(_NAME)}/{SHARED_FOLDER}", shared_by="the founder"
)


def test_the_started_core_reads_the_uncounted_answers_from_annotations_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    data, feed, store = tmp_path / "pacha", ChangeFeed(), HalfWritingStore()
    with world_in(tmp_path / "world", store) as world:
        services = world_services(world, store, _SHARED)
        ports = KernelPorts(None, None, OneFolder(_SHARED), world.clock, KEY)
        with (
            CoreThread(lambda: Core.open(data, ports, feed, services)) as core,
            TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
        ):
            found_on_network_drive(client, _HEADERS, _NAME, _PLACE, data)
            file = own_file_path(data, Module.SYNCHRONISATION)
            with closing(open_file(file, read_only=True)) as connection:
                ((founder,),) = connection.execute("SELECT id FROM person").fetchall()

            response = client.post(
                "/synchronisation/list_late_acts", json={"coordinator": founder}, headers=_HEADERS
            )

    assert (response.status_code, response.json()) == (200, [])
