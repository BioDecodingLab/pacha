"""Tests of the WebSocket that pushes each changed list of the Desktop shell (D-1059)."""

import threading
from collections.abc import Iterator
from typing import Final

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pacha.desktop_shell.changes import ShellList
from pacha.local_api.app import create_app
from pacha.local_api.changes import CHANGES_PATH, ChangeFeed
from pacha.local_api.launch_key import LaunchKey

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
POLICY_VIOLATION: Final = 1008


@pytest.fixture
def feed() -> ChangeFeed:
    return ChangeFeed()


@pytest.fixture
def client(feed: ChangeFeed) -> Iterator[TestClient]:
    with TestClient(create_app(LaunchKey(THE_KEY), feed=feed)) as test_client:
        yield test_client


def test_a_changed_list_reaches_the_open_socket(client: TestClient, feed: ChangeFeed) -> None:
    with client.websocket_connect(CHANGES_PATH, headers=HEADERS) as socket:
        feed.announce(ShellList.NOTICES)
        message = socket.receive_json()

    assert message == {"list": "notices"}


def test_a_change_announced_from_another_thread_reaches_the_socket(
    client: TestClient, feed: ChangeFeed
) -> None:
    with client.websocket_connect(CHANGES_PATH, headers=HEADERS) as socket:
        announcer = threading.Thread(target=feed.announce, args=(ShellList.HARDWARE_QUEUE,))
        announcer.start()
        announcer.join()
        message = socket.receive_json()

    assert message == {"list": "hardware_queue"}


def test_a_message_from_the_window_changes_nothing(client: TestClient, feed: ChangeFeed) -> None:
    with client.websocket_connect(CHANGES_PATH, headers=HEADERS) as socket:
        socket.send_text("the window sends nothing on this socket")
        feed.announce(ShellList.NOTICES)
        message = socket.receive_json()

    assert message == {"list": "notices"}


def test_every_open_socket_receives_each_change(client: TestClient, feed: ChangeFeed) -> None:
    with (
        client.websocket_connect(CHANGES_PATH, headers=HEADERS) as first,
        client.websocket_connect(CHANGES_PATH, headers=HEADERS) as second,
    ):
        feed.announce(ShellList.BACKGROUND_TASKS)
        messages = [first.receive_json(), second.receive_json()]

    assert messages == [{"list": "background_tasks"}] * 2


def test_the_socket_without_the_key_never_opens(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(CHANGES_PATH),
    ):
        pass

    assert closed.value.code == POLICY_VIOLATION


@pytest.mark.anyio
async def test_changes_close_together_come_once_each_in_the_lists_order() -> None:
    feed = ChangeFeed()

    with feed.subscription() as subscription:
        for changed in (ShellList.NOTICES, ShellList.BACKGROUND_TASKS, ShellList.NOTICES):
            feed.announce(changed)
        lists = await subscription.changed_lists()

    assert lists == [ShellList.BACKGROUND_TASKS, ShellList.NOTICES]


@pytest.mark.anyio
async def test_a_change_announced_before_the_subscription_never_reaches_it() -> None:
    feed = ChangeFeed()
    feed.announce(ShellList.NOTICES)

    with feed.subscription() as subscription:
        feed.announce(ShellList.MEASUREMENT_EVENTS)
        lists = await subscription.changed_lists()

    assert lists == [ShellList.MEASUREMENT_EVENTS]
