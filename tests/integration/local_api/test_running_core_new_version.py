"""The running core reads the folder of releases and looks for a new version once a day (D-592).

The core is the one that ``serve`` starts: its signed-in store over a real rclone, a folder of
the node as the network drive, and the founding that a person makes on it. An invented key signs
the releases, and a stopwatch that the test moves carries the trusted time past a day.
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import datetime as dt
import logging
import shutil
from collections.abc import Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.ports import ReleaseFilesPort
from pacha.desktop_shell.releases import Releases, package_suffix_of
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.enforcement import EnforcementPoint
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.outside import OutsideServices
from pacha.local_api.running import open_running_core
from pacha.local_api.shell_releases import releases_of
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.adapters.clock import TimeSources
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
)
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from pacha.synchronisation.domain import folder_name_of
from tests.support.network_drive import FOUNDER_ACCESS
from tests.support.releases import InventedReleaseKey, release
from tests.support.synchronisation import FakeServerTime, FakeStopwatch, InMemoryKeyring
from tools.release_sign import RECORD_SUFFIX

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-new-version"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Cloud Forest Group"
_SOMEONE: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"
_ACCOUNT: Final = "5d7a1c3e-9b24-4f60-8e1a-0c2b6d4f8a93"
_UNREACHABLE: Final = {"exception": "CloudStoreUnavailable"}
_COPY_SECONDS: Final = 60


@dataclass(frozen=True)
class _Running:
    """A running core on a drive with one place, with the handles that the test moves."""

    core: CoreThread
    client: TestClient
    data: Path
    place: Path
    stopwatch: FakeStopwatch
    server: FakeServerTime
    parts: list[Releases]

    def post(self, operation: str, body: Mapping[str, object]) -> tuple[int, object]:
        response = self.client.post(f"/{operation}", json=body, headers=_HEADERS)
        return response.status_code, response.json() if response.content else None

    def found(self) -> str:
        """Found the organisation in the drive's place and give the founder's identifier."""
        details = {
            "organisation_name": _NAME,
            "full_name": "Marta Invented",
            "display_name": "Marta Q.",
            "contact": "marta@example.org",
        }
        body = {"founder": FOUNDER_ACCESS, "place": self.place.as_posix(), "details": details}
        status, answer = self.post("synchronisation/found_organisation", body)
        assert status == 204, answer
        path = own_file_path(self.data, Module.SYNCHRONISATION)
        with closing(open_file(path, read_only=True)) as connection:
            return str(connection.execute("SELECT id FROM person").fetchone()[0])

    def publish(self, version: str) -> str:
        """Copy a release into the folder of releases and give its package's name."""
        package = f"PACHA-{version}{package_suffix_of()}"
        made = release(version, package_name=package)
        folder = self.place / folder_name_of(_NAME) / "shared" / "releases"
        folder.mkdir(exist_ok=True)
        (folder / package).write_bytes(made.package)
        (folder / f"{package}{RECORD_SUFFIX}").write_bytes(made.file)
        return package

    def kept(self, version: str, package: str) -> Path:
        """The path at which a downloaded version waits for the next start."""
        return self.data / "updates" / version / package

    def pass_time(self, hours: int) -> None:
        """Let hours pass on the stopwatch and at the time source, as they pass together."""
        assert self.server.stated is not None
        self.server.stated += dt.timedelta(hours=hours)
        self.stopwatch.advance(dt.timedelta(hours=hours).total_seconds())

    def copies_end(self) -> None:
        """Wait until every copy of a package has ended."""
        assert self.parts[0].downloads.wait(_COPY_SECONDS), "a copy did not end in time"

    def downloads(self, person: str) -> list[object]:
        """Give the states of the person's downloads, once their copies ended and arrived."""
        self.copies_end()
        status, listed = self.post("desktop_shell/list_background_tasks", {"member": person})
        assert status == 200, listed
        assert isinstance(listed, list)
        return [task["state"] for task in listed if task["kind"] == "Download"]

    def listed_downloads(self) -> int:
        """Count the downloads that the shell's file lists, read without any operation."""
        path = own_file_path(self.data, Module.DESKTOP_SHELL)
        with closing(open_file(path, read_only=True)) as connection:
            query = "SELECT count(*) FROM background_task WHERE kind = 'Download'"
            return int(connection.execute(query).fetchone()[0])


