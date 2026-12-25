"""The first parts of a web storage's path, turned into rclone's name of a drive or a folder.

rclone reads the text after a remote's name as options, and a storage or a person with write access
to PACHA's file chooses part of that text. So each identifier reaches rclone whole, or not at all.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.store_root import StoreRoot
from pacha.synchronisation.adapters.web_roots import web_root_of
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import CloudStoreError

_DRIVE = "pacha-drive-0123456789abcdef"
_ONE = "pacha-onedrive-0123456789abcdef"
# Google writes identifiers in letters, digits, «-» and «_»; Microsoft adds «!» and «.».
_IDENTIFIER = st.from_regex(r"\A[A-Za-z0-9_!.-]{1,40}\Z")


@pytest.mark.parametrize(
    ("path", "remote", "prefix", "folder"),
    [
        (f"{_DRIVE}/1AbC", f"{_DRIVE},root_folder_id=1AbC:", f"{_DRIVE}/1AbC", "1AbC"),
        (
            f"{_DRIVE}/1AbC/records/2030-01-07",
            f"{_DRIVE},root_folder_id=1AbC:",
            f"{_DRIVE}/1AbC",
            "1AbC",
        ),
        (f"{_ONE}/b!9x/PACHA · Ridge", f"{_ONE},drive_id=b!9x:", f"{_ONE}/b!9x", None),
        (
            f"{_ONE}/b!9x,01J7/records",
            f"{_ONE},drive_id=b!9x,root_folder_id=01J7:",
            f"{_ONE}/b!9x,01J7",
            "01J7",
        ),
    ],
    ids=["folder of Drive", "file in it", "drive of OneDrive", "folder of OneDrive"],
)
def test_a_path_of_a_web_storage_opens_the_remote_at_its_drive_or_folder(
    path: str, remote: str, prefix: str, folder: str | None
) -> None:
    root = web_root_of(path, WEB_STORAGES)

    assert root is not None
    assert (root.root, root.folder) == (StoreRoot(remote, prefix), folder)
    assert root.account_remote == path.partition("/")[0]


@given(
    account=st.text(min_size=1),
    kind=st.sampled_from(sorted(WEB_STORAGES)),
    identifier=_IDENTIFIER,
    inside=st.lists(st.text("abñ· ", min_size=1), max_size=3),
)
def test_a_path_under_any_account_comes_back_from_rclone_as_it_left(
    account: str, kind: StorageKind, identifier: str, inside: list[str]
) -> None:
    web = WEB_STORAGES[kind]
    path = "/".join([web.remote_of(StorageAccountId(account)), identifier, *inside])

    root = web_root_of(path, WEB_STORAGES)

    assert root is not None
    assert root.web is web
    assert root.root.inside(path) == "/".join(inside)
    assert root.root.outside(root.root.inside(path)) == path


@pytest.mark.parametrize(
    "named",
    [
        "",
        "1AbC,token_url=https:",
        "1AbC,token_url=x",
        "1AbC:other",
        "1 AbC",
        'a"b',
        "a'b",
        "a=b",
        "a\\b",
    ],
)
def test_no_part_of_a_path_adds_an_option_to_the_remote(named: str) -> None:
    with pytest.raises(CloudStoreError, match="names no drive or folder"):
        web_root_of(f"{_DRIVE}/{named}/records", WEB_STORAGES)


@pytest.mark.parametrize("named", ["b!9x,", ",01J7", "b!9x,01J7,01J8", "b!9x,a=b"])
def test_a_path_of_onedrive_names_a_drive_and_at_most_one_folder(named: str) -> None:
    with pytest.raises(CloudStoreError, match="names no drive or folder"):
        web_root_of(f"{_ONE}/{named}", WEB_STORAGES)


@pytest.mark.parametrize(
    "path",
    [
        "mnt/office/PACHA · Ridge/shared",
        "Z:/PACHA · Ridge/shared",
        "pacha-drive/1AbC",
        "pacha-drive-0123/1AbC",
        "pacha-drive-0123456789ABCDEF/1AbC",
        "pacha-sign-in/1AbC",
        f"mnt/{_DRIVE}/1AbC",
    ],
)
def test_a_path_without_an_account_s_remote_belongs_to_no_web_storage(path: str) -> None:
    assert web_root_of(path, WEB_STORAGES) is None
