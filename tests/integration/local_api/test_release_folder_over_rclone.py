"""The folder of releases over rclone: the newest signed version is offered, copied and checked.

The store is PACHA's own signed-in store over a real rclone, and a folder of the node stands in
for the network drive (D-263, D-1074). The records carry the names that the release job gives
them, and an invented key signs them in place of the release key (C50 of D-1075).
"""

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.local_api.release_files import StoreReleaseFiles
from pacha.shared_kernel.enumerations import TaskState
from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreError
from tests.support.desktop_shell import shell_in
from tests.support.network_drive import FakeNetworkDrives
from tests.support.releases import (
    OTHER_KEY,
    FakeOutbox,
    InventedReleaseKey,
    Release,
    let_the_copies_end,
    real_parts,
    release,
)
from tools.release_sign import RECORD_SUFFIX

# Each package spans three chunks of one mebibyte, so a copy told to stop after the first
# leaves a part.
_PACKAGE_BYTES: Final = 2 * 1_048_576 + 7


@dataclass(frozen=True)
class _Drive:
    """A folder of releases inside the folder «PACHA · name» of a network drive."""

    store: SignedInStore
    files: StoreReleaseFiles
    releases: Path

    def put(self, made: Release) -> None:
        """Copy a release into the folder, as a coordinator does with the release run's files."""
        (self.releases / made.record.package).write_bytes(made.package)
        (self.releases / f"{made.record.package}{RECORD_SUFFIX}").write_bytes(made.file)


def _release(version: str, fill: bytes, signed_by: InventedReleaseKey | None = None) -> Release:
    return release(version, package=fill * _PACKAGE_BYTES, signed_by=signed_by)


@pytest.fixture
def drive(tmp_path: Path) -> Iterator[_Drive]:
    rclone = shutil.which("rclone")
    assert rclone is not None, "the folder's tests need rclone on the PATH (D-263)"
    office = tmp_path / "office drive"
    organisation = office / "PACHA · Invented Ridge Group"
    releases = organisation / "shared" / "releases"
    releases.mkdir(parents=True)
    with RcloneDaemon(Path(rclone), tmp_path / "rclone.conf") as control:
        store = SignedInStore(control, FakeNetworkDrives([office]))
        files = StoreReleaseFiles(store, lambda: WholeFolder(store_path(organisation)))
        yield _Drive(store, files, releases)


def test_the_newest_signed_version_is_offered_downloaded_and_checked(
    drive: _Drive, tmp_path: Path
) -> None:
    drive.put(_release("1.1", b"a"))
    newest = _release("1.2", b"b")
    drive.put(newest)
    drive.put(_release("9.0", b"c", signed_by=OTHER_KEY))
    (tmp_path / "shell").mkdir()
    updates = tmp_path / "updates"

    with shell_in(tmp_path / "shell") as shell:
        parts = real_parts(drive.files, InventedReleaseKey(), shell.work, updates, FakeOutbox())
        shell.use_releases(parts)
        offer = shell.service.get_update_offer(shell.member)
        shell.service.download_new_version(shell.member)
        let_the_copies_end(parts)
        (task,) = shell.service.list_background_tasks(shell.member)

    assert offer.new_version == "1.2"
    assert task.state is TaskState.FINISHED
    assert (updates / "1.2" / newest.record.package).read_bytes() == newest.package


def test_a_copy_that_is_told_to_stop_leaves_the_rest_of_the_package(
    drive: _Drive, tmp_path: Path
) -> None:
    made = _release("1.1", b"a")
    drive.put(made)

    arrived = drive.files.copy_package(
        made.record.package, tmp_path / "part", lambda done: done < 0
    )

    assert not arrived
    assert 0 < (tmp_path / "part").stat().st_size < made.record.size


def test_a_package_that_the_folder_lacks_is_unreachable(drive: _Drive, tmp_path: Path) -> None:
    with pytest.raises(ReleaseFolderUnreachableError):
        drive.files.copy_package("pacha-9.installer", tmp_path / "part", lambda done: done > 0)


def test_a_read_in_chunks_outside_every_drive_waits_for_a_sign_in(drive: _Drive) -> None:
    with (
        pytest.raises(CloudStoreError, match="no storage is signed in"),
        drive.store.reading_in_chunks("My Drive/PACHA · Invented Group/shared/releases/a"),
    ):
        pass
