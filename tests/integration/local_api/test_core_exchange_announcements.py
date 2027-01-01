"""The running core names each exchange to every window at its start and at its end (UC-10).

The window's pill reads its standing at each name, so it follows each exchange with its dialog
closed (D-1114).
"""

import contextlib
import threading
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from pacha.desktop_shell.changes import ShellList
from pacha.local_api.changes import CHANGES_PATH, ChangeFeed
from tests.support.founded_core import (
    ThreadNotingStore,
    core_over,
    found_in,
    founding_world,
)

_LAUNCH_HEADERS: Final = {
    "Authorization": "Bearer a-key-made-by-the-window-at-launch-for-the-founder"
}
_WAIT_SECONDS: Final = 30


class _GatedStore:
    """Holds each listing of the store at a gate, so a test reads the socket during an exchange."""

    def __init__(self, store: ThreadNotingStore, monkeypatch: pytest.MonkeyPatch) -> None:
        self.gate = threading.Event()
        self.gate.set()
        self.passed = threading.Event()
        self.fails = False
        list_files = store.list_files

        def gated(folder: str) -> object:
            if not self.gate.wait(timeout=_WAIT_SECONDS):
                message = "the test never opened the gate"
                raise TimeoutError(message)
            self.passed.set()
            if self.fails:
                message = "the store broke in a way that no exchange expects"
                raise RuntimeError(message)
            return list_files(folder)

        monkeypatch.setattr(store, "list_files", gated)


def _message(window: WebSocketTestSession) -> ShellList:
    return ShellList(window.receive_json()["list"])


def _next_exchange(window: WebSocketTestSession, feed: ChangeFeed) -> None:
    # A core that names nothing would leave the read waiting for ever, so the test names a list
    # itself after a while, which ends the read and fails the test.
    watchdog = threading.Timer(2 * _WAIT_SECONDS, feed.announce, [ShellList.MEASUREMENT_EVENTS])
    watchdog.start()
    try:
        heard = _message(window)
        while heard not in (ShellList.EXCHANGE, ShellList.MEASUREMENT_EVENTS):
            heard = _message(window)
    finally:
        watchdog.cancel()
    assert heard is ShellList.EXCHANGE, "the core never named the exchange"


@pytest.mark.parametrize("fails", [False, True], ids=["completes", "breaks"])
def test_an_exchange_is_named_at_its_start_and_at_its_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, fails: bool
) -> None:
    feed = ChangeFeed()
    data = tmp_path / "pacha"
    with (
        founding_world(tmp_path, monkeypatch) as (world, store),
        core_over(world, store, data, feed=feed) as (_, client),
    ):
        founder = found_in(client, data)
        # The founding owes an exchange, which the core runs after the answer and before its next
        # call. This call returns once that exchange has ended, so the gate holds ours alone.
        client.post(
            "/synchronisation/get_exchange_status",
            json={"member": founder},
            headers=_LAUNCH_HEADERS,
        )
        gated = _GatedStore(store, monkeypatch)
        with client.websocket_connect(CHANGES_PATH, headers=_LAUNCH_HEADERS) as window:
            gated.gate.clear()
            gated.fails = fails
            asked = threading.Thread(target=_ask_for_an_exchange, args=(client, founder))
            asked.start()
            _next_exchange(window, feed)
            named_while_running = not gated.passed.is_set()
            gated.gate.set()
            asked.join(timeout=_WAIT_SECONDS)
            feed.announce(ShellList.MEASUREMENT_EVENTS)
            after: list[ShellList] = []
            while ShellList.MEASUREMENT_EVENTS not in after:
                after.append(_message(window))

    assert named_while_running
    assert after.count(ShellList.EXCHANGE) == 1


def _ask_for_an_exchange(client: TestClient, founder: str) -> None:
    body = {"member": founder, "trigger": "Request", "scope": "RecordsAndMedia"}
    # The test client raises here what the broken exchange raised in the core.
    with contextlib.suppress(RuntimeError):
        client.post("/synchronisation/synchronise", json=body, headers=_LAUNCH_HEADERS)
