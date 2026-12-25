"""Integration tests of the core's start, as the window runs it (S9 of D-1061, D-1119).

Each test starts ``python -m pacha.local_api`` in a data folder of its own, writes the launch key
on the core's standard input and reads the port from its standard output. The core binds a port
that the system chooses, so tests run in parallel without sharing one.
"""

import datetime as dt
import json
import os
import subprocess  # nosec B404 # The tests start the core as the window does.
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
import requests
from websockets.sync.client import connect

from tests.support.file_keyring import BACKEND, keyring_file
from tests.support.local_api import NEW_PERSON

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
MEMBER: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"
STOP_SECONDS: Final = 30
# A time zone 14 hours ahead of UTC, in the POSIX form that Windows reads too, so a line dated
# in local time differs from UTC by far more than a test takes.
FAR_ZONE: Final = "XYZ-14"
# The log dates each line in UTC to the second (QA-5).
LOG_TIME: Final = "%Y-%m-%dT%H:%M:%SZ"


def _start(folder: Path | None, **variables: str) -> subprocess.Popen[str]:
    environment = {name: value for name, value in os.environ.items() if name != "PACHA_DATA_DIR"}
    # Every start asks the secure store for the data folder's key, and the node's store refuses.
    environment["PYTHON_KEYRING_BACKEND"] = BACKEND
    environment.update(variables)
    if folder is not None:
        environment["PACHA_DATA_DIR"] = str(folder)
    return subprocess.Popen(  # nosec B603 # The command is this Python and a fixed module.
        [sys.executable, "-m", "pacha.local_api"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=environment,
    )


def _stop(core: subprocess.Popen[str]) -> int:
    """Close the core's input as the window does when PACHA quits, and wait for its end."""
    assert core.stdin is not None
    core.stdin.close()
    status = core.wait(timeout=STOP_SECONDS)
    for pipe in (core.stdout, core.stderr):
        if pipe is not None:
            pipe.close()
    return status


def _started_with_key(folder: Path, **variables: str) -> tuple[subprocess.Popen[str], int]:
    core = _start(folder, **variables)
    assert core.stdin is not None
    assert core.stdout is not None
    core.stdin.write(f"{THE_KEY}\n")
    core.stdin.flush()
    return core, json.loads(core.stdout.readline())["port"]


@pytest.fixture
def origin(tmp_path: Path) -> Iterator[str]:
    """Start the core with the key, give its origin, and stop it as the window would."""
    core, port = _started_with_key(tmp_path / "pacha-data")
    try:
        yield f"127.0.0.1:{port}"
    finally:
        _stop(core)


def test_a_call_with_the_key_reaches_its_operation(origin: str) -> None:
    response = requests.post(
        f"http://{origin}/desktop_shell/download_new_version",
        json={"member": MEMBER},
        headers=HEADERS,
        timeout=STOP_SECONDS,
    )

    assert response.status_code not in {401, 403, 422}


def test_a_call_without_the_key_is_refused(origin: str) -> None:
    response = requests.post(
        f"http://{origin}/desktop_shell/download_new_version",
        json={"member": MEMBER},
        timeout=STOP_SECONDS,
    )

    assert response.status_code == 401


def test_the_changes_socket_opens_with_the_key(origin: str) -> None:
    with connect(f"ws://{origin}/changes", additional_headers=HEADERS) as socket:
        state = socket.protocol.state.name

    assert state == "OPEN"


def test_the_core_stops_when_the_window_closes_its_input(tmp_path: Path) -> None:
    core, _ = _started_with_key(tmp_path / "pacha-data")

    status = _stop(core)

    assert status == 0
    assert (tmp_path / "pacha-data" / "pacha.log").is_file()


def test_a_refused_act_leaves_one_log_line_with_actor_action_and_utc_time(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "pacha-data"
    core, port = _started_with_key(folder, TZ=FAR_ZONE)
    before = dt.datetime.now(dt.UTC).replace(microsecond=0)
    try:
        # Nobody holds a role in an empty data folder, and create_person asks a coordinator.
        refused = requests.post(
            f"http://127.0.0.1:{port}/synchronisation/create_person",
            json={"coordinator": MEMBER, "person": NEW_PERSON},
            headers=HEADERS,
            timeout=STOP_SECONDS,
        )
    finally:
        _stop(core)
    after = dt.datetime.now(dt.UTC)
    log = (folder / "pacha.log").read_text(encoding="utf-8").splitlines()

    assert refused.status_code == 403
    (line,) = [line for line in log if "create_person" in line]
    stamp, logger, level, message = line.split(" ", 3)
    assert before <= dt.datetime.strptime(stamp, LOG_TIME).replace(tzinfo=dt.UTC) <= after
    assert (logger, level) == ("pacha.local_api.refusals", "WARNING")
    assert message == f"refused act: actor {MEMBER}, action create_person"


def test_the_core_refuses_to_start_without_its_data_folder() -> None:
    core = _start(None)

    _, errors = core.communicate(f"{THE_KEY}\n", timeout=STOP_SECONDS)

    assert core.returncode == 2
    assert "PACHA_DATA_DIR" in errors


def _reported_loss(folder: Path) -> bool:
    """Start the core and stop it, and tell whether it told the window of a lost key."""
    core = _start(folder)
    assert core.stdin is not None
    assert core.stdout is not None
    assert core.stderr is not None
    core.stdin.write(f"{THE_KEY}\n")
    core.stdin.flush()
    lost = json.loads(core.stdout.readline())["keyLost"]
    core.stdin.close()
    said = core.stderr.read() + (folder / "pacha.log").read_text(encoding="utf-8")
    core.wait(timeout=STOP_SECONDS)
    core.stdout.close()
    core.stderr.close()
    # The store keeps the key as hexadecimal text, and no output of the core may show it (QA-0).
    kept = json.loads(keyring_file(folder).read_text(encoding="utf-8")).values()
    assert not any(secret in said for secret in kept)
    return bool(lost)


def test_the_core_tells_the_window_once_that_the_files_lost_their_key(tmp_path: Path) -> None:
    folder = tmp_path / "pacha-data"
    first = _reported_loss(folder)
    keyring_file(folder).unlink()

    after_the_loss = [_reported_loss(folder), _reported_loss(folder)]

    assert not first
    assert after_the_loss == [True, False]


def test_the_core_does_not_start_while_the_secure_store_refuses(tmp_path: Path) -> None:
    folder = tmp_path / "pacha-data"
    core = _start(folder, PYTHON_KEYRING_BACKEND="keyring.backends.fail.Keyring")

    said, errors = core.communicate(f"{THE_KEY}\n", timeout=STOP_SECONDS)

    assert core.returncode == 3
    assert not said
    assert "the secure store refused to keep the key" in errors
    assert "Traceback" not in errors
    assert [path.name for path in folder.iterdir()] == ["pacha.log"]
    assert "the core did not start: the secure store refused" in (folder / "pacha.log").read_text()


@pytest.mark.parametrize("given", ["", "short-key\n"])
def test_the_core_refuses_to_start_without_a_valid_key(tmp_path: Path, given: str) -> None:
    core = _start(tmp_path / "pacha-data")

    _, errors = core.communicate(given, timeout=STOP_SECONDS)

    assert core.returncode == 2
    assert "key" in errors


def test_the_core_refuses_to_start_with_a_file_of_replaced_services_it_cannot_read(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "services.json"
    core = _start(tmp_path / "pacha-data", PACHA_TEST_SERVICES=str(missing))

    _, errors = core.communicate(f"{THE_KEY}\n", timeout=STOP_SECONDS)

    assert core.returncode == 2
    assert "PACHA_TEST_SERVICES" in errors