@pytest.fixture
def running(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Running]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the running core's tests need rclone on the PATH (D-263)"
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    place = tmp_path / "office drive" / "Proyectos"
    place.mkdir(parents=True)
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(place.parent))
    stopwatch = FakeStopwatch()
    monkeypatch.setattr("pacha.local_api.running.MonotonicStopwatch", lambda: stopwatch)
    monkeypatch.setattr("pacha.local_api.shell_releases.packed_release_key", InventedReleaseKey)
    parts: list[Releases] = []

    def kept_parts(
        folder: Path, work: BackgroundWork, version: Version, files: ReleaseFilesPort
    ) -> Releases:
        parts.append(releases_of(folder, work, version, files))
        return parts[-1]

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", kept_parts)
    data = tmp_path / "pacha"
    data.mkdir()
    feed = ChangeFeed()
    server = FakeServerTime(dt.datetime.now(dt.UTC))
    outside = OutsideServices(
        rclone=Path(rclone),
        notaries=(),
        time=TimeSources((server,)),
        drives=SystemNetworkDrives(),
    )
    with (
        RcloneDaemon(Path(rclone), data / "rclone.conf") as control,
        CoreThread(lambda: open_running_core(data, outside, feed, control, Version(1, 0))) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        yield _Running(core, client, data, place, stopwatch, server, parts)


def test_before_a_sign_in_the_queries_answer_503_and_nothing_is_listed(running: _Running) -> None:
    offer = running.post("desktop_shell/get_update_offer", {"member": _SOMEONE})
    needed = running.post("desktop_shell/get_required_version", {"storage_account": _ACCOUNT})
    running.core.tick()
    download = running.post("desktop_shell/download_new_version", {"member": _SOMEONE})

    assert offer == (503, _UNREACHABLE)
    assert needed == (503, _UNREACHABLE)
    assert download == (204, None)
    assert running.listed_downloads() == 0


def test_after_a_founding_the_first_tick_looks_and_downloads_the_newer_version(
    running: _Running, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A tick before the founding finds no organisation, so it counts no look.
    running.core.tick()
    founder = running.found()
    package = running.publish("1.1")
    admitted: list[tuple[str, str]] = []
    admit = EnforcementPoint.admit

    def noted(
        point: EnforcementPoint,
        action: str,
        actor: PersonId | None,
        arguments: Mapping[str, object],
    ) -> None:
        admitted.append((action, str(actor)))
        admit(point, action, actor, arguments)

    monkeypatch.setattr(EnforcementPoint, "admit", noted)

    running.core.tick()
    downloads = running.downloads(founder)
    offer = running.post("desktop_shell/get_update_offer", {"member": founder})
    needed = running.post("desktop_shell/get_required_version", {"storage_account": _ACCOUNT})

    # The look is an act as any other, so it passes the one enforcement point (D-190).
    assert ("download_new_version", founder) in admitted
    assert downloads == ["Finished"]
    assert running.kept("1.1", package).read_bytes() == b"installer of PACHA 1.1"
    assert isinstance(offer[1], dict)
    assert (offer[0], offer[1]["new_version"]) == (200, "1.1")
    assert needed == (200, "1.1")


def test_the_next_look_waits_for_a_day_of_the_trusted_time(running: _Running) -> None:
    running.found()
    running.publish("1.1")
    running.core.tick()
    running.copies_end()
    package = running.publish("1.2")

    running.pass_time(hours=23)
    running.core.tick()
    running.copies_end()
    within_the_day = running.kept("1.2", package).exists()
    running.pass_time(hours=1)
    running.core.tick()
    running.copies_end()

    assert not within_the_day
    assert running.kept("1.2", package).exists()


def test_a_look_of_a_computer_without_an_organisation_leaves_no_line_in_the_log(
    running: _Running, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        running.core.tick()

    assert "look for a new version" not in caplog.text


def test_a_look_that_fails_leaves_one_line_in_the_log(
    running: _Running, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(_service: object, _member: PersonId) -> None:
        message = "an invented fault of the look"
        raise RuntimeError(message)

    running.found()
    monkeypatch.setattr("pacha.desktop_shell.service.DesktopShell.download_new_version", broken)

    with caplog.at_level(logging.WARNING):
        running.core.tick()

    assert caplog.text.count("the look for a new version stopped: RuntimeError") == 1
