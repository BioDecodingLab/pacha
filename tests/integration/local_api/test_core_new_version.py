"""The running core answers the three operations on a new version while no adapter serves them.

The folder of releases and PACHA's release key wait for the release tasks, so the core composes
stand-ins that refuse each call, and the local API answers 501 for each operation (D-1114). The
outbox's view and the shell's file are real, and the core opens them.
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import threading
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.downloads import Ended, Report
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.tables import open_own_file
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.shell_releases import releases_of
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.work import BackgroundWork
from tests.support.annotation import KEY
from tests.support.clock import FakeClock

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
MEMBER: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"
ACCOUNT: Final = str(UUID("5d7a1c3e-9b24-4f60-8e1a-0c2b6d4f8a93"))
NOT_BUILT: Final = {"exception": "OperationNotBuilt"}


@pytest.mark.parametrize(
    ("operation", "body"),
    [
        ("download_new_version", {"member": MEMBER}),
        ("get_update_offer", {"member": MEMBER}),
        ("get_required_version", {"storage_account": ACCOUNT}),
    ],
)
def test_each_operation_on_a_new_version_answers_501_until_the_release_tasks_build_its_parts(
    data_folder: Path, operation: str, body: dict[str, str]
) -> None:
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, history, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as client,
    ):
        answer = client.post(f"/desktop_shell/{operation}", json=body, headers=HEADERS)

    assert answer.status_code == 501
    assert answer.json() == NOT_BUILT


def _ports() -> KernelPorts:
    history = NoRecordFileRead()
    return KernelPorts(history, history, history, FakeClock(), KEY)


def test_the_core_gives_the_shell_the_version_that_the_window_handed_it(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Version] = []

    def spy(folder: Path, work: BackgroundWork, running: Version) -> Releases:
        seen.append(running)
        return releases_of(folder, work, running)

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", spy)

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed(), running=Version(1, 3))):
        pass

    assert seen == [Version(1, 3)]


def test_a_core_opened_without_a_version_counts_as_the_first_one(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Version] = []

    def spy(folder: Path, work: BackgroundWork, running: Version) -> Releases:
        seen.append(running)
        return releases_of(folder, work, running)

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", spy)

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed())):
        pass

    assert seen == [Version(0)]


def test_closing_the_core_stops_a_download_in_flight_and_ends_its_task_cancelled(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copying = threading.Event()

    def copies_until_told(report: Report) -> Ended:
        done = 0
        while report(done):
            done += 1
            copying.set()
        return Ended(TaskState.CANCELLED)

    def started_with_a_copy(folder: Path, work: BackgroundWork, running: Version) -> Releases:
        # The core's thread runs this, so the shell's file serves the report.
        parts = releases_of(folder, work, running)
        progress = work.start(TaskKind.DOWNLOAD, PersonId(UUID(MEMBER)), 10**12)
        parts.downloads.start(progress, copies_until_told, "NotDownloaded")
        return parts

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", started_with_a_copy)

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed())):
        assert copying.wait(10)

    with open_own_file(data_folder) as own:
        rows = own.connection.execute("SELECT kind, state FROM background_task").fetchall()
    assert rows == [("Download", "Cancelled")]
