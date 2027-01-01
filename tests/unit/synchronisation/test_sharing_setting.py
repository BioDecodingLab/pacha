"""Whether «editors can share» is off on the folders of an organisation on a web storage (D-357).

rclone gives the storage's identifier of each folder, and Drive's «files» gives the setting. Every
reply is invented in the form that rclone v1.76.0 and Drive's documentation give (choice 6 of the
test strategy). ``test_network_drive_provider.py`` holds the answers of a network drive.
"""

import uuid
from collections.abc import Mapping
from pathlib import PurePosixPath
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.store_changes import DRIVE_API, ApiReply
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.folder_paths import FolderPaths, LoneFolders, WholeFolder
from pacha.synchronisation.ports import (
    CloudStoreError,
    SharingLock,
    StoredFileMissingError,
    StoreItemId,
)
from tests.support.network_drive import FakeNetworkDrives
from tests.support.shared_folder_replies import ScriptedApi
from tests.support.synchronisation import FakeCloudStore
from tests.support.web_sign_in import TOKEN, SignInRclone, SignInWorld, token_text

_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607101"))
_REMOTE: Final = "pacha-drive-0123456789abcdef"
_WHOLE: Final = WholeFolder(f"{_REMOTE}/0Aroot/PACHA · Bosque")
_LONE: Final = LoneFolders(shared=f"{_REMOTE}/1Shared")
_ON_ONE_DRIVE: Final = WholeFolder("pacha-onedrive-0123456789abcdef/b!drive/PACHA · Bosque")
_IDENTIFIERS: Final = {
    (f"{_REMOTE},root_folder_id=0Aroot:", "PACHA · Bosque/shared"): "1Shared",
    (f"{_REMOTE},root_folder_id=0Aroot:", "PACHA · Bosque/coordinators"): "1Coordinators",
}
_OFF: Final = ApiReply(200, {"writersCanShare": False})
_ON: Final = ApiReply(200, {"writersCanShare": True})
_IN_A_SHARED_DRIVE: Final = ApiReply(200, {})


class _FoldersRclone(SignInRclone):
    """A signed-in rclone that gives the identifiers of the organisation's folders."""

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Answer «operations/stat» as rclone does for a folder of Drive."""
        if command != "operations/stat":
            return super().call(command, params)
        identifier = _IDENTIFIERS.get((str(params["fs"]), str(params["remote"])))
        folder = {"Path": "", "Size": -1, "ModTime": "t", "IsDir": True, "ID": identifier}
        return {"item": None if identifier is None else folder}


def _lock(
    paths: FolderPaths, replies: Mapping[str, ApiReply], *, drives: tuple[PurePosixPath, ...] = ()
) -> SharingLock:
    rclone = _FoldersRclone(remotes={_REMOTE: {"token": token_text(TOKEN)}})
    world = SignInWorld(rclone)
    world.replies.update({f"{DRIVE_API}files/{folder}": reply for folder, reply in replies.items()})
    provider = RcloneStorageProvider(
        FakeCloudStore(),
        (),
        organisation=paths,
        drives=FakeNetworkDrives([*drives]),
        web=WebAccounts(rclone, world.services()),
    )
    return provider.sharing_lock_of(_ORGANISATION)


@pytest.mark.parametrize(
    ("shared", "coordinators", "lock"),
    [
        (_OFF, _OFF, SharingLock.OFF),
        (_ON, _OFF, SharingLock.ON),
        (_OFF, _ON, SharingLock.ON),
        (_IN_A_SHARED_DRIVE, _IN_A_SHARED_DRIVE, SharingLock.NOT_ALLOWED),
        (_OFF, _IN_A_SHARED_DRIVE, SharingLock.NOT_ALLOWED),
        (_IN_A_SHARED_DRIVE, _ON, SharingLock.ON),
    ],
)
def test_the_setting_is_off_only_when_it_is_off_on_both_folders(
    shared: ApiReply, coordinators: ApiReply, lock: SharingLock
) -> None:
    assert _lock(_WHOLE, {"1Shared": shared, "1Coordinators": coordinators}) is lock


def test_drive_is_asked_for_the_setting_of_a_folder_in_a_shared_drive_too() -> None:
    api = ScriptedApi([_OFF])
    read = WEB_STORAGES[StorageKind.GOOGLE_DRIVE].sharing_lock
    assert read is not None

    lock = read(api, StoreItemId("1Shared"))

    assert lock is SharingLock.OFF
    # Drive finds a folder of a shared drive only when the question carries «supportsAllDrives».
    question = {"fields": "writersCanShare", "supportsAllDrives": "true"}
    assert api.asked == [(f"{DRIVE_API}files/1Shared", question)]


def test_a_computer_that_knows_the_shared_folder_alone_answers_for_that_folder() -> None:
    assert _lock(_LONE, {"1Shared": _ON}) is SharingLock.ON


def test_one_drive_has_no_such_setting_and_nobody_asks_it() -> None:
    # The fake API answers no question about a folder of OneDrive, so a question would fail.
    assert _lock(_ON_ONE_DRIVE, {}) is SharingLock.NOT_ALLOWED


def test_a_drive_at_the_root_of_the_file_system_hides_no_folder_of_a_web_storage() -> None:
    replies = {"1Shared": _OFF, "1Coordinators": _OFF}

    assert _lock(_WHOLE, replies, drives=(PurePosixPath("/"),)) is SharingLock.OFF


def test_a_folder_that_lies_no_longer_at_its_path_has_no_setting_to_read() -> None:
    moved = WholeFolder(f"{_REMOTE}/0Aroot/PACHA · Páramo")

    with pytest.raises(StoredFileMissingError, match="nothing lies"):
        _lock(moved, {})


def test_a_folder_of_no_web_storage_has_no_setting_to_read() -> None:
    accounts = WebAccounts(None, SignInWorld().services())

    with pytest.raises(CloudStoreError, match="no web storage holds"):
        accounts.sharing_lock_of(["mnt/office/PACHA · Bosque/shared"])


def test_a_refusal_of_drive_is_no_answer_about_the_setting() -> None:
    with pytest.raises(CloudStoreError, match="403"):
        _lock(_LONE, {"1Shared": ApiReply(403, {"error": {"code": 403}})})
