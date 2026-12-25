"""The fake store of one computer's path refuses every other path, so a wrong path fails a test."""

from dataclasses import replace
from typing import Final

import pytest

from pacha.synchronisation.ports import CloudStoreError, HashKind, StoredFile
from tests.support.mounted_store import MountedStore
from tests.support.synchronisation import FakeCloudStore

_MOUNT: Final = "Z:/PACHA · Bosque Alto"
_NAME: Final = "shared/people/a.json"


@pytest.mark.parametrize(
    "path",
    [_NAME, f"Y:/PACHA · Bosque Alto/{_NAME}", f"{_MOUNT} 2/{_NAME}"],
    ids=["a name alone", "another drive", "a folder whose name starts alike"],
)
def test_a_path_outside_the_computer_s_mount_fails(path: str) -> None:
    files = FakeCloudStore(files={_NAME: b"{}"})

    with pytest.raises(CloudStoreError, match="no drive of this computer holds"):
        MountedStore(files, _MOUNT).read_file(path)


def test_a_listing_and_its_hashes_give_the_paths_of_the_computer() -> None:
    files = FakeCloudStore(files={_NAME: b"{}"})
    mounted = MountedStore(files, _MOUNT)

    listed = mounted.list_files(f"{_MOUNT}/shared")
    hashed = mounted.hashes_under(f"{_MOUNT}/shared", HashKind.MD5)

    stored = StoredFile(path=_NAME, size=2)
    assert listed == [replace(stored, path=f"{_MOUNT}/{_NAME}")]
    assert list(hashed) == [f"{_MOUNT}/{_NAME}"]
