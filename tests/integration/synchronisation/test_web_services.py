"""The person's browser, the test of a storage's address and a form sent to it, on real parts.

The browser is a program on the PATH that notes how PACHA started it, and the storage's address is
a web server on the loopback address (C12 of D-1066, D-1119).
"""

import contextlib
import os
import signal
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final
from urllib.parse import parse_qsl

import pytest

from pacha.local_api.loopback import bind_loopback_socket
from pacha.synchronisation.adapters.browser import LINUX_OPENER, SystemBrowser
from pacha.synchronisation.adapters.store_changes import ApiReply
from pacha.synchronisation.adapters.web_accounts import send_form, status_of
from pacha.synchronisation.ports import CloudStoreError, CloudStoreUnreachableError
from tests.support.web_server import serve_http

_PAGE: Final = "http://127.0.0.1:53682/auth?state=invented"
_WAIT_SECONDS: Final = 60.0

# Each opener writes its note in one move, so the test never reads half a note.
_OPENER: Final = """#!/bin/sh
echo "a browser that writes on its output"
echo "a browser that warns on its error output" >&2
printf '%s %s' "$1" "${LD_LIBRARY_PATH-none}" > "$NOTE.part"
/bin/mv "$NOTE.part" "$NOTE"
"""

# This opener notes its process and then stays, as one does that turns into the browser.
_OPENER_THAT_STAYS: Final = """#!/bin/sh
printf '%s' "$$" > "$NOTE.part"
/bin/mv "$NOTE.part" "$NOTE"
exec /bin/sleep 60
"""

needs_shell: Final = pytest.mark.skipif(
    sys.platform == "win32", reason="Linux's opener is a script that Windows does not run"
)


def _wait_until(done: Callable[[], bool], failure: str) -> None:
    deadline = time.monotonic() + _WAIT_SECONDS
    while not done():
        assert time.monotonic() < deadline, failure
        time.sleep(0.01)


def _open_through(script: str, folder: Path, variables: Mapping[str, str]) -> str:
    """Open the page with a script in place of Linux's opener, and give the script's note."""
    opener, note = folder / LINUX_OPENER, folder / "note"
    opener.write_text(script, encoding="utf-8")
    opener.chmod(0o755)

    SystemBrowser("Linux", {"PATH": str(folder), "NOTE": str(note), **variables}).open(_PAGE)

    _wait_until(note.exists, "the opener never ran")
    return note.read_text(encoding="utf-8")


def _leads_a_group_of_its_own(process: int) -> bool:
    """Tell whether a running process is out of reach of a Ctrl+C that ends the core's group."""
    # mypy checks the code as Windows too, whose os module has no getpgid.
    return sys.platform != "win32" and os.getpgid(process) == process


def _lives(process: int) -> bool:
    """Tell whether the system still lists a process, one that ended uncollected included."""
    try:
        os.kill(process, 0)
    except ProcessLookupError:
        return False
    return True


# SystemBrowser ----------------------------------------------------------------------------------


