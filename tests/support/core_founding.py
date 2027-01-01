"""The founding of an organisation and the parts of its exchanges, for tests of a composed core."""

import threading
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Final

from fastapi.testclient import TestClient

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.asked_ahead import AnswersAtHand, HandedTime
from pacha.synchronisation.exchange_sources import ExchangeServices, FolderList
from pacha.synchronisation.ports import CloudStore
from tests.support.exchange_world import FakeStampChecker, World

_PATIENCE_SECONDS: Final = 60
"""How long a test waits for an exchange that never starts, before it fails."""


def world_services(world: World, cloud: CloudStore, shared: SharedFolder) -> ExchangeServices:
    """Give a composed core the parts of its exchanges from a test's world.

    Args:
        world: The test's notaries, clock and registry of keys.
        cloud: The cloud store that the test arranges.
        shared: The one folder that the computer exchanges.

    Returns:
        The parts that every exchange of the core uses.
    """
    at_hand = AnswersAtHand()
    return ExchangeServices(
        cloud=cloud,
        folders=FolderList((shared,)),
        notary=NotaryList(world.notaries, world.stopwatch),
        stamps=FakeStampChecker(),
        extra_keys=world.registry,
        # As in the running core, the exchange checks the time by what was asked ahead (D-371).
        time=HandedTime(world.clock, at_hand),
        at_hand=at_hand,
    )


def found_on_network_drive(
    client: TestClient, headers: Mapping[str, str], name: str, place: str, data: Path
) -> None:
    """Found an organisation on a network drive, with an invented founder, through the local API.

    The founder's role is an urgent act, whose exchange starts behind the answer. The founding of a
    test ends once that exchange has ended, since a frozen clock gives the founder's role and a
    later act one instant, and an act that comes before its author's role counts for nothing.

    Args:
        client: The test client of the composed core's local API.
        headers: The headers that carry the launch key.
        name: The organisation's invented name.
        place: The storage place that holds the organisation's folders.
        data: The core's data folder, whose exchange log tells when the exchange ended.
    """
    details = {
        "organisation_name": name,
        "full_name": "Invented Founder",
        "display_name": "Founder",
        "contact": "founder@example.org",
    }
    founder = {"storage": "NetworkDrive", "client": None, "account": None, "login": None}
    body = {"founder": founder, "place": place, "details": details}
    response = client.post("/synchronisation/found_organisation", json=body, headers=headers)
    assert response.status_code == 204, response.text
    wait_for_exchanges(client, headers, data, 1)


def wait_for_exchanges(
    client: TestClient, headers: Mapping[str, str], data: Path, count: int
) -> None:
    """Wait until so many exchanges have started, and until the last of them has ended.

    An exchange that PACHA starts by itself first waits for the cloud store on a thread apart, so
    a call of the window may come before it (UC-10 E1).

    Args:
        client: The test client of the core's local API.
        headers: The headers that carry the launch key.
        data: The core's data folder.
        count: How many exchanges the log holds then, from the founding on.
    """
    deadline = time.monotonic() + _PATIENCE_SECONDS
    while int(_in_sync_file(data, "SELECT COUNT(*) FROM exchange_log")) < count:
        assert time.monotonic() < deadline, f"fewer than {count} exchanges started"
        threading.Event().wait(0.005)
    # The row comes in the middle of the exchange, and this query runs behind it on the one thread.
    body = {"member": _in_sync_file(data, "SELECT id FROM person ORDER BY rowid LIMIT 1")}
    client.post("/synchronisation/get_exchange_status", json=body, headers=headers)


def _in_sync_file(data: Path, query: str) -> str:
    file = own_file_path(data, Module.SYNCHRONISATION)
    with closing(open_file(file, read_only=True)) as connection:
        return str(connection.execute(query).fetchone()[0])
