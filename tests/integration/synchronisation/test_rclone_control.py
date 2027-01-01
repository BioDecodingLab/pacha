"""RcloneControl turns each odd answer of the remote control into the cloud store's exceptions.

A web server on the loopback address stands in for rclone and gives answers that rclone's
documentation does not promise, so a changed rclone fails loudly instead of corrupting a listing
(D-263, D-1047).
"""

import json
import sys
import threading
from pathlib import Path

import pytest

from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    StoredFileMissingError,
)
from tests.support.rclones import listening_at, note_rclones, rclone_on_path
from tests.support.web_server import Reply, serve_http


def _answer(status: int, body: bytes) -> Reply:
    def reply(_: bytes) -> tuple[int, bytes]:
        return status, body

    return reply


def test_an_answer_that_is_not_a_json_object_raises() -> None:
    with serve_http("POST", _answer(200, b"[1, 2]")) as address:
        control = RcloneControl(listening_at(address))

        with pytest.raises(CloudStoreError, match="not a JSON object"):
            control.call("core/version", {})


def test_an_answer_that_is_not_json_raises() -> None:
    with serve_http("POST", _answer(200, b"<html>proxy</html>")) as address:
        store = RcloneStore(RcloneControl(listening_at(address)), "/store")

        with pytest.raises(CloudStoreError, match="not JSON"):
            store.list_files("shared")
        with pytest.raises(CloudStoreError, match="not JSON"):
            store.remove_file("shared/a.jsonl")


@pytest.mark.parametrize(
    ("status", "answer", "shown"),
    [
        (200, b'token = {"access_token": "invented-token"}', "an answer left out here"),
        (200, b'["invented-token"]', "an answer left out here"),
        (500, b"invented-token", "status 500: an answer left out here"),
        (502, b'["invented-token"]', "status 502: an answer left out here"),
        (500, b'{"input": {"token": "invented-token"}}', "status 500: an answer left out here"),
        (500, b'{"error": "no such type", "input": "invented-token"}', "500: no such type"),
    ],
    ids=[
        "not JSON",
        "not an object",
        "a refusal that is not JSON",
        "a refusal that is not an object",
        "a refusal without rclone's words",
        "a refusal with rclone's words",
    ],
)
def test_an_answer_about_a_remote_s_settings_stays_out_of_the_error(
    status: int, answer: bytes, shown: str
) -> None:
    with serve_http("POST", _answer(status, answer)) as address:
        control = RcloneControl(listening_at(address))

        with pytest.raises(CloudStoreError, match=shown) as caught:
            control.call("config/create", {"name": "pacha-drive-1"})

    assert "invented-token" not in str(caught.value)


def test_a_listing_in_an_undocumented_form_raises() -> None:
    listing = json.dumps({"list": [{"Path": 7, "Size": "large"}]}).encode()
    with serve_http("POST", _answer(200, listing)) as address:
        store = RcloneStore(RcloneControl(listening_at(address)), "/store")

        with pytest.raises(CloudStoreError, match="form PACHA does not read"):
            store.list_files("shared")


def test_a_refusal_without_json_keeps_rclone_text() -> None:
    with serve_http("POST", _answer(500, b"disk full")) as address:
        control = RcloneControl(listening_at(address))

        with pytest.raises(CloudStoreError, match="status 500: disk full"):
            control.call("operations/mkdir", {})


def test_a_refusal_with_json_names_rclone_error() -> None:
    body = json.dumps({"error": "quota exceeded", "status": 403}).encode()
    with serve_http("POST", _answer(403, body)) as address:
        control = RcloneControl(listening_at(address))

        with pytest.raises(CloudStoreError, match="status 403: quota exceeded"):
            control.call("operations/uploadfile", {})


def test_a_missing_path_raises_stored_file_missing() -> None:
    body = json.dumps({"error": "object not found", "status": 404}).encode()
    with serve_http("POST", _answer(404, body)) as address:
        control = RcloneControl(listening_at(address))

        with pytest.raises(StoredFileMissingError, match="object not found"):
            control.call("operations/deletefile", {})


def test_a_program_that_never_listens_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Python runs the folder's file «rcd», the daemon's first argument, which writes nothing and
    # sleeps past every wait of the test. GNU «yes» served here before, but it refuses the
    # option «--rc-addr» and ends at once.
    (tmp_path / "rcd").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    started = note_rclones(monkeypatch)
    daemon = RcloneDaemon(Path(sys.executable), tmp_path / "rclone.conf", start_timeout=0.5)

    with (
        pytest.raises(CloudStoreUnreachableError, match=r"within 0\.5 s, although it kept running"),
        daemon,
    ):
        pytest.fail("a program that never listens has no remote control")

    assert started.tries == 1
    (process,) = started.processes
    # The program gives 0 when it sleeps to its end, and another code when the daemon ended it.
    assert process.returncode not in {None, 0}


def test_a_program_that_listens_and_never_quits_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = (
        "import sys, time",
        "print('Serving remote control on http://127.0.0.1:9/', file=sys.stderr, flush=True)",
        "time.sleep(60)",
    )
    (tmp_path / "rcd").write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    started = note_rclones(monkeypatch)

    with RcloneDaemon(Path(sys.executable), tmp_path / "rclone.conf", stop_timeout=0.5):
        pass

    (process,) = started.processes
    # The program gives 0 when it sleeps to its end, and another code when the daemon ended it.
    assert process.returncode not in {None, 0}


def test_an_rclone_that_the_system_gives_no_thread_for_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = note_rclones(monkeypatch)

    def refuse(_: threading.Thread) -> None:
        message = "can't start new thread"
        raise RuntimeError(message)

    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", refuse)
        with pytest.raises(CloudStoreUnreachableError, match="can't start new thread"):
            RcloneDaemon(rclone_on_path(), tmp_path / "rclone.conf").ensure_running()

    (process,) = started.processes
    assert process.returncode is not None


def test_a_program_that_ends_before_it_listens_is_named_with_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Python takes the daemon's first argument, «rcd», for a script that the folder lacks, so it
    # ends at once with code 2 on every system.
    monkeypatch.chdir(tmp_path)

    with (
        pytest.raises(CloudStoreUnreachableError, match="rclone ended with code 2 before"),
        RcloneDaemon(Path(sys.executable), tmp_path / "rclone.conf", start_timeout=60.0),
    ):
        pytest.fail("a program that ends at once has no remote control")
