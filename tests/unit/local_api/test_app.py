"""Tests of the local API's application: its addresses, its launch key and its refusal of pages."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from starlette.websockets import WebSocketDisconnect

from pacha.local_api.app import create_app
from pacha.local_api.changes import CHANGES_PATH
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import catalog_operations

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


def test_a_new_application_serves_each_operation_and_the_changes_socket_only() -> None:
    application = create_app(LaunchKey(THE_KEY))

    addresses = sorted(r.path for r in application.routes if isinstance(r, APIRoute))
    sockets = [r.path for r in application.routes if isinstance(r, APIWebSocketRoute)]

    assert addresses == sorted(operation.path for operation in catalog_operations())
    assert sockets == [CHANGES_PATH]
    assert len(application.routes) == len(addresses) + len(sockets)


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


@pytest.mark.parametrize("header", ["Origin", "Sec-Fetch-Site"])
def test_a_request_that_a_web_page_sends_is_refused_even_with_the_key(
    client: TestClient, header: str
) -> None:
    headers = {"Authorization": f"Bearer {THE_KEY}", header: "http://127.0.0.1:5173"}

    response = client.get("/probe", headers=headers)

    assert response.status_code == 403
    assert "reached" not in response.text


@given(origin=st.text(alphabet=st.characters(min_codepoint=0x21, max_codepoint=0x7E)))
def test_any_origin_at_all_is_refused(origin: str) -> None:
    application = create_app(LaunchKey(THE_KEY))
    application.add_api_route("/probe", _probe)
    headers = {"Authorization": f"Bearer {THE_KEY}", "Origin": origin}

    with TestClient(application) as test_client:
        response = test_client.get("/probe", headers=headers)

    assert response.status_code == 403


def test_a_socket_that_a_web_page_opens_is_closed_before_it_opens(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {THE_KEY}", "Origin": "https://example.org"}

    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect("/probe-socket", headers=headers),
    ):
        pass

    assert closed.value.code == POLICY_VIOLATION


def test_the_application_serves_no_schema_and_no_documentation_page(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {THE_KEY}"}

    statuses = {path: client.get(path, headers=headers).status_code for path in _SCHEMA_PATHS}

    assert statuses == dict.fromkeys(_SCHEMA_PATHS, 404)


_SCHEMA_PATHS = ("/openapi.json", "/docs", "/redoc")
