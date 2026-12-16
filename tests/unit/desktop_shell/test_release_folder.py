"""The folder of releases: which record it offers, what it requires and how it downloads."""

import hashlib
import itertools
import logging
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.desktop_shell.domain import Version, VersionRecord
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.desktop_shell.releases import (
    EVERY_PACKAGE,
    PARTIAL_SUFFIX,
    RECORD_FILE,
    VERSION_DOWNLOAD,
    DownloadFailure,
    ReleaseFolder,
    package_suffix_of,
)
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import StorageAccountId, TaskId
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import (
    COPY_SECONDS,
    OTHER_KEY,
    RUNNING,
    FakeReleaseFiles,
    InventedReleaseKey,
    Release,
    record_file,
    release,
)

_ACCOUNT = StorageAccountId("alba.ferrer@example.org")


class _World:
    """A folder of releases over fakes, with the shell's real list of background work."""

    def __init__(
        self, shell: ShellSetup, updates: Path, package_suffix: str | None = EVERY_PACKAGE
    ) -> None:
        self.shell = shell
        self.updates = updates
        self.files = FakeReleaseFiles()
        self.key = InventedReleaseKey()
        self.folder = ReleaseFolder(
            self.files, self.key, shell.work, updates, RUNNING, package_suffix=package_suffix
        )

    def start_download(self, offer: Release) -> TaskId:
        """List a download task and start the folder's download of the offer in it."""
        progress = self.shell.start(TaskKind.DOWNLOAD)
        self.folder.fetch_version(offer.record, self.shell.task(progress.task))
        return progress.task

    def finish_download(self) -> None:
        """Wait for the copy on its thread, then deliver its end here, as the shell does."""
        assert self.folder.downloads.wait(COPY_SECONDS), "the copy did not end in time"
        self.folder.downloads.deliver()

    def download(self, offer: Release) -> TaskId:
        """Download the offer to its end and give the task."""
        task = self.start_download(offer)
        self.finish_download()
        return task

    def kept(self, offer: Release) -> Path:
        """Name the file where the folder keeps a downloaded package."""
        return self.updates / str(offer.record.version) / offer.record.package


@contextmanager
def _world(tmp_path: Path, package_suffix: str | None = EVERY_PACKAGE) -> Iterator[_World]:
    data = tmp_path / "data"
    data.mkdir()
    with shell_in(data) as shell:
        yield _World(shell, tmp_path / "updates", package_suffix)


# Which version the folder offers ---------------------------------------------------------


