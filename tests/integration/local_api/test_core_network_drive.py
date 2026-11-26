"""The composed core founds an organisation on a network drive and answers each of its queries.

The drive is a folder of the test, which PACHA_NETWORK_DRIVES names, and rclone's local backend
serves it from the root of the file system (D-263, D-812). The founder lists the places, checks
the folder, founds, reads the summary and synchronises, and no answer is 501. A second computer
then reads the founding record that the exchange sent. PACHA's own login for the drive reaches no
log and no file (TC-9).
"""

import json
import logging
import shutil
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.dtos import ExistingOrganisation, SharedFolder
from pacha.shared_kernel.enumerations import FolderState, PlaceKind
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import StoragePlaceId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
)
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.adapters.rclone import (
    RcloneControl,
    RcloneDaemon,
    RcloneStorageProvider,
    RcloneStore,
)
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.exchange_sources import ExchangeServices, FolderList
from pacha.synchronisation.ports import SharingLock
from tests.support.annotation import KEY
from tests.support.exchange_world import FakeStampChecker, world_in
from tests.support.network_drive import PASSWORD
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-drive"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Cloud Forest Group"
_DISPLAY_NAME: Final = "Marta Q."
_FOUNDER: Final = {
    "storage": "NetworkDrive",
    "client": None,
    "account": None,
    "login": {"user_name": "oficina", "password": PASSWORD},
}


@pytest.fixture(scope="module")
def rclone(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[RcloneControl, Path]]:
    binary = shutil.which("rclone")
    assert binary is not None, "the network drive's tests need rclone on the PATH (D-263)"
    folder = tmp_path_factory.mktemp("rclone-drive")
    with RcloneDaemon(Path(binary), folder / "rclone.conf") as control:
        yield control, folder


def _post(client: TestClient, operation: str, body: Mapping[str, object]) -> object:
    response = client.post(f"/synchronisation/{operation}", json=body, headers=_HEADERS)
    assert response.status_code in {200, 204}, (operation, response.status_code, response.text)
    return response.json() if response.status_code == 200 else None


def _one(data: Path, query: str) -> str:
    path = own_file_path(data, Module.SYNCHRONISATION)
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
        rows = connection.execute(query).fetchall()
    return str(rows[0][0]) if rows else ""


def _found_and_send(client: TestClient, data: Path, place: str) -> dict[str, object]:
    """Run the founder's journey of UC-46 E2 and give each answer by its operation."""
    answers: dict[str, object] = {}
    answers["places"] = _post(client, "list_storage_places", {"access": _FOUNDER})
    check = {"founder": _FOUNDER, "place": place, "organisation_name": _NAME}
    answers["free"] = _post(client, "get_folder_check", check)
    details = {
        "organisation_name": _NAME,
        "full_name": "Marta Invented",
        "display_name": _DISPLAY_NAME,
        "contact": "marta@example.org",
    }
    _post(client, "found_organisation", {"founder": _FOUNDER, "place": place, "details": details})
    answers["summary"] = _post(client, "get_founding_summary", check)
    answers["connection"] = _post(client, "get_connection_state", {"storage": "NetworkDrive"})
    founder = _one(data, "SELECT id FROM person")
    sync = {"member": founder, "trigger": "Request", "scope": "RecordsOnly"}
    _post(client, "synchronise", sync)
    answers["exists"] = _post(client, "get_folder_check", check)
    return answers


@dataclass(frozen=True)
class _Founded:
    """What the founder's journey left: each answer, the founding's body and the drive."""

    answers: dict[str, object]
    founding_body: str
    drive: Path
    place: str


def _found_on_drive(control: RcloneControl, tmp_path: Path) -> _Founded:
    """Found on a drive of the test through a composed core, then send the founding."""
    drive = tmp_path / "office drive"
    (drive / "Proyectos").mkdir(parents=True)
    place = (drive / "Proyectos").as_posix()
    shared = SharedFolder(
        folder=f"{place.strip('/')}/{folder_name_of(_NAME)}/{SHARED_FOLDER}",
        shared_by="the founder",
    )
    cloud = RcloneStore(control, "/")
    data = tmp_path / "pacha"
    feed = ChangeFeed()
    with world_in(tmp_path / "other", cloud) as world:
        services = ExchangeServices(
            cloud=cloud,
            folders=FolderList((shared,)),
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            countersigned=world.registry,
            time=world.clock,
        )
        ports = KernelPorts(None, None, OneFolder(shared), world.clock, KEY)
        with (
            CoreThread(lambda: Core.open(data, ports, feed, services)) as core,
            TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
        ):
            answers = _found_and_send(client, data, place)
    body = _one(data, "SELECT body FROM record WHERE type = 'FoundingRecord'")
    return _Founded(answers, body, drive, place)


def test_a_founder_founds_on_a_network_drive_and_another_computer_reads_the_founding(
    rclone: tuple[RcloneControl, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    control, rclone_folder = rclone
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(tmp_path / "office drive"))
    caplog.set_level(logging.DEBUG)

    founded = _found_on_drive(control, tmp_path)
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: str(founded.drive)})
    other = RcloneStorageProvider(RcloneStore(control, "/"), (), drives=drives)
    read_elsewhere = other.folder_named(StoragePlaceId(founded.place), _NAME)

    answers = founded.answers
    name = str(founded.drive / "Proyectos")
    kind = PlaceKind.NETWORK_DRIVE_FOLDER
    assert answers["places"] == [{"place": founded.place, "name": name, "kind": kind}]
    assert answers["free"] == {"state": FolderState.FREE, "existing": None}
    summary = answers["summary"]
    assert isinstance(summary, dict)
    assert summary["sharing_lock"] == SharingLock.NOT_ALLOWED
    # Members open the drive's folder directly, so the summary shows no join code (D-812).
    assert summary["join_code"] is None
    assert answers["connection"] == {"network_answers": True, "storage_answers": True}
    existing = {"organisation_name": _NAME, "founder": _DISPLAY_NAME}
    assert answers["exists"] == {"state": FolderState.ORGANISATION_EXISTS, "existing": existing}
    # A network drive needs no client, so the founding record carries none (UC-46 main.4, D-812).
    assert json.loads(founded.founding_body)["client"] is None
    assert read_elsewhere is not None
    assert read_elsewhere.founding == ExistingOrganisation(**existing)
    # PACHA's own login never reaches rclone, a log or a file (TC-9).
    assert PASSWORD not in caplog.text
    assert not _files_holding(PASSWORD.encode(), tmp_path, rclone_folder)


def _files_holding(text: bytes, *folders: Path) -> list[Path]:
    paths = (path for folder in folders for path in folder.rglob("*"))
    return [path for path in paths if path.is_file() and text in path.read_bytes()]
