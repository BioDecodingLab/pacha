"""The composed core founds an organisation, then exchanges record files through rclone.

The cloud store is a folder of the test's own, which rclone serves as a local remote (D-263). The
bus reads the history that the exchange keeps, so the founding's records wait in the outbox until
``synchronise`` sends them, and a file that another computer sent reaches every subscriber
(D-1056, D-1091). The founder's own file counts on the founder's computer, since trust starts from
the founder's first key (D-954). The other computers' keys stand in for countersigned keys, which
task S4 reads.
"""

import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE, MarkedTime, OneFolder
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import TimeSourceError
from pacha.synchronisation.records import PERSON
from tests.support.annotation import KEY
from tests.support.core_founding import found_on_network_drive, world_services
from tests.support.exchange_world import Computer, World, world_in
from tests.support.membership import person_of, put
from tests.support.synchronisation import InMemoryKeyring

if TYPE_CHECKING:
    from pydantic import JsonValue

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-exchange"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Camera Group"
_PLACE: Final = "Shared drive"
_SHARED: Final = SharedFolder(
    folder=f"{_PLACE}/{folder_name_of(_NAME)}/{SHARED_FOLDER}", shared_by="the founder"
)


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the composed exchange needs rclone on the PATH (D-263)"
    config = tmp_path_factory.mktemp("rclone-core") / "rclone.conf"
    with RcloneDaemon(Path(rclone), config) as running:
        yield running


def _found(client: TestClient, data: Path) -> str:
    found_on_network_drive(client, _HEADERS, _NAME, _PLACE)
    return _one("synchronisation", data, "SELECT id FROM person")


def _rows(module: str, folder: Path, query: str) -> list[tuple[str, ...]]:
    path = own_file_path(folder, Module(module)) if module != "outbox" else folder / OUTBOX_FILE
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
        return [tuple(str(value) for value in row) for row in connection.execute(query)]


def _one(module: str, folder: Path, query: str) -> str:
    rows = _rows(module, folder, query)
    return rows[0][0] if rows else ""


def _synchronise(client: TestClient, member: str) -> None:
    body = {"member": member, "trigger": "Request", "scope": "RecordsOnly"}
    response = client.post("/synchronisation/synchronise", json=body, headers=_HEADERS)
    assert response.status_code == 204, response.text


@dataclass(frozen=True)
class _Founded:
    """A composed core whose founder has founded, beside a world of other computers."""

    client: TestClient
    data: Path
    world: World
    founder: str
    remote: Path

    def synchronise(self) -> None:
        """Run one exchange of the founder's computer through the local API."""
        _synchronise(self.client, self.founder)

    def other(self, name: str) -> Computer:
        """Add a computer of the founder's organisation to the world."""
        plan = FolderList((_SHARED,))
        organisation = _organisation(self.data)
        return self.world.computer(
            name, plan=plan, organisation=organisation, author=person_of(name)
        )

    def sign_up(self, computer: Computer) -> Record:
        """Put the person of another computer in its outbox, as her sign-up writes it.

        The core runs the arrival check of acts, and a sign-up is an act about its author alone,
        which counts before she holds any role (UC-44, D-370).
        """
        body: dict[str, JsonValue] = {
            "person": str(computer.author),
            "organisation": str(_organisation(self.data)),
            "display_name": computer.name,
        }
        return put(computer, PERSON, body)


@contextmanager
def _founded(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[_Founded]:
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    remote = tmp_path / "store"
    remote.mkdir()
    cloud = RcloneStore(control, str(remote))
    data = tmp_path / "pacha"
    feed = ChangeFeed()
    with world_in(tmp_path / "other", cloud) as world:
        services = world_services(world, cloud, _SHARED)
        ports = KernelPorts(None, None, OneFolder(_SHARED), world.clock, KEY)
        with (
            CoreThread(lambda: Core.open(data, ports, feed, services)) as core,
            TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
        ):
            yield _Founded(client, data, world, _found(client, data), remote)


def test_the_core_sends_the_founding_and_hands_on_what_another_computer_sent(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        data, world = founded.data, founded.world
        assert _one("outbox", data, "SELECT COUNT(*) FROM outbox_records") != "0"

        founded.synchronise()
        sent = sorted(founded.remote.rglob("*.jsonl"))
        other = founded.other("other")
        record = founded.sign_up(other)
        world.advance()
        other.synchronise()
        world.advance()
        founded.synchronise()

    assert len(sent) == 1
    assert _one("outbox", data, "SELECT COUNT(*) FROM outbox_records") == "0"
    verdicts = _verdicts(data)
    assert verdicts[str(record.identifier)] == "counts"
    # The founder's own file counts on her computer, and so does the founding it carries.
    founding = "SELECT verdict FROM record WHERE type = 'FoundingRecord'"
    assert _rows("synchronisation", data, founding) == [("counts",)]
    states = _rows("synchronisation", data, "SELECT state FROM received_file")
    assert sorted(states) == [("accepted",), ("accepted",)]
    for module in Module:
        checkpoint = _one(module.value, data, "SELECT record FROM subscriber_checkpoint")
        assert checkpoint == str(record.identifier), module


def test_the_founding_stays_when_a_record_lands_before_the_checkpoint(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        world = founded.world
        organisation = _organisation(founded.data)
        founded.synchronise()
        late, third = founded.other("late"), founded.other("third")
        # The late file goes up while no notary answers, and its stamps of 9:40 come in the
        # file of 9:55 (D-597).
        world.silence_notaries()
        pending = founded.sign_up(late)
        world.advance()
        late.synchronise()
        world.silence_notaries(silent=False)
        world.advance()
        late.synchronise()
        founded.sign_up(third)
        world.advance()
        third.synchronise()
        world.advance()
        founded.synchronise()  # The checkpoint passes 9:45, the arrival of the third file.
        world.advance()
        late.synchronise()

        world.advance()
        founded.synchronise()  # The late file counts from 9:40, so every subscriber replays.
        world.advance()
        founded.synchronise()

    data = founded.data
    verdicts = _verdicts(data)
    assert verdicts[str(pending.identifier)] == "counts"
    assert _rows("synchronisation", data, "SELECT id FROM organisation") == [(str(organisation),)]


def _verdicts(data: Path) -> dict[str, str]:
    rows = _rows("synchronisation", data, "SELECT identifier, verdict FROM record")
    return {row[0]: row[1] for row in rows}


def _organisation(data: Path) -> OrganisationId:
    return OrganisationId(UUID(_one("synchronisation", data, "SELECT id FROM organisation")))


def _refuse_the_check() -> MarkedTime:
    # Every source of the time stays silent while the store still answers (D-371).
    message = "no source of the time answered"
    raise TimeSourceError(message)


def test_the_core_checks_the_time_when_it_opens_and_at_every_exchange(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        # The founding grants the founder the coordinator role, an urgent act, so its exchange
        # runs on the core's thread after the reply (D-372). The request waits behind it there.
        founded.synchronise()
        after_two_exchanges = founded.world.clock.checks
        founded.synchronise()

        # One check when the core opens, then one at each exchange (D-371).
        assert after_two_exchanges == 3
        assert founded.world.clock.checks == 4


def test_an_exchange_runs_when_its_time_check_is_refused(
    control: RcloneControl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(control, tmp_path, monkeypatch) as founded:
        monkeypatch.setattr(founded.world.clock, "check", _refuse_the_check)

        founded.synchronise()

        sent = list(founded.remote.rglob("*.jsonl"))
    assert len(sent) == 1
