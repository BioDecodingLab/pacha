"""The founding of an organisation and the parts of its exchanges, for tests of a composed core."""

from collections.abc import Mapping

from fastapi.testclient import TestClient

from pacha.shared_kernel.dtos import SharedFolder
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_sources import ExchangeServices, FolderList
from pacha.synchronisation.ports import CloudStore
from tests.support.exchange_world import FakeStampChecker, World


def world_services(world: World, cloud: CloudStore, shared: SharedFolder) -> ExchangeServices:
    """Give a composed core the parts of its exchanges from a test's world.

    Args:
        world: The test's notaries, clock and countersigned keys.
        cloud: The cloud store that the test arranges.
        shared: The one folder that the computer exchanges.

    Returns:
        The parts that every exchange of the core uses.
    """
    return ExchangeServices(
        cloud=cloud,
        folders=FolderList((shared,)),
        notary=NotaryList(world.notaries, world.stopwatch),
        stamps=FakeStampChecker(),
        countersigned=world.registry,
        time=world.clock,
    )


def found_on_network_drive(
    client: TestClient, headers: Mapping[str, str], name: str, place: str
) -> None:
    """Found an organisation on a network drive, with an invented founder, through the local API.

    Args:
        client: The test client of the composed core's local API.
        headers: The headers that carry the launch key.
        name: The organisation's invented name.
        place: The storage place that holds the organisation's folders.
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
