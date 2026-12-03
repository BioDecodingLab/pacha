"""The running core's outside services: a release's values, and a journey's replacements.

A journey names its notaries and time servers in the file of PACHA_TEST_SERVICES, because the
pull-request checks reach no network (D-1119). The packed core of an installation never reads
that file, so no setting of an installed PACHA replaces a notary or a time source.
"""

import json
import stat
import sys
from pathlib import Path
from typing import Final

import pytest
from cryptography.hazmat.primitives.serialization import Encoding

from pacha.local_api.outside import (
    RCLONE_VARIABLE,
    REPLACED_SERVICES_VARIABLE,
    ReplacedServicesError,
    outside_services,
    rclone_program,
    release_services,
)
from pacha.synchronisation.adapters.clock import TIME_SERVERS, SntpServer, WebStorageTime
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES

_ADDRESS: Final = "http://127.0.0.1:41234/"


def _root_file(folder: Path) -> Path:
    # Any certificate serves as the root of a replaced notary, so the test takes a release's.
    path = folder / "root.pem"
    path.write_bytes(PACHA_NOTARIES[-1].root.public_bytes(Encoding.PEM))
    return path


def _replaced(folder: Path, content: object) -> dict[str, str]:
    path = folder / "services.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return {REPLACED_SERVICES_VARIABLE: str(path), "PATH": ""}


def test_the_window_s_rclone_comes_before_the_one_on_the_path(tmp_path: Path) -> None:
    named = tmp_path / "bundled" / "rclone"

    assert rclone_program({RCLONE_VARIABLE: str(named), "PATH": ""}) == named


def test_a_core_from_the_source_finds_rclone_on_the_path(tmp_path: Path) -> None:
    # Windows finds a program by the extension that its PATHEXT lists, so rclone's file there
    # is «rclone.exe» (D-1119).
    program = tmp_path / ("rclone.exe" if sys.platform == "win32" else "rclone")
    program.write_text("#!/bin/sh\n", encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IXUSR)

    assert rclone_program({"PATH": str(tmp_path)}) == program


def test_a_computer_without_rclone_names_none(tmp_path: Path) -> None:
    assert rclone_program({"PATH": str(tmp_path)}) is None


def test_a_release_asks_its_notaries_and_the_three_time_servers() -> None:
    release = release_services({"PATH": ""})

    assert release.notaries == PACHA_NOTARIES
    assert len(release.time.outside) == len(("windows", "google", "cloudflare"))
    assert all(isinstance(source, SntpServer) for source in release.time.outside)
    assert not any(isinstance(source, WebStorageTime) for source in release.time.outside)
    assert release.time.drive is None


def test_a_journey_s_file_replaces_the_notaries_and_the_time_servers(tmp_path: Path) -> None:
    root = _root_file(tmp_path)
    notary = {"name": "Invented notary", "address": _ADDRESS, "root": str(root)}
    content = {"notaries": [notary], "time_servers": ["127.0.0.1:41235"]}

    services = outside_services(_replaced(tmp_path, content), packed=False)

    (listed,) = services.notaries
    assert (listed.name, listed.address) == ("Invented notary", _ADDRESS)
    assert listed.root.public_bytes(Encoding.PEM) == root.read_bytes()
    assert len(listed.root_sha256) == len("0" * 64)
    (server,) = services.time.outside
    assert isinstance(server, SntpServer)


def test_a_service_that_the_file_leaves_out_keeps_the_release_s_value(tmp_path: Path) -> None:
    services = outside_services(_replaced(tmp_path, {"time_servers": ["::1:123"]}), packed=False)

    assert services.notaries == PACHA_NOTARIES
    assert len(services.time.outside) == 1


def test_a_file_of_notaries_alone_keeps_the_release_s_time_servers(tmp_path: Path) -> None:
    notary = {"name": "Invented notary", "address": _ADDRESS, "root": str(_root_file(tmp_path))}

    services = outside_services(_replaced(tmp_path, {"notaries": [notary]}), packed=False)

    assert len(services.time.outside) == len(TIME_SERVERS)
    assert all(isinstance(source, SntpServer) for source in services.time.outside)
    assert services.time.drive is None


def test_the_packed_core_never_reads_the_file(tmp_path: Path) -> None:
    # The file does not even exist, so a read would fail.
    environment = {REPLACED_SERVICES_VARIABLE: str(tmp_path / "missing.json"), "PATH": ""}

    services = outside_services(environment, packed=True)

    assert services.notaries == PACHA_NOTARIES
    assert len(services.time.outside) == len(("windows", "google", "cloudflare"))


@pytest.mark.parametrize(
    "content",
    [
        {"notaries": [], "clock": "fast"},
        {"time_servers": ["time.example.org"]},
        {"time_servers": [":123"]},
        {"notaries": [{"name": "N", "address": _ADDRESS, "root": "missing.pem"}]},
        {"time_servers": "127.0.0.1:123"},
    ],
    ids=["unknown field", "no port", "no host", "missing root", "not a list"],
)
def test_a_file_that_pacha_cannot_read_stops_the_start(tmp_path: Path, content: object) -> None:
    with pytest.raises(ReplacedServicesError):
        outside_services(_replaced(tmp_path, content), packed=False)


def test_a_missing_file_stops_the_start(tmp_path: Path) -> None:
    environment = {REPLACED_SERVICES_VARIABLE: str(tmp_path / "missing.json"), "PATH": ""}

    with pytest.raises(ReplacedServicesError, match=REPLACED_SERVICES_VARIABLE):
        outside_services(environment, packed=False)
