"""Tests of the local API's application: no address of its own, and the launch key on every call."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pacha.local_api.app import create_app
from pacha.local_api.launch_key import LaunchKey

THE_KEY = "a-key-made-by-the-window-at-launch-0123456789"
# Starlette's test client reports the guard's close as this code; a real server answers the
# same close with HTTP 403 before the handshake, as the ASGI specification requires.
POLICY_VIOLATION = 1008


def _probe() -> dict[str, str]:
    return {"reached": "yes"}


async def _probe_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    await websocket.send_text("reached")
    await websocket.close()


@pytest.fixture
def app() -> FastAPI:
    application = create_app(LaunchKey(THE_KEY))
    # A probe address stands in for the catalog's operations, which later tasks add (S1 of D-1061).
    application.add_api_route("/probe", _probe)
    application.add_api_websocket_route("/probe-socket", _probe_socket)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def test_a_new_application_has_no_address_of_its_own() -> None:
    application = create_app(LaunchKey(THE_KEY))

    paths = [getattr(route, "path", None) for route in application.routes]

    assert paths == []


def test_a_request_with_the_launch_key_reaches_its_address(client: TestClient) -> None:
    response = client.get("/probe", headers={"Authorization": f"Bearer {THE_KEY}"})

    assert response.status_code == 200
    assert response.json() == {"reached": "yes"}


def test_the_scheme_name_may_come_in_any_case(client: TestClient) -> None:
    response = client.get("/probe", headers={"Authorization": f"bearer {THE_KEY}"})

    assert response.status_code == 200


def test_a_request_without_a_key_is_refused(client: TestClient) -> None:
    response = client.get("/probe")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_request_with_another_key_is_refused(client: TestClient) -> None:
    response = client.get("/probe", headers={"Authorization": f"Bearer {THE_KEY}x"})

    assert response.status_code == 401


def test_a_request_with_the_key_in_another_scheme_is_refused(
    client: TestClient,
) -> None:
    response = client.get("/probe", headers={"Authorization": f"Basic {THE_KEY}"})

    assert response.status_code == 401


def test_an_unknown_address_without_a_key_is_refused_before_routing(
    client: TestClient,
) -> None:
    response = client.get("/no-such-address")

    assert response.status_code == 401


def test_the_refusal_never_echoes_the_key(client: TestClient) -> None:
    response = client.get("/probe", headers={"Authorization": f"Bearer {THE_KEY}x"})

    assert THE_KEY not in response.text


def test_a_socket_with_the_launch_key_is_accepted(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {THE_KEY}"}

    with client.websocket_connect("/probe-socket", headers=headers) as socket:
        message = socket.receive_text()

    assert message == "reached"


def test_a_socket_without_a_key_is_closed_before_it_opens(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect("/probe-socket"),
    ):
        pass

    assert closed.value.code == POLICY_VIOLATION
