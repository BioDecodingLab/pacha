"""The writer of a file, as ``RcloneStorageProvider`` reads it from the storage that holds the file.

``test_file_writers.py`` checks how PACHA reads the replies of each storage. Every reply here is
invented in the form that the storages' documentation gives, and no test reaches a real storage
(choice 6 of the test strategy).
"""

import base64
from pathlib import PurePosixPath
from typing import Final

import pacha_loops
import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiReply
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.ports import CloudStoreError, FileCopy, StorageTellsNothingError
from tests.support.network_drive import FakeNetworkDrives
from tests.support.synchronisation import FakeCloudStore
from tests.support.web_sign_in import WEB_CLIENT, SignInWorld

_GOOGLE: Final = StorageKind.GOOGLE_DRIVE
_ONE_DRIVE: Final = StorageKind.ONE_DRIVE
_FILE: Final = "PACHA · Ridge Trust/shared/records/0001.jsonl"
_BYTES: Final = b"an invented record file"
_, _, _MD5, _QUICK_XOR = pacha_loops.digest_media(_BYTES)
_ROOTS: Final = {_GOOGLE: "0Aroot", _ONE_DRIVE: "b!drive"}
_ROOT_OPTIONS: Final = {_GOOGLE: "root_folder_id", _ONE_DRIVE: "drive_id"}
_ITEMS: Final = {_GOOGLE: "f1", _ONE_DRIVE: "b!drive#01ABC"}
_ON_GRAPH: Final = f"{GRAPH_API}drives/b!drive/items/01ABC"
_NEXT_PAGE: Final = (
    f"{_ON_GRAPH}/permissions?$select=id,grantedToV2,grantedTo,invitation&$skiptoken=2"
)


def _accounts(world: SignInWorld) -> WebAccounts:
    return WebAccounts(world.rclone, world.services())


def _on_graph(user: dict[str, object]) -> ApiReply:
    digest = base64.b64encode(_QUICK_XOR).decode()
    return ApiReply(
        200, {"lastModifiedBy": {"user": user}, "file": {"hashes": {"quickXorHash": digest}}}
    )


def _provider_with_a_file(
    world: SignInWorld,
    storage: StorageKind,
    item: str | None,
    *,
    drives: tuple[PurePosixPath, ...] = (),
) -> tuple[RcloneStorageProvider, FileCopy]:
    """Sign in to a storage that holds one file, and give the file as an exchange received it.

    The store of the network drives falls silent at every call, so a provider that asked it about
    a file of a web storage would raise an error.
    """
    accounts = _accounts(world)
    accounts.signed_in_account(storage, WEB_CLIENT)
    (remote,) = world.rclone.remotes
    root = f"{remote},{_ROOT_OPTIONS[storage]}={_ROOTS[storage]}:"
    world.rclone.items[root, _FILE] = item
    provider = RcloneStorageProvider(
        FakeCloudStore(unreachable=True), (), drives=FakeNetworkDrives([*drives]), web=accounts
    )
    return provider, FileCopy(f"{remote}/{_ROOTS[storage]}/{_FILE}", _BYTES)


@pytest.mark.parametrize(
    ("storage", "replies", "writer"),
    [
        pytest.param(
            _GOOGLE,
            {
                f"{DRIVE_API}files/f1": ApiReply(
                    200,
                    {
                        "md5Checksum": _MD5.hex(),
                        "lastModifyingUser": {"emailAddress": "nuria@example.org"},
                    },
                )
            },
            "nuria@example.org",
            id="drive",
        ),
        pytest.param(
            _ONE_DRIVE,
            {_ON_GRAPH: _on_graph({"id": "u1", "email": "nuria@example.org"})},
            "nuria@example.org",
            id="onedrive-address",
        ),
        pytest.param(
            _ONE_DRIVE,
            {
                _ON_GRAPH: _on_graph({"id": "u1"}),
                f"{_ON_GRAPH}/permissions": ApiReply(
                    200, {"value": [], "@odata.nextLink": _NEXT_PAGE}
                ),
                _NEXT_PAGE: ApiReply(
                    200,
                    {
                        "value": [
                            {
                                "id": "p1",
                                "grantedToV2": {"user": {"id": "u1", "email": "mia@example.org"}},
                            }
                        ]
                    },
                ),
            },
            "mia@example.org",
            id="onedrive-second-page",
        ),
        pytest.param(
            _GOOGLE,
            {f"{DRIVE_API}files/f1": ApiReply(200, {"md5Checksum": _MD5.hex()})},
            None,
            id="no-writer",
        ),
    ],
)
def test_the_storage_provider_reads_the_writer_of_a_file_from_the_storage_that_holds_it(
    storage: StorageKind, replies: dict[str, ApiReply], writer: str | None
) -> None:
    world = SignInWorld()
    world.replies.update(replies)
    provider, file = _provider_with_a_file(world, storage, _ITEMS[storage])

    account = provider.account_that_wrote(file)

    assert account == writer


def test_a_file_that_lies_no_longer_in_the_web_storage_has_no_writer() -> None:
    world = SignInWorld()
    provider, file = _provider_with_a_file(world, _GOOGLE, "f1")
    world.rclone.items.clear()

    assert provider.account_that_wrote(file) is None


def test_a_file_without_an_identifier_has_no_writer_to_read() -> None:
    provider, file = _provider_with_a_file(SignInWorld(), _GOOGLE, None)

    with pytest.raises(StorageTellsNothingError, match="no identifier"):
        provider.account_that_wrote(file)


def test_a_path_of_no_signed_in_storage_names_no_writer_by_an_error() -> None:
    provider, file = _provider_with_a_file(SignInWorld(), _GOOGLE, "f1")

    with pytest.raises(CloudStoreError, match="no signed-in web storage"):
        provider.account_that_wrote(FileCopy(f"elsewhere/{_FILE}", file.content))


def test_a_file_of_a_network_drive_has_no_writer_and_no_web_storage_is_asked() -> None:
    world = SignInWorld()
    provider = RcloneStorageProvider(
        FakeCloudStore(),
        (),
        drives=FakeNetworkDrives([PurePosixPath("/mnt/office")]),
        web=_accounts(world),
    )

    account = provider.account_that_wrote(FileCopy(f"mnt/office/{_FILE}", _BYTES))

    assert account is None
    assert not world.rclone.calls


def test_a_drive_at_the_root_of_the_file_system_hides_no_writer_of_a_web_storage() -> None:
    world = SignInWorld()
    world.replies[_ON_GRAPH] = _on_graph({"id": "u1", "email": "nuria@example.org"})
    provider, file = _provider_with_a_file(
        world, _ONE_DRIVE, _ITEMS[_ONE_DRIVE], drives=(PurePosixPath("/"),)
    )

    assert provider.account_that_wrote(file) == "nuria@example.org"
