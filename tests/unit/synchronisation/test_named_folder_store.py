"""A folder's name becomes this computer's path in one class, and a path a name (D-581, UC-10 E22).

Two computers mount one network drive at «Z:/» and at «Y:/», and both exchange its files under one
name. ``MountedStore`` stands in for the store of the running core: it fails on a path that lies
outside the computer's own mount and notes each path that a call gives. A mount with an empty path
takes the names themselves, so it shows what each call must do and answer. The organisation is
invented.
"""

from collections.abc import Callable, Mapping
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.folder_paths import LoneFolders, WholeFolder
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStoreError,
    FileCopy,
    HashKind,
    ItemChange,
    ListingMark,
    StoredFile,
    StoreItemId,
)
from tests.support.folder_access import GRETA, LINK
from tests.support.mounted_store import MountedStore, at_path
from tests.support.store_changes import NetworkListing
from tests.support.synchronisation import FakeCloudStore, FakeOrganisationFolders

_ON_Z: Final = "Z:/PACHA · Bosque Alto"
_ON_Y: Final = "Y:/Proyectos/PACHA · Bosque Alto"
_FILE: Final = "shared/records/2030-01-07/094500-ab12cd34ef56ab12-0003.jsonl"
_CONTENT: Final = b"an invented record file"

type _Store = MountedStore | NamedFolderStore

_CALLS: Final[Mapping[str, Callable[[_Store], object]]] = {
    "write_file": lambda store: store.write_file(_FILE, b"another invented record file"),
    "read_file": lambda store: store.read_file(_FILE),
    "list_files": lambda store: store.list_files("shared"),
    "list_folders": lambda store: store.list_folders("shared"),
    "remove_file": lambda store: store.remove_file(_FILE),
    "make_folder": lambda store: store.make_folder("shared/media"),
    "make_folders": lambda store: store.make_folders("", ("third",)),
    "remove_folder": lambda store: store.remove_folder("coordinators"),
    "offered": lambda store: store.offered("shared"),
    # OneDrive gives no hash but QuickXorHash, so the kind that the exchange asks for must arrive.
    "hashes_under": lambda store: store.hashes_under("shared", HashKind.QUICK_XOR),
    "hash_of": lambda store: store.hash_of(_FILE, HashKind.QUICK_XOR),
    # The empty name is «PACHA · name» itself, whose room and items the exchange reads (D-890).
    "room": lambda store: store.room(""),
    "items": lambda store: store.items(""),
    "list_whole": lambda store: store.list_whole("shared/records"),
    "list_folder": lambda store: store.list_folder("shared/records"),
    "identifier_of": lambda store: store.identifier_of("shared/records"),
    "changes_since": lambda store: store.changes_since("shared/records", ListingMark("7")),
    "accesses_of": lambda store: store.accesses_of("coordinators"),
    "remove_access": lambda store: store.remove_access("coordinators", LINK),
    "remove_from_drive": lambda store: store.remove_from_drive("coordinators", LINK),
    "lock_sharing": lambda store: store.lock_sharing("coordinators"),
    "share_folder": lambda store: store.share_folder("coordinators", GRETA),
    "add_drive_member": lambda store: store.add_drive_member("coordinators", GRETA),
    "account_that_wrote": lambda store: store.account_that_wrote(FileCopy(_FILE, _CONTENT)),
    "rclone_name": lambda store: store.rclone_name("shared"),
}
"""One call of each method that names a folder or a file, by its method."""


class _ChangesOfFolder(NetworkListing):
    """A drive's listing that also lists a change, which names the folder and the mark asked."""

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List the removal of the folder, with a next mark that follows the mark given."""
        removal = ItemChange(item=StoreItemId(folder), listed=None)
        return ChangeList(changes=(removal,), mark=ListingMark(f"after {mark}"))


def _mounted_at(path: str) -> MountedStore:
    """Mount a drive that holds a record file and a coordinators' folder open to a link."""
    drive = FakeCloudStore()
    drive.write_file(_FILE, _CONTENT)
    drive.make_folder("coordinators")
    return MountedStore(
        drive,
        path,
        accesses={"coordinators": [LINK]},
        writers={_FILE: StorageAccountId("nuria@example.org")},
        listing_of=_ChangesOfFolder,
    )


def test_a_drive_at_two_letters_gives_every_computer_one_name_for_a_file() -> None:
    drive = FakeCloudStore()
    hers, his = at_path(drive, _ON_Z), at_path(drive, _ON_Y)

    hers.write_file(_FILE, _CONTENT)

    named = [StoredFile(path=_FILE, size=len(_CONTENT))]
    assert hers.list_files("shared") == his.list_files("shared") == named
    assert his.read_file(_FILE) == _CONTENT


# A folder may repeat the name of a folder above it, so the parts of the path and of the name come
# from one small set, and many examples repeat the computer's path inside the name.
_PARTS: Final = st.sampled_from(["shared", "PACHA · Bosque Alto", "Z:", "records", "a.jsonl"])