@needs_shell
@pytest.mark.parametrize(
    ("packed", "libraries", "given"),
    [
        (False, {}, "none"),
        (False, {"LD_LIBRARY_PATH": "/hers"}, "/hers"),
        (True, {"LD_LIBRARY_PATH": "/core"}, "none"),
        (True, {"LD_LIBRARY_PATH": "/core", "LD_LIBRARY_PATH_ORIG": "/hers"}, "/hers"),
    ],
    ids=["from the source", "from the source, her own path", "packed", "packed, her own path"],
)
def test_linux_opens_the_page_with_the_person_s_own_libraries(
    packed: bool,  # noqa: FBT001  # A parameter of the table above.
    libraries: Mapping[str, str],
    given: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # PyInstaller sets this mark in the packed core and nowhere else.
    monkeypatch.setattr(sys, "frozen", packed, raising=False)

    noted = _open_through(_OPENER, tmp_path, libraries)

    assert noted == f"{_PAGE} {given}"


@needs_shell
def test_a_browser_writes_nothing_to_the_outputs_of_the_core(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _open_through(_OPENER, tmp_path, {})

    # The window stops reading the core's output after the port (S9 of D-1061).
    assert capfd.readouterr() == ("", "")


@needs_shell
def test_a_browser_that_stays_open_holds_no_call_and_leaves_the_core_s_group(
    tmp_path: Path,
) -> None:
    opener = int(_open_through(_OPENER_THAT_STAYS, tmp_path, {}))

    # The system names no group for an opener that ended before ``open`` returned.
    try:
        assert _leads_a_group_of_its_own(opener)
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(opener, signal.SIGTERM)
    _wait_until(lambda: not _lives(opener), "the core never collected the ended opener")


def test_a_linux_computer_without_an_opener_fails_the_sign_in(tmp_path: Path) -> None:
    with pytest.raises(CloudStoreError, match="no browser"):
        SystemBrowser("Linux", {"PATH": str(tmp_path)}).open(_PAGE)


@pytest.mark.parametrize("system", ["Windows", "Darwin"])
def test_another_system_opens_the_page_itself_or_fails_the_sign_in(
    system: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages: list[str] = []

    def first_page_only(address: str) -> bool:
        pages.append(address)
        return len(pages) == 1

    monkeypatch.setattr(webbrowser, "open", first_page_only)
    browser = SystemBrowser(system, {})

    browser.open(_PAGE)
    with pytest.raises(CloudStoreError, match="no browser"):
        browser.open(_PAGE)

    assert pages == [_PAGE, _PAGE]


# status_of --------------------------------------------------------------------------------------


def test_a_refusal_without_a_token_is_an_answer() -> None:
    with serve_http("GET", lambda _: (401, b"{}")) as address:
        assert status_of(address) == 401


def test_the_page_of_a_web_filter_never_answers_for_the_storage() -> None:
    with (
        serve_http("GET", lambda _: (200, b"<html>blocked</html>")) as page,
        serve_http("GET", lambda _: (302, b""), location=page) as address,
    ):
        assert status_of(address) == 302


def test_an_address_where_nothing_listens_gives_no_status() -> None:
    with bind_loopback_socket() as silent:
        _, port = silent.getsockname()

        assert status_of(f"http://127.0.0.1:{port}/") is None


def test_an_address_that_takes_the_request_and_stays_silent_gives_no_status() -> None:
    asked_enough = threading.Event()

    def late(_: bytes) -> tuple[int, bytes]:
        asked_enough.wait(_WAIT_SECONDS)
        return 200, b"{}"

    with serve_http("GET", late) as address:
        status = status_of(address, seconds=0.2)
        asked_enough.set()

    assert status is None


# send_form --------------------------------------------------------------------------------------


def test_a_form_reaches_the_storage_and_its_refusal_comes_back_with_its_reason() -> None:
    received: list[dict[str, str]] = []

    def refuse(form: bytes) -> tuple[int, bytes]:
        received.append(dict(parse_qsl(form.decode())))
        return 401, b'{"error": "invalid_client"}'

    with serve_http("POST", refuse) as address:
        reply = send_form(address, {"client_id": "un cliente", "client_secret": "a&b=ñ"})

    assert received == [{"client_id": "un cliente", "client_secret": "a&b=ñ"}]
    assert reply == ApiReply(401, {"error": "invalid_client"})


def test_a_redirect_takes_the_client_s_secret_to_no_other_address() -> None:
    received: list[bytes] = []

    def take(form: bytes) -> tuple[int, bytes]:
        received.append(form)
        return 200, b"{}"

    with (
        serve_http("POST", take) as elsewhere,
        # A redirect of 307 asks the sender to repeat its form at the new address.
        serve_http("POST", lambda _: (307, b""), location=elsewhere) as address,
    ):
        reply = send_form(address, {"client_secret": "invented"})

    assert reply == ApiReply(307, {})
    assert not received


def test_a_form_that_nobody_answers_in_time_finds_the_storage_unreachable() -> None:
    asked_enough = threading.Event()

    def late(_: bytes) -> tuple[int, bytes]:
        asked_enough.wait(_WAIT_SECONDS)
        return 200, b"{}"

    with serve_http("POST", late) as address:
        with pytest.raises(CloudStoreUnreachableError):
            send_form(address, {}, seconds=0.2)
        asked_enough.set()
