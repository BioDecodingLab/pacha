"""The core's version, the progress and end of its downloads, and the looks that it never makes.

``Core.open`` composes the core with fixed parts. The shell's file and the outbox's view are
real, and a fake or nothing stands for the folder of releases.
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import logging
import threading
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest

from pacha.desktop_shell.changes import ShellList
from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.downloads import Ended, Report
from pacha.desktop_shell.ports import ReleaseFilesPort
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.tables import open_own_file
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread, KernelPorts
from pacha.local_api.core_thread import EXCHANGE_TICK
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.shell_releases import releases_of
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.ports import SecretStoreError
from tests.support.annotation import KEY
from tests.support.clock import FakeClock
from tests.support.releases import FakeReleaseFiles

MEMBER: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"


def _ports() -> KernelPorts:
    history = NoRecordFileRead()
    return KernelPorts(history, history, history, FakeClock(), KEY)


def test_the_core_gives_the_shell_the_version_that_the_window_handed_it(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Version] = []

    def spy(
        folder: Path, work: BackgroundWork, running: Version, files: ReleaseFilesPort
    ) -> Releases:
        seen.append(running)
        return releases_of(folder, work, running, files)

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", spy)

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed(), running=Version(1, 3))):
        pass

    assert seen == [Version(1, 3)]


def test_a_core_opened_without_a_version_counts_as_the_first_one(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Version] = []

    def spy(
        folder: Path, work: BackgroundWork, running: Version, files: ReleaseFilesPort
    ) -> Releases:
        seen.append(running)
        return releases_of(folder, work, running, files)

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

    def started_with_a_copy(
        folder: Path, work: BackgroundWork, running: Version, files: ReleaseFilesPort
    ) -> Releases:
        # The core's thread runs this, so the shell's file serves the report.
        parts = releases_of(folder, work, running, files)
        progress = work.start(TaskKind.DOWNLOAD, PersonId(UUID(MEMBER)), 10**12)
        parts.downloads.start(progress, copies_until_told, "NotDownloaded")
        return parts

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", started_with_a_copy)

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed())):
        assert copying.wait(10)

    with open_own_file(data_folder) as own:
        rows = own.connection.execute("SELECT kind, state FROM background_task").fetchall()
    assert rows == [("Download", "Cancelled")]


class _HearsTheBytes(ChangeFeed):
    """A change feed that notes when a named list of background work holds a copy's first byte."""

    def __init__(self, data_folder: Path) -> None:
        super().__init__()
        self._file = own_file_path(data_folder, Module.DESKTOP_SHELL)
        self.heard = threading.Event()

    def announce(self, changed: ShellList) -> None:
        if changed is ShellList.BACKGROUND_TASKS:
            with closing(open_file(self._file, read_only=True)) as other:
                if other.execute("SELECT max(units_done) FROM progress_record").fetchone()[0] == 1:
                    self.heard.set()
        super().announce(changed)


def test_the_running_core_names_a_download_s_progress_with_no_call_of_the_window(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    over = threading.Event()

    def copies_one_byte(report: Report) -> Ended:
        report(1)
        over.wait(30)
        return Ended(TaskState.CANCELLED)

    def started_with_a_copy(
        folder: Path, work: BackgroundWork, running: Version, files: ReleaseFilesPort
    ) -> Releases:
        parts = releases_of(folder, work, running, files)
        progress = work.start(TaskKind.DOWNLOAD, PersonId(UUID(MEMBER)), 2)
        parts.downloads.start(progress, copies_one_byte, "NotDownloaded")
        return parts

    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", started_with_a_copy)
    feed = _HearsTheBytes(data_folder)

    with CoreThread(lambda: Core.open(data_folder, _ports(), feed), ticks=EXCHANGE_TICK):
        # The clock ticks a minute apart, so only the beat of the downloads writes this soon.
        heard = feed.heard.wait(10)
        over.set()

    assert heard


def _reading(files: FakeReleaseFiles) -> Callable[..., Releases]:
    def over_the_fake(
        folder: Path, work: BackgroundWork, running: Version, port: ReleaseFilesPort
    ) -> Releases:
        del port  # The test reads the folder that it arranges.
        return releases_of(folder, work, running, files)

    return over_the_fake


def test_a_computer_of_nobody_never_reads_the_folder_of_releases(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = FakeReleaseFiles()
    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", _reading(files))

    with CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed())) as core:
        core.tick()

    assert files.reads == 0


def test_a_computer_without_a_trusted_time_looks_at_no_tick_and_logs_nothing_of_it(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    files = FakeReleaseFiles()
    monkeypatch.setattr("pacha.local_api.shell_releases.releases_of", _reading(files))
    # The computer belongs to an organisation, as one whose update rebuilt the file that keeps
    # the clock's error, so only the missing time stops the look (S2 of D-1061).
    monkeypatch.setattr(
        "pacha.local_api.core.FoundedMember.member", lambda _: PersonId(UUID(MEMBER))
    )

    with (
        caplog.at_level(logging.WARNING),
        CoreThread(lambda: Core.open(data_folder, BEFORE_SYNCHRONISATION, ChangeFeed())) as core,
    ):
        core.tick()

    assert files.reads == 0
    assert "look for a new version" not in caplog.text


def test_a_silent_secure_store_leaves_no_line_of_the_look_in_the_log(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def silent(_: object) -> PersonId:
        message = "the secure store does not answer"
        raise SecretStoreError(message)

    monkeypatch.setattr("pacha.local_api.core.FoundedMember.member", silent)

    with (
        caplog.at_level(logging.WARNING),
        CoreThread(lambda: Core.open(data_folder, _ports(), ChangeFeed())) as core,
    ):
        core.tick()

    assert "look for a new version" not in caplog.text
