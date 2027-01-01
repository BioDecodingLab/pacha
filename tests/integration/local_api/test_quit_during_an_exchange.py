"""A core that quits answers the exchange that a person asked for while the store stays silent.

The core runs as ``python -m pacha.local_api`` runs it, with a real rclone over a folder that the
test names as a network drive (D-263, D-812). The store then holds the question of an exchange, and
the window quits (D-565, UC-10 E1).
"""

import datetime as dt
import shutil
import threading
from collections.abc import Iterator, Mapping
from contextlib import closing
from pathlib import Path
from typing import Final

import keyring
import pytest
import requests

from pacha.local_api.outside import OutsideServices
from pacha.shared_kernel.daemon_work import start_apart
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.synchronisation.adapters.clock import TimeSources
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from tests.support.core_lock import core_files_unlocked
from tests.support.network_drive import FOUNDER_ACCESS, ORGANISATION_NAME, FakeNetworkDrives
from tests.support.outside import ServedCore, served_core
from tests.support.synchronisation import FakeServerTime, InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-0123456789"
_SILENCE_SECONDS: Final = 30.0
"""How long the store stays silent at most, longer than a quitting PACHA waits for it."""
_WAIT_SECONDS: Final = 120.0
_DETAILS: Final = {
    "organisation_name": ORGANISATION_NAME,
    "full_name": "Marta Invented",
    "display_name": "Marta Q.",
    "contact": "marta@example.org",
}


@pytest.fixture(name="data")
def _data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Give the core a data folder and a secure store of its own."""
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    data = tmp_path / "pacha"
    data.mkdir()
    with core_files_unlocked(data, secure_store):
        yield data


@pytest.fixture(name="place")
def _place(tmp_path: Path) -> Path:
    place = tmp_path / "office drive" / "Proyectos"
    place.mkdir(parents=True)
    return place


@pytest.fixture(name="core")
def _core(data: Path, place: Path) -> Iterator[ServedCore]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the core reaches a drive through rclone (D-263)"
    outside = OutsideServices(
        rclone=Path(rclone),
        notaries=(),
        time=TimeSources((FakeServerTime(dt.datetime.now(dt.UTC)),)),
        drives=FakeNetworkDrives([place.parent]),
    )
    with served_core(_LAUNCH, data, outside) as core:
        yield core


def _post(core: ServedCore, operation: str, body: Mapping[str, object]) -> requests.Response:
    return requests.post(
        f"{core.origin}/synchronisation/{operation}",
        json=body,
        headers={"Authorization": f"Bearer {_LAUNCH}"},
        timeout=_WAIT_SECONDS,
    )


def _rows(data: Path, query: str) -> list[tuple[object, ...]]:
    with closing(open_file(own_file_path(data, Module.SYNCHRONISATION), read_only=True)) as file:
        return file.execute(query).fetchall()


def _found(core: ServedCore, data: Path, folder: str) -> str:
    """Found the organisation in a folder of the drive, and give the founder's identifier."""
    check = {"founder": FOUNDER_ACCESS, "place": folder, "organisation_name": ORGANISATION_NAME}
    founding = {"founder": FOUNDER_ACCESS, "place": folder, "details": _DETAILS}
    assert _post(core, "get_folder_check", check).ok
    assert _post(core, "found_organisation", founding).ok
    ((founder,),) = _rows(data, "SELECT id FROM person")
    return str(founder)


def test_a_core_that_quits_answers_her_request_while_the_store_stays_silent(
    core: ServedCore, data: Path, place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    founder = _found(core, data, place.as_posix())
    asked, speaks, answered = threading.Event(), threading.Event(), list[str]()
    list_folders = SignedInStore.list_folders

    def answer_late(store: SignedInStore, listed: str) -> list[str]:
        asked.set()
        speaks.wait(_SILENCE_SECONDS)
        answered.append(listed)
        return list_folders(store, listed)

    monkeypatch.setattr(SignedInStore, "list_folders", answer_late)
    sync = {"member": founder, "trigger": "Request", "scope": "RecordsOnly"}
    request = start_apart(lambda: _post(core, "synchronise", sync), "a request of the test")
    assert asked.wait(_SILENCE_SECONDS)

    # The server ends only after its open calls, so her request must end before the store speaks.
    core.stop()
    answered_by_then = list(answered)
    speaks.set()

    assert not answered_by_then
    assert request.result(_SILENCE_SECONDS).status_code == 204
    assert _rows(data, "SELECT trigger, outcome FROM exchange_log ORDER BY rowid DESC LIMIT 2") == [
        ("Closing", "unreachable"),
        ("Request", "unreachable"),
    ]