@given(
    kept=st.lists(_PARTS, min_size=1, max_size=3).map("/".join),
    folder=_PARTS,
    inside=st.lists(_PARTS, min_size=1, max_size=4).map("/".join),
)
def test_a_path_that_the_store_gives_back_comes_out_as_the_name_that_went_in(
    kept: str, folder: str, inside: str
) -> None:
    store = at_path(FakeCloudStore(), kept)
    name = f"{folder}/{inside}"

    store.write_file(name, _CONTENT)

    assert [stored.path for stored in store.list_files(folder)] == [name]
    assert list(store.hashes_under(folder, HashKind.SHA256)) == [name]


# The answer of ``rclone_name`` holds this computer's path, so the next test checks it.
@pytest.mark.parametrize("method", [method for method in _CALLS if method != "rclone_name"])
def test_each_call_has_the_effect_and_the_answer_of_the_storage_s_own_call(method: str) -> None:
    call = _CALLS[method]
    by_name, by_path = _mounted_at(""), _mounted_at(_ON_Y)

    expected = call(by_name)
    answer = call(NamedFolderStore(by_path, by_path, lambda: WholeFolder(_ON_Y)))

    assert answer == expected
    assert by_path.asked == [f"{_ON_Y}/{name}" if name else _ON_Y for name in by_name.asked]
    # The two fakes compare their files, their folders and the folders with sharing locked.
    assert by_path.files == by_name.files
    assert by_path.accesses == by_name.accesses
    assert by_path.drive_members == by_name.drive_members


# A computer that reaches «shared» and «third» alone asks the storage for them by their own paths.
# A question about the storage has the empty name, which the shared folder answers (UC-15 E4).
@pytest.mark.parametrize(
    ("ask", "asked"),
    [
        (lambda store: store.read_file(_FILE), f"d/1/{_FILE.removeprefix('shared/')}"),
        (lambda store: store.list_folders("third"), "d/3"),
        (lambda store: store.room(""), "d/1"),
        (lambda store: store.items(""), "d/1"),
        (lambda store: store.rclone_name(""), "d/1"),
    ],
    ids=["a file", "a folder", "room", "items", "rclone's name"],
)
def test_a_name_in_a_lone_folder_reaches_the_path_of_that_folder(
    ask: Callable[[_Store], object], asked: str
) -> None:
    drive = FakeCloudStore({f"d/1/{_FILE.removeprefix('shared/')}": _CONTENT})
    drive.make_folder("d/3")
    mounted = MountedStore(drive, "")

    ask(NamedFolderStore(mounted, mounted, lambda: LoneFolders("d/1", third="d/3")))

    assert mounted.asked == [asked]


def test_the_files_of_a_lone_folder_have_the_names_that_every_computer_gives_them() -> None:
    lone = FakeCloudStore({f"d/1/{_FILE.removeprefix('shared/')}": _CONTENT})
    mounted = MountedStore(lone, "")
    store = NamedFolderStore(mounted, mounted, lambda: LoneFolders("d/1"))

    assert [stored.path for stored in store.list_files("shared")] == [_FILE]
    assert list(store.hashes_under("shared", HashKind.SHA256)) == [_FILE]


@pytest.mark.parametrize("name", ["", "coordinators", "coordinators/people/a.json"])
def test_a_folder_that_the_storage_shares_nowhere_is_refused_before_any_call(name: str) -> None:
    mounted = MountedStore(FakeCloudStore(), "")
    store = NamedFolderStore(mounted, mounted, lambda: LoneFolders("d/1"))

    with pytest.raises(CloudStoreError, match="shares no folder"):
        store.list_folders(name)

    assert not mounted.asked


def test_media_gets_rclone_s_name_of_a_folder_at_the_path_of_this_computer() -> None:
    mounted = _mounted_at(_ON_Y)

    named = NamedFolderStore(mounted, mounted, lambda: WholeFolder(_ON_Y)).rclone_name("shared")

    assert named == (mounted.control, f"{_ON_Y}/shared")


@pytest.mark.parametrize("method", _CALLS)
def test_a_call_before_a_founding_or_a_sign_up_fails_without_reaching_the_storage(
    method: str,
) -> None:
    mounted = MountedStore(FakeCloudStore(), _ON_Z)
    store = NamedFolderStore(mounted, mounted, FakeOrganisationFolders().last)

    with pytest.raises(CloudStoreError, match="founded or joined no organisation"):
        _CALLS[method](store)

    assert not mounted.asked


def test_a_founding_while_the_core_runs_opens_the_store_at_its_folder() -> None:
    drive, kept = FakeCloudStore(), FakeOrganisationFolders()
    mounted = MountedStore(drive, _ON_Z)
    store = NamedFolderStore(mounted, mounted, kept.last)
    with pytest.raises(CloudStoreError):
        store.write_file(_FILE, _CONTENT)

    kept.keep(WholeFolder(_ON_Z), StorageKind.NETWORK_DRIVE)
    store.write_file(_FILE, _CONTENT)

    assert drive.files == {_FILE: _CONTENT}


def test_the_item_limit_belongs_to_the_storage_and_needs_no_folder() -> None:
    mounted = MountedStore(FakeCloudStore(), _ON_Z)

    limit = NamedFolderStore(mounted, mounted, lambda: None).item_limit()

    assert limit == mounted.item_limit()
