"""What ends the sign-in that a person left open, with a real rclone (D-263, D-264).

A core that quits ends it, and so does the end of rclone itself, after which the person signs in
again through the rclone that the core starts (D-1114). The core opens rclone's page with Linux's
opener, which the test replaces by a program that notes the page. A web server on the loopback
address refuses the request without a token in the storage's place, and nobody visits the page, so
no test reaches a storage (D-1119).
"""

import dataclasses
import os
import shutil
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import keyring
import pytest
import requests

from pacha.local_api.__main__ import RCLONE_CONFIG
from pacha.local_api.outside import OutsideServices
from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters import web_accounts
from pacha.synchronisation.adapters.browser import LINUX_OPENER
from pacha.synchronisation.adapters.clock import TimeSources
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from tests.support.network_drive import FakeNetworkDrives
from tests.support.outside import STOP_SECONDS, ServedCore, served_core
from tests.support.rclones import StartedRclones, note_rclones
from tests.support.synchronisation import InMemoryKeyring
from tests.support.web_server import serve_http
from tests.support.web_sign_in import PAGE_PORT, WEB_CLIENT, alone_at_rclone_page

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-0123456789"
_WAIT_SECONDS: Final = 60.0

_OPENER: Final = """#!/bin/sh
echo "$1" >> "{note}"
"""

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="only Linux opens a page through a program on the PATH"
)


@dataclasses.dataclass
class _Storage:
    """The storage's API, which refuses a request without a token once the test lets it.

    Attributes:
        address: Where the API answers.
        asked: Set once the sign-in asked whether the storage answers.
        answers: Set while the storage answers.
    """

    address: str = ""
    asked: threading.Event = dataclasses.field(default_factory=threading.Event)
    answers: threading.Event = dataclasses.field(default_factory=threading.Event)

    def refuse(self, _: bytes) -> tuple[int, bytes]:
        """Refuse the request, as each storage does without a token."""
        self.asked.set()
        self.answers.wait(_WAIT_SECONDS)
        return 401, b"{}"


@dataclasses.dataclass
class _SignIn:
    """One sign-in through the running core, on a thread of its own as the window calls it.

    Attributes:
        core: The running core.
        answers: The status of the core's answer, once it came.
    """

    core: ServedCore
    answers: list[int] = dataclasses.field(default_factory=list)
    thread: threading.Thread = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Start the call."""
        self.thread = threading.Thread(target=self._call)
        self.thread.start()

    def _call(self) -> None:
        answer = requests.post(
            f"{self.core.origin}/synchronisation/get_storage_account",
            json={"storage": "GoogleDrive", "client": WEB_CLIENT.model_dump(mode="json")},
            headers={"Authorization": f"Bearer {_LAUNCH}"},
            timeout=_WAIT_SECONDS,
        )
        self.answers.append(answer.status_code)

    def wait_until(self, reached: Callable[[], bool], failure: str) -> None:
        """Wait for a moment of the sign-in, and fail at once when the sign-in ended before it."""
        deadline = time.monotonic() + _WAIT_SECONDS
        while not reached():
            assert self.thread.is_alive(), f"the sign-in ended too early: {self.answers}"
            assert time.monotonic() < deadline, failure
            time.sleep(0.05)

    def close(self) -> None:
        """Decline a page that the core left open, whose rclone would keep the one port for good."""
        if self.core.thread.is_alive():
            page = f"http://127.0.0.1:{PAGE_PORT}/"
            requests.get(page, params={"error": "access_denied"}, timeout=_WAIT_SECONDS)
            self.core.thread.join(timeout=_WAIT_SECONDS)
        self.thread.join(timeout=_WAIT_SECONDS)


@pytest.fixture
def storage() -> Iterator[_Storage]:
    """Serve the storage's API on the loopback address."""
    played = _Storage()
    with serve_http("GET", played.refuse) as played.address:
        yield played