def test_an_empty_folder_offers_nothing(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        assert world.folder.newer_version() is None


def test_the_folder_offers_the_newest_of_several_newer_records(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        for version in ("1.1", "1.3", "1.2"):
            world.files.add(release(version))

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.version == Version(1, 3)


def test_the_folder_orders_versions_by_number_and_not_by_text(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        for version in ("1.9", "1.10", "1.2"):
            world.files.add(release(version))

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.version == Version(1, 10)


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_three_records_of_one_version_give_the_record_whose_signed_text_sorts_last(
    tmp_path: Path, order: tuple[int, ...]
) -> None:
    installers = [release("1.1", package=f"installer {system}".encode()) for system in range(3)]
    last = max(installers, key=lambda made: made.record.signed_text())
    with _world(tmp_path) as world:
        for index in order:
            world.files.add(installers[index])

        offered = world.folder.newer_version()

        assert offered == last.record


@pytest.mark.parametrize(
    ("offered", "is_offered"),
    [("0.9", False), ("1.0", False), ("1.0.0", False), ("1.0.1", True), ("1.1", True)],
)
def test_the_folder_offers_a_version_only_when_it_is_newer_than_the_one_that_runs(
    tmp_path: Path, offered: str, *, is_offered: bool
) -> None:
    with _world(tmp_path) as world:
        world.files.add(release(offered))

        found = world.folder.newer_version()

        assert (found is not None) is is_offered


def _three_installers(version: str) -> list[Release]:
    """Make the three records of one version, one for each installer that the release job builds."""
    return [
        release(version, package_name=f"PACHA-{version}.0-{kind}")
        for kind in ("x86_64.AppImage", "x64.exe", "arm64.dmg")
    ]


@pytest.mark.parametrize(
    ("platform", "suffix"), [("linux", ".AppImage"), ("win32", ".exe"), ("darwin", ".dmg")]
)
def test_a_computer_is_offered_the_installer_of_its_own_system(
    tmp_path: Path, platform: str, suffix: str
) -> None:
    with _world(tmp_path, package_suffix=package_suffix_of(platform)) as world:
        for made in _three_installers("1.1"):
            world.files.add(made)

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.package.endswith(suffix)


def test_a_computer_is_offered_nothing_when_the_folder_holds_no_installer_for_its_system(
    tmp_path: Path,
) -> None:
    with _world(tmp_path, package_suffix=".AppImage") as world:
        world.files.add(release("1.1", package_name="PACHA-1.1.0-x64.exe"))

        assert world.folder.newer_version() is None


def test_a_computer_whose_system_has_no_installer_is_offered_nothing(tmp_path: Path) -> None:
    # package_suffix_of gives None for such a system. Offering every record would hand it another
    # system's installer, which no installer of the window can run (C46 to C48 of D-1075).
    with _world(tmp_path, package_suffix=package_suffix_of("freebsd")) as world:
        for made in _three_installers("1.1"):
            world.files.add(made)

        assert world.folder.newer_version() is None


def test_the_folder_offers_every_record_to_a_caller_that_names_no_system(tmp_path: Path) -> None:
    with _world(tmp_path, package_suffix=EVERY_PACKAGE) as world:
        installers = _three_installers("1.1")
        for made in installers:
            world.files.add(made)

        offered = world.folder.newer_version()

        assert offered in {made.record for made in installers}


def test_the_version_the_folder_requires_counts_the_records_of_every_system(
    tmp_path: Path,
) -> None:
    # What the record files need does not depend on the installer, so the filter leaves it alone.
    with _world(tmp_path, package_suffix=".AppImage") as world:
        made = release("1.1", package_name="PACHA-1.1.0-x64.exe", store_needs="1.1")
        world.files.accounts[_ACCOUNT] = [made.file]

        assert world.folder.required_version(_ACCOUNT) == "1.1"


@pytest.mark.parametrize("platform", ["freebsd", "aix", ""])
def test_a_system_without_an_installer_has_no_suffix(platform: str) -> None:
    assert package_suffix_of(platform) is None


def test_a_file_that_is_no_record_does_not_stop_the_look(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.records.extend([b"", b"a note that somebody saved here", b"{}"])
        world.files.add(release("1.1"))

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.version == Version(1, 1)


def test_a_silent_cloud_store_stops_the_look_with_its_own_error(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.unreachable = True

        with pytest.raises(ReleaseFolderUnreachableError):
            world.folder.newer_version()


def test_the_look_reads_the_organisations_own_folder(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.accounts[_ACCOUNT] = [release("2.0").file]
        world.files.add(release("1.1"))

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.version == Version(1, 1)


def test_a_record_that_another_key_signed_is_not_offered_although_it_is_the_newest(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        world.files.add(release("1.1"))
        world.files.add(release("9.0", signed_by=OTHER_KEY))

        offered = world.folder.newer_version()

        assert offered is not None
        assert offered.version == Version(1, 1)


def test_a_folder_with_only_a_forged_record_offers_nothing(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.add(release("9.0", signed_by=OTHER_KEY))

        assert world.folder.newer_version() is None


def test_a_record_that_somebody_changed_after_the_signing_is_not_offered(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        signed = release("1.1")
        changed = replace(signed.record, release_notes="Notes that somebody rewrote.")
        world.files.records.append(record_file(changed))
        world.files.packages[signed.record.package] = signed.package

        assert world.folder.newer_version() is None


def test_the_folder_checks_each_record_against_the_text_it_signs_and_its_signature(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        world.files.add(release("1.1"))
        world.files.add(release("9.0", signed_by=OTHER_KEY))

        world.folder.newer_version()

        assert world.key.checked == [True, False]


def test_a_skipped_record_is_logged_with_its_version_and_no_other_text_of_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with _world(tmp_path) as world:
        world.files.add(release("9.0", notes="Notes of the forger.", signed_by=OTHER_KEY))

        with caplog.at_level(logging.WARNING, logger="pacha.desktop_shell.releases"):
            world.folder.newer_version()

    assert "did not sign version 9.0" in caplog.text
    assert "forger" not in caplog.text


# Which version the folder requires -------------------------------------------------------


def test_a_folder_without_records_requires_the_version_that_runs(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        assert world.folder.required_version(_ACCOUNT) == "1.0"


def test_the_folder_requires_the_highest_version_that_its_records_name(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.accounts[_ACCOUNT] = [
            release("1.1", store_needs="1.1").file,
            release("1.2", store_needs="1.1").file,
            release("1.3", store_needs="1.3").file,
            release("1.4", store_needs="1.3").file,
        ]

        assert world.folder.required_version(_ACCOUNT) == "1.3"


def test_the_requirement_reads_the_folder_of_the_account_that_was_asked(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        other = StorageAccountId("teo.puig@example.org")
        world.files.accounts[_ACCOUNT] = [release("1.3", store_needs="1.3").file]
        world.files.accounts[other] = [release("1.5", store_needs="1.5").file]

        assert world.folder.required_version(_ACCOUNT) == "1.3"
        assert world.folder.required_version(other) == "1.5"


def test_a_requirement_below_the_running_version_is_still_the_folders_own(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.accounts[_ACCOUNT] = [release("0.9", store_needs="0.9").file]

        assert world.folder.required_version(_ACCOUNT) == "0.9"


def test_a_silent_cloud_store_stops_the_question_with_its_own_error(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.unreachable = True

        with pytest.raises(ReleaseFolderUnreachableError):
            world.folder.required_version(_ACCOUNT)


def test_a_forged_record_does_not_raise_the_version_that_the_folder_requires(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        world.files.accounts[_ACCOUNT] = [
            release("1.1", store_needs="1.1").file,
            release("9.0", store_needs="9.0", signed_by=OTHER_KEY).file,
        ]

        assert world.folder.required_version(_ACCOUNT) == "1.1"


def test_a_folder_with_only_a_forged_record_requires_the_version_that_runs(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        world.files.accounts[_ACCOUNT] = [
            release("9.0", store_needs="9.0", signed_by=OTHER_KEY).file
        ]

        assert world.folder.required_version(_ACCOUNT) == "1.0"


# How the folder downloads ---------------------------------------------------------------


def test_a_download_keeps_the_package_and_finishes_with_its_version(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)

        task = world.download(offer)

        listed = world.shell.task(task)
        assert (listed.state, listed.result) == (TaskState.FINISHED, "PACHA 1.1")
        assert world.kept(offer).read_bytes() == offer.package


def test_a_download_reports_its_bytes_as_units_and_ends_with_all_of_them(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(range(50)))
        world.files.add(offer)

        task = world.download(offer)

        progress = world.shell.task(task).progress
        assert (progress.units_done, progress.units_total) == (50, 50)


def test_a_download_leaves_no_partial_file_beside_the_package_and_its_record(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)

        world.download(offer)

        assert sorted(path.name for path in world.kept(offer).parent.iterdir()) == sorted(
            [offer.record.package, RECORD_FILE]
        )


def test_a_download_keeps_the_signed_record_beside_its_package(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)

        world.download(offer)

        # The install at the next start checks the signature again from this file (D-592).
        kept = world.kept(offer).parent / RECORD_FILE
        assert VersionRecord.read(kept.read_bytes()) == offer.record


def test_a_package_that_an_earlier_download_kept_gets_its_record_too(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)
        world.download(offer)
        (world.kept(offer).parent / RECORD_FILE).unlink()

        world.download(offer)

        assert world.files.copies == [offer.record.package]
        assert (world.kept(offer).parent / RECORD_FILE).is_file()


def test_a_failed_download_keeps_no_record(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.records.append(offer.file)
        world.files.packages[offer.record.package] = b"a package that somebody replaced"

        world.download(offer)

        assert not (world.kept(offer).parent / RECORD_FILE).exists()


def test_a_package_that_is_not_the_signed_one_fails_the_download_and_is_not_kept(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.records.append(offer.file)
        world.files.packages[offer.record.package] = b"a package that somebody replaced"

        task = world.download(offer)

        listed = world.shell.task(task)
        assert (listed.state, listed.failure) == (
            TaskState.FAILED,
            DownloadFailure.SIGNATURE_INVALID.value,
        )
        assert not list(world.kept(offer).parent.iterdir())


def test_a_package_that_differs_by_one_byte_is_not_the_signed_one(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=b"0123456789")
        world.files.records.append(offer.file)
        world.files.packages[offer.record.package] = b"0123456788"

        task = world.download(offer)

        assert world.shell.task(task).state is TaskState.FAILED
        assert not world.kept(offer).exists()


def test_a_cloud_store_that_stops_answering_fails_the_download_and_keeps_nothing(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(100))
        world.files.add(offer)
        world.files.stops_after = 16

        task = world.download(offer)

        listed = world.shell.task(task)
        assert (listed.state, listed.failure) == (
            TaskState.FAILED,
            DownloadFailure.NOT_DOWNLOADED.value,
        )
        assert not list(world.kept(offer).parent.iterdir())


def test_a_download_that_the_person_cancelled_before_it_began_copies_nothing(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(100))
        world.files.add(offer)
        progress = world.shell.start(TaskKind.DOWNLOAD)
        world.shell.service.cancel_task(world.shell.member, progress.task)

        world.folder.fetch_version(offer.record, world.shell.task(progress.task))

        assert world.shell.task(progress.task).state is TaskState.CANCELLED
        assert not world.files.copies
        assert not world.kept(offer).parent.exists()


def test_a_download_that_the_person_cancels_stops_at_its_next_chunk_and_keeps_nothing(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(100))
        world.files.add(offer)
        world.files.hold = threading.Event()
        task = world.start_download(offer)
        assert world.files.began.wait(COPY_SECONDS)

        world.shell.service.cancel_task(world.shell.member, task)
        # The service of this test serves fakes, so this thread delivers what the cancel tells.
        world.folder.downloads.deliver()
        world.files.hold.set()
        world.finish_download()

        listed = world.shell.task(task)
        assert listed.state is TaskState.CANCELLED
        assert world.files.copied_bytes < len(offer.package)
        assert not world.kept(offer).exists()
        assert not world.kept(offer).with_name(offer.record.package + PARTIAL_SUFFIX).exists()


def test_a_package_that_an_earlier_download_kept_is_not_copied_again(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)
        world.download(offer)

        task = world.download(offer)

        assert world.files.copies == [offer.record.package]
        assert world.shell.task(task).state is TaskState.FINISHED


def test_a_kept_package_that_was_altered_is_copied_again(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)
        world.download(offer)
        world.kept(offer).write_bytes(b"altered after the download")

        world.download(offer)

        assert world.kept(offer).read_bytes() == offer.package
        assert world.files.copies == [offer.record.package] * 2


def test_a_partial_file_that_an_earlier_run_left_does_not_enter_the_new_package(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)
        partial = world.kept(offer).with_name(offer.record.package + PARTIAL_SUFFIX)
        partial.parent.mkdir(parents=True)
        partial.write_bytes(b"x" * 500)

        world.download(offer)

        assert world.kept(offer).read_bytes() == offer.package
        assert hashlib.sha256(world.kept(offer).read_bytes()).hexdigest() == offer.record.digest
        assert not partial.exists()


def test_each_version_keeps_its_package_in_a_folder_of_its_own(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        first, second = release("1.1"), release("1.2")
        world.files.add(first)
        world.files.add(second)

        world.download(first)
        world.download(second)

        assert world.kept(first).read_bytes() == first.package
        assert world.kept(second).read_bytes() == second.package
        assert world.kept(first).parent != world.kept(second).parent


def test_a_package_larger_than_the_signed_size_stops_the_copy_before_it_fills_the_disk(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(40))
        world.files.records.append(offer.file)
        world.files.packages[offer.record.package] = bytes(10_000)
        world.files.chunk = 16

        task = world.download(offer)

        listed = world.shell.task(task)
        assert (listed.state, listed.failure) == (
            TaskState.FAILED,
            DownloadFailure.SIGNATURE_INVALID.value,
        )
        assert not list(world.kept(offer).parent.iterdir())
        assert world.files.copied_bytes <= 40 + 16


def test_a_package_of_exactly_the_signed_size_is_not_too_large(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(32))
        world.files.add(offer)
        world.files.chunk = 16

        task = world.download(offer)

        assert world.shell.task(task).state is TaskState.FINISHED


def test_the_download_returns_while_the_copy_still_runs(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(100))
        world.files.add(offer)
        world.files.hold = threading.Event()

        task = world.start_download(offer)

        # The call has returned, the copy has written its first chunk and waits for the test,
        # and the task still runs with nothing kept.
        assert world.files.began.wait(COPY_SECONDS)
        assert world.shell.task(task).state is TaskState.RUNNING
        assert not world.kept(offer).exists()
        world.files.hold.set()
        world.finish_download()
        assert world.shell.task(task).state is TaskState.FINISHED


def test_the_copy_runs_on_a_thread_of_its_own(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)

        world.download(offer)

        assert len(world.files.copy_threads) == 1
        assert threading.get_ident() not in world.files.copy_threads


def test_the_bytes_copied_reach_the_task_only_when_this_thread_delivers_them(
    tmp_path: Path,
) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1", package=bytes(100))
        world.files.add(offer)
        world.files.hold = threading.Event()
        task = world.start_download(offer)
        assert world.files.began.wait(COPY_SECONDS)

        before = world.shell.task(task).progress.units_done
        world.folder.downloads.deliver()
        after = world.shell.task(task).progress.units_done

        world.files.hold.set()
        world.finish_download()
        assert (before, after) == (0, world.files.chunk)


def test_a_download_whose_folder_cannot_be_made_fails_and_its_task_ends(tmp_path: Path) -> None:
    with _world(tmp_path) as world:
        offer = release("1.1")
        world.files.add(offer)
        world.updates.write_text("a file where the folder of updates should be", encoding="utf-8")

        task = world.download(offer)

        listed = world.shell.task(task)
        assert (listed.state, listed.failure) == (
            TaskState.FAILED,
            DownloadFailure.NOT_DOWNLOADED.value,
        )


def test_the_task_of_a_download_has_the_same_identifier_at_every_start() -> None:
    # A restart finds the task that an earlier start listed only when the identifier never
    # changes; this literal is that identifier.
    assert TaskId(uuid.UUID("3c40aca8-ac0f-543b-ab0d-36ff9bde28ca")) == VERSION_DOWNLOAD
