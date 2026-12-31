"""A folder that a web storage shares, reached by its identifier through a real rclone (D-263).

The agents hold no account of Google or Microsoft, so a remote over a folder of the test stands for
the account. It has the name that ``WebStorage.remote_of`` gives, and rclone opens it with the
options of ``web_roots`` after the name. A local remote takes those options and has no use for them,
so the tests show that rclone accepts the names that PACHA writes, and that every call reaches the
remote's folder. Whether the storage opens the folder of the identifier needs a real account.
"""

import hashlib
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.folder_paths import LoneFolders
from pacha.synchronisation.ports import HashKind, StoredFile, StoredFileMissingError
from tests.support.annotation import fresh_id
from tests.support.mounted_store import MountedStore
from tests.support.network_drive import FakeNetworkDrives
from tests.support.synchronisation import FakeCloudStore

_FILE = "shared/records/2030-01-07/094500-ab12cd34ef56ab12-0003.jsonl"
_CONTENT = "un registro inventado, con acentos: ñ".encode()


@pytest.mark.parametrize(
    ("storage", "identifiers"),
    [(StorageKind.GOOGLE_DRIVE, "1AbC-d_9"), (StorageKind.ONE_DRIVE, "b!9x-Yz_,01J7KQ!s4f0")],
)
def test_a_lone_folder_of_a_web_storage_serves_every_call_through_a_real_rclone(
    tmp_path: Path, rclone_control: RcloneControl, storage: StorageKind, identifiers: str
) -> None:
    # The daemon serves both cases, so each signs in with an account of its own.
    account = StorageAccountId(f"{fresh_id()}@example.org")
    remote = WEB_STORAGES[storage].remote_of(account)
    folder = tmp_path / "celia-s-shared"
    folder.mkdir()
    parameters = {"remote": str(folder)}
    rclone_control.call(
        "config/create", {"name": remote, "type": "alias", "parameters": parameters}
    )
    by_path = SignedInStore(rclone_control, FakeNetworkDrives())
    paths = LoneFolders(f"{remote}/{identifiers}")
    # The sharing of the folders is another part's, which no call here reaches.
    store = NamedFolderStore(by_path, MountedStore(FakeCloudStore(), ""), lambda: paths)

    store.write_file(_FILE, _CONTENT)
    store.make_folder("shared/media")

    assert WebAccounts(rclone_control).storages_of(account) == [storage]
    in_folder = folder / _FILE.removeprefix("shared/")
    assert in_folder.read_bytes() == store.read_file(_FILE) == _CONTENT
    assert store.list_files("shared") == [StoredFile(path=_FILE, size=len(_CONTENT))]
    assert sorted(store.list_folders("shared")) == ["media", "records"]
    digest = hashlib.sha256(_CONTENT).hexdigest()
    assert store.hash_of(_FILE, HashKind.SHA256) == digest
    assert store.hashes_under("shared", HashKind.SHA256) == {_FILE: digest}
    assert store.room("").free is not None
    assert store.items("") == 1

    store.remove_file(_FILE)

    assert not in_folder.exists()
    with pytest.raises(StoredFileMissingError):
        store.read_file(_FILE)
