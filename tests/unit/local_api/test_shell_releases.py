"""The parts that the core's start gives the Desktop shell for a new version of PACHA."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.release_key import packed_release_key
from pacha.desktop_shell.releases import ReleaseFolder, package_suffix_of
from pacha.local_api.shell_releases import UPDATES_FOLDER, releases_of
from pacha.local_api.stand_ins import ReleaseFilesNotBuilt
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import SHARED
from tests.support.records import sample_record
from tests.support.releases import FakeReleaseFiles, InventedReleaseKey, release


@pytest.fixture
def shell(tmp_path: Path) -> Iterator[ShellSetup]:
    """The shell's own file in a folder of the test's data folder."""
    (tmp_path / "shell").mkdir()
    with shell_in(tmp_path / "shell") as setup:
        yield setup


def test_the_parts_read_the_outbox_file_of_the_data_folder(
    tmp_path: Path, shell: ShellSetup
) -> None:
    with RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox:
        outbox.append(sample_record(number=1), sample_record(number=2))

        parts = releases_of(tmp_path, shell.work, Version(1, 1))

        assert parts.outbox.size() == 2


def test_the_parts_download_with_the_folder_of_releases_reader(
    tmp_path: Path, shell: ShellSetup
) -> None:
    parts = releases_of(tmp_path, shell.work, Version(1, 1))

    assert isinstance(parts.cloud, ReleaseFolder)


def test_the_parts_keep_each_version_under_the_updates_folder_of_the_data_folder() -> None:
    assert UPDATES_FOLDER == "updates"


def test_no_adapter_reads_the_folder_of_releases_yet_so_the_look_is_refused(
    tmp_path: Path, shell: ShellSetup
) -> None:
    parts = releases_of(tmp_path, shell.work, Version(1, 1))

    with pytest.raises(NotImplementedError, match="folder of releases"):
        parts.cloud.newer_version()


def test_the_stand_in_of_the_files_refuses_each_call(tmp_path: Path) -> None:
    files = ReleaseFilesNotBuilt()

    with pytest.raises(NotImplementedError, match="folder of releases"):
        files.version_records(None)
    with pytest.raises(NotImplementedError, match="folder of releases"):
        files.copy_package("pacha.installer", tmp_path / "pacha.installer", lambda done: done > 0)


def test_the_parts_check_a_signature_with_the_public_half_that_the_repository_names(
    tmp_path: Path, shell: ShellSetup
) -> None:
    parts = releases_of(tmp_path, shell.work, Version(1, 1))

    assert type(parts.key) is type(packed_release_key())


def test_the_parts_run_the_version_that_the_window_handed_the_core(
    tmp_path: Path, shell: ShellSetup
) -> None:
    parts = releases_of(tmp_path, shell.work, Version(1, 1, 2))

    assert parts.version == Version(1, 1, 2)


def test_the_parts_share_one_set_of_downloads_between_the_folder_and_the_shell(
    tmp_path: Path, shell: ShellSetup
) -> None:
    parts = releases_of(tmp_path, shell.work, Version(1, 1))

    assert isinstance(parts.cloud, ReleaseFolder)
    # pylint: disable-next=no-member  # The assertion above shows that the field holds the folder.
    assert parts.downloads is parts.cloud.downloads


def test_the_parts_offer_a_computer_only_the_installer_of_its_own_system(
    tmp_path: Path, shell: ShellSetup, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The folder's adapter is not built, so the test hands the wiring a fake files port and a key
    # that signed the records. The three records are the three installers of one version (C46 to
    # C48 of D-1075), and the wiring must pass the system's suffix on to the folder.
    suffix = package_suffix_of()
    assert suffix is not None, "the tests run on a system that PACHA builds an installer for"
    files = FakeReleaseFiles()
    for kind in ("x86_64.AppImage", "x64.exe", "arm64.dmg"):
        # Of records of one version, the folder offers the one whose signed text sorts last, and
        # the package name decides it here. This system's name sorts first, so a folder that
        # offered every record would offer another system's installer (D-592).
        order = "a" if kind.endswith(suffix) else "z"
        files.add(release("1.2", package_name=f"{order}-PACHA-1.2.0-{kind}"))
    monkeypatch.setattr("pacha.local_api.shell_releases.ReleaseFilesNotBuilt", lambda: files)
    monkeypatch.setattr("pacha.local_api.shell_releases.packed_release_key", InventedReleaseKey)

    parts = releases_of(tmp_path, shell.work, Version(1, 1))
    # pylint: disable-next=assignment-from-no-return  # The field's type is the port, whose body is empty; the folder answers.
    offered = parts.cloud.newer_version()

    assert offered is not None
    assert offered.package.endswith(suffix)
