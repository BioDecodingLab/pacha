"""The core that a journey of the window runs: its services, its time and its founding (D-1119).

A journey starts ``python -m tests.support.journey_core <folder>`` where the window would start
the packed core. These tests check that the program names a readable file of services, that its
time server states the present, that the core it starts founds an organisation on the journey's
drive and then names the founder, and that no setting of the program reaches a packed core.
"""

import datetime as dt
import json
import os
import socket
import subprocess  # nosec B404 # The tests start the journey's core as a journey does.
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import requests

from pacha.local_api.outside import REPLACED_SERVICES_VARIABLE, outside_services
from pacha.synchronisation.adapters.network_drives import NETWORK_DRIVES_VARIABLE
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES
from tests.support.journey_core import (
    KEYRING_VARIABLE,
    PLACE_NAME,
    SERVICES_FILE,
    journey_services,
)
from tests.support.network_drive import FOUNDER_ACCESS

_KEY: Final = "a-key-made-by-the-journey-for-its-own-core-0123456789"
_HEADERS: Final = {"Authorization": f"Bearer {_KEY}"}
_WAIT: Final = 120
_NTP_UNIX_OFFSET: Final = 2_208_988_800
"""The seconds between 1900, where the time protocol counts from, and 1970."""
_NTP_QUERY: Final = bytes([0x1B]) + bytes(47)
_DETAILS: Final = {
    "organisation_name": "Invented Journey Group",
    "full_name": "Marta Invented",
    "display_name": "Marta Q.",
    "contact": "marta@example.org",
}


def _stated_by(port: int) -> dt.datetime:
    """Ask a time server of the loopback address for its time."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.settimeout(10)
        udp.sendto(_NTP_QUERY, ("127.0.0.1", port))
        reply, _ = udp.recvfrom(1024)
    seconds = int.from_bytes(reply[40:44]) - _NTP_UNIX_OFFSET
    return dt.datetime.fromtimestamp(seconds, dt.UTC)


def test_the_services_of_a_journey_form_a_file_that_the_core_reads(tmp_path: Path) -> None:
    with journey_services(tmp_path) as environment:
        services = outside_services({**environment}, packed=False)

        assert len(services.notaries) == 2
        assert {notary.name for notary in services.notaries} == {
            "Invented notary A",
            "Invented notary B",
        }
        assert all(notary.address.startswith("http://127.0.0.1:") for notary in services.notaries)
        assert (Path(environment[NETWORK_DRIVES_VARIABLE]) / PLACE_NAME).is_dir()
        assert Path(environment["PACHA_DATA_DIR"]).parent == tmp_path
        assert environment[KEYRING_VARIABLE].endswith("InMemoryKeyring")


def test_a_packed_core_ignores_the_file_of_a_journey(tmp_path: Path) -> None:
    with journey_services(tmp_path) as environment:
        services = outside_services({**environment}, packed=True)

        assert services.notaries == PACHA_NOTARIES
        assert REPLACED_SERVICES_VARIABLE in environment


def test_the_time_server_of_a_journey_states_the_present_at_each_query(tmp_path: Path) -> None:
    with journey_services(tmp_path):
        (server,) = json.loads((tmp_path / SERVICES_FILE).read_text(encoding="utf-8"))[
            "time_servers"
        ]
        port = int(server.rpartition(":")[2])
        before = dt.datetime.now(dt.UTC).replace(microsecond=0)

        first = _stated_by(port)
        second = _stated_by(port)

    after = dt.datetime.now(dt.UTC)
    assert before <= first <= second <= after


@contextmanager
def _running_core(folder: Path) -> Iterator[str]:
    """Start the journey's core as the journey does, give its origin and stop it."""
    environment = {name: value for name, value in os.environ.items() if name != "PACHA_DATA_DIR"}
    core = subprocess.Popen(  # noqa: S603  # The command is this Python, a fixed module and the test's own folder.
        [sys.executable, "-m", "tests.support.journey_core", str(folder)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=environment,
    )
    assert core.stdin is not None
    assert core.stdout is not None
    try:
        core.stdin.write(f"{_KEY}\n")
        core.stdin.flush()
        yield f"http://127.0.0.1:{json.loads(core.stdout.readline())['port']}"
    finally:
        core.stdin.close()
        assert core.wait(timeout=_WAIT) == 0
        core.stdout.close()


def _post(origin: str, address: str, body: Mapping[str, object]) -> requests.Response:
    return requests.post(f"{origin}{address}", json=body, headers=_HEADERS, timeout=_WAIT)


def test_the_core_of_a_journey_founds_on_its_drive_and_then_names_the_founder(
    tmp_path: Path,
) -> None:
    place = (tmp_path / "drive" / PLACE_NAME).as_posix()

    with _running_core(tmp_path) as origin:
        before = _post(origin, "/synchronisation/get_signed_in_person", {})
        places = _post(origin, "/synchronisation/list_storage_places", {"access": FOUNDER_ACCESS})
        founded = _post(
            origin,
            "/synchronisation/found_organisation",
            {"founder": FOUNDER_ACCESS, "place": place, "details": _DETAILS},
        )
        after = _post(origin, "/synchronisation/get_signed_in_person", {})

    assert (before.status_code, before.json()) == (200, None)
    assert [item["place"] for item in places.json()] == [place]
    assert founded.status_code == 204, founded.text
    named = after.json()
    assert named["display_name"] == "Marta Q."
    assert named["organisation_name"] == "Invented Journey Group"
    assert named["roles"] == ["coordinator"]