@pytest.fixture
def note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Replace Linux's opener by a program that notes each page in this file."""
    opener, noted = tmp_path / LINUX_OPENER, tmp_path / "note"
    opener.write_text(_OPENER.format(note=noted), encoding="utf-8")
    opener.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    return noted


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Give the core a data folder of its own."""
    return tmp_path / "pacha"


@pytest.fixture
def rclones(monkeypatch: pytest.MonkeyPatch) -> StartedRclones:
    """Note the trial's rclone, which starts first, and then each rclone of the core."""
    return note_rclones(monkeypatch)


@pytest.fixture
def core(
    data: Path, storage: _Storage, rclones: StartedRclones, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ServedCore]:
    """Run a core with a real rclone while only this test may open rclone's page."""
    google = dataclasses.replace(
        WEB_STORAGES[StorageKind.GOOGLE_DRIVE], account_address=storage.address
    )
    monkeypatch.setattr(web_accounts, "WEB_STORAGES", {StorageKind.GOOGLE_DRIVE: google})
    rclone = shutil.which("rclone")
    assert rclone is not None, "the core signs in through rclone (D-263)"
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    outside = OutsideServices(
        rclone=Path(rclone), notaries=(), time=TimeSources(()), drives=FakeNetworkDrives()
    )
    # The core starts only after the turn began, so the turn tries the page with another rclone.
    with (
        RcloneDaemon(Path(rclone), data.with_name("trial.conf")) as trial_rclone,
        alone_at_rclone_page(trial_rclone),
        served_core(_LAUNCH, data, outside) as served,
    ):
        assert len(rclones.processes) == 2, "the trial and the core each start one rclone"
        yield served


def _refuses_calls(core: ServedCore) -> bool:
    """Tell whether the core has begun to stop, after which it takes no new call."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        return probe.connect_ex(("127.0.0.1", urlsplit(core.origin).port)) != 0


def test_a_core_that_quits_ends_the_sign_in_whose_page_is_still_open(
    core: ServedCore, storage: _Storage, note: Path, data: Path
) -> None:
    storage.answers.set()
    sign_in = _SignIn(core)
    try:
        sign_in.wait_until(note.exists, "the core never opened rclone's page")

        # The core has a minute to end here, while an open page would hold it for four.
        core.stop()
    finally:
        sign_in.close()

    assert note.read_text(encoding="utf-8").startswith(f"http://127.0.0.1:{PAGE_PORT}/auth?state=")
    assert sign_in.answers == [500]
    assert WEB_CLIENT.client_id not in (data / RCLONE_CONFIG).read_text(encoding="utf-8")


@pytest.mark.usefixtures("note")
def test_a_core_that_quits_ends_the_sign_in_whose_page_opens_only_afterwards(
    core: ServedCore, storage: _Storage
) -> None:
    sign_in = _SignIn(core)
    try:
        sign_in.wait_until(storage.asked.is_set, "the sign-in never asked the storage")

        core.window.close()
        sign_in.wait_until(lambda: _refuses_calls(core), "the core never began to stop")
        storage.answers.set()
        core.thread.join(timeout=STOP_SECONDS)

        assert not core.thread.is_alive(), "the page that opened late held the core"
    finally:
        storage.answers.set()
        sign_in.close()

    assert sign_in.answers == [500]


def test_a_sign_in_fails_when_rclone_ends_and_the_next_one_opens_the_page_again(
    core: ServedCore, storage: _Storage, note: Path, rclones: StartedRclones
) -> None:
    storage.answers.set()
    first = _SignIn(core)
    second = None
    try:
        first.wait_until(note.exists, "the core never opened rclone's page")
        rclones.end_last()
        first.thread.join(timeout=_WAIT_SECONDS)

        second = _SignIn(core)
        second.wait_until(
            lambda: len(note.read_text(encoding="utf-8").splitlines()) == 2,
            "the core never opened the page of the second sign-in",
        )
        core.stop()
    finally:
        first.close()
        if second is not None:
            second.close()

    assert first.answers == [503]
    assert len(rclones.processes) == 3
