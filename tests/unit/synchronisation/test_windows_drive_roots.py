r"""A Windows computer reaches each network drive from that drive's own root (D-263, D-812).

Windows gives each drive a root of its own, such as «Z:\», and reads «/» as the root of the
current drive only. The store therefore sends each call to rclone's local backend at the root of
its path's drive, while a place keeps its path in «/» form, such as «Z:/Proyectos». A control
that holds one fake store per root stands in for rclone, so a call at any other root fails as
rclone fails at a folder that does not exist (C12 of D-1066).
"""

import contextlib
import hashlib
import string
import uuid
from collections.abc import Callable, Iterator, Mapping
from pathlib import PurePath, PurePosixPath, PureWindowsPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import (
    ExistingOrganisation,
    SharedFolder,
    StorageAccess,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import PlaceKind, StorageKind
from pacha.shared_kernel.identifiers import OrganisationId, StoragePlaceId
from pacha.synchronisation.adapters.folder_lookup import drive_folder_reading
from pacha.synchronisation.adapters.network_drives import DrivePlaces, drive_root_of
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.adapters.store_root import StoreRoot
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    DriveFolder,
    folder_name_of,
)
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import (
    HashKind,
    SharingLock,
    StoredFile,
    StoredFileMissingError,
)
from tests.support.network_drive import (
    FOUNDER_NAME,
    ORGANISATION_NAME,
    FakeNetworkDrives,
    founding_file,
    record_path,
)
from tests.support.rclones import listening_at
from tests.support.synchronisation import FakeCloudStore

_Y: Final = PureWindowsPath("Y:\\")
_Z: Final = PureWindowsPath("Z:\\")
_ACCESS: Final = StorageAccess(
    storage=StorageKind.NETWORK_DRIVE, client=None, account=None, login=None
)
_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607103"))
_FOLDER: Final = f"Proyectos/{folder_name_of(ORGANISATION_NAME)}"
_FILE: Final = f"{_FOLDER}/people.json"


class _RootsControl(RcloneControl):
    """A control whose local backend holds a fake store at each root, and notes each call.

    Attributes:
        roots: The fake store of each root, by rclone's name of the root, such as «Z:/».
        reached: The root and the path from it of each call, in order.
    """

    def __init__(self, *roots: str) -> None:
        super().__init__(listening_at("http://127.0.0.1:9/"))
        self.roots = {root: FakeCloudStore() for root in roots}
        self.reached: list[tuple[str, str]] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        path = str(params.get("remote", ""))
        store = self._store(str(params["fs"]), path)
        options = params.get("opt")
        asked = options if isinstance(options, dict) else {}
        if command == "operations/fsinfo":
            return {"Hashes": [HashKind.SHA256.value]}
        if command == "operations/list":
            return _listing(store, path, asked)
        if command == "operations/stat":
            return {"item": _hashed(store, path)}
        changes = {
            "operations/mkdir": store.make_folder,
            "operations/deletefile": store.remove_file,
            "operations/purge": store.remove_folder,
        }
        changes[command](path)
        return {}

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        path = f"{folder}/{name}" if folder else name
        self._store(fs, path).write_file(path, content)

    def download(self, fs: str, path: str) -> bytes:
        return self._store(fs, path).read_file(path)

    @contextlib.contextmanager
    def downloading(self, fs: str, path: str) -> Iterator[Iterator[bytes]]:
        yield iter([self._store(fs, path).read_file(path)])

    def _store(self, root: str, path: str) -> FakeCloudStore:
        self.reached.append((root, path))
        if root not in self.roots:
            # rclone reads a root that the computer lacks as a folder that does not exist.
            message = f"directory not found: {root}{path}"
            raise StoredFileMissingError(message)
        return self.roots[root]


def _listing(store: FakeCloudStore, path: str, asked: Mapping[str, object]) -> dict[str, object]:
    if asked.get("dirsOnly"):
        return {"list": [{"Name": name} for name in store.list_folders(path)]}
    files = store.list_files(path)
    if asked.get("showHash"):
        return {"list": [_hashed(store, stored.path) for stored in files]}
    return {"list": [{"Path": stored.path, "Size": stored.size} for stored in files]}


def _hashed(store: FakeCloudStore, path: str) -> dict[str, object]:
    digest = hashlib.sha256(store.files[path]).hexdigest()
    return {"Path": path, "Hashes": {HashKind.SHA256.value: digest}}


def _signed_in(control: RcloneControl, *drives: PurePath) -> SignedInStore:
    return SignedInStore(control, FakeNetworkDrives(list(drives)))


def _provider(
    control: RcloneControl, *, organisation_root: str | None = None
) -> RcloneStorageProvider:
    drives = FakeNetworkDrives([_Y, _Z])
    kept = None if organisation_root is None else WholeFolder(organisation_root)
    return RcloneStorageProvider(
        SignedInStore(control, drives), (), organisation=kept, drives=drives
    )


def test_each_drive_lists_its_places_from_its_own_root() -> None:
    control = _RootsControl("Y:/", "Z:/")
    control.roots["Y:/"].make_folder("Datos")
    control.roots["Z:/"].make_folder("Proyectos")

    places = _provider(control).places_for(_ACCESS)

    kind = PlaceKind.NETWORK_DRIVE_FOLDER
    assert places == [
        StoragePlace(place=StoragePlaceId("Y:/Datos"), name="Y:\\Datos", kind=kind),
        StoragePlace(place=StoragePlaceId("Z:/Proyectos"), name="Z:\\Proyectos", kind=kind),
    ]
    assert control.reached == [("Y:/", ""), ("Z:/", "")]


@pytest.mark.parametrize(
    ("root", "place"), [("Y:/", "Datos"), ("Z:/", "Proyectos")], ids=["drive Y:", "drive Z:"]
)
def test_a_founding_writes_its_folders_under_the_root_of_the_place_s_drive(
    root: str, place: str
) -> None:
    control = _RootsControl("Y:/", "Z:/")
    control.roots[root].make_folder(place)
    provider = _provider(control)

    provider.create_folders(StoragePlaceId(f"{root}{place}"), ORGANISATION_NAME)

    made = f"{place}/{folder_name_of(ORGANISATION_NAME)}"
    folders = control.roots[root].folders
    assert {f"{made}/{SHARED_FOLDER}", f"{made}/{COORDINATORS_FOLDER}"} <= folders
    assert {reached for reached, _ in control.reached} == {root}


def test_a_founding_file_on_a_drive_is_read_back_under_its_drive_s_path() -> None:
    control = _RootsControl("Y:/", "Z:/")
    founded = f"Z:/{_FOLDER}"
    content = founding_file(f"{founded}/{SHARED_FOLDER}").content
    control.roots["Z:/"].write_file(record_path(_FOLDER), content)

    found = _provider(control).folder_named(StoragePlaceId("Z:/Proyectos"), ORGANISATION_NAME)

    assert found is not None
    assert found.folder == SharedFolder(folder=founded, shared_by="")
    assert found.founding == ExistingOrganisation(
        organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME
    )


@pytest.mark.parametrize("root", ["Y:/Datos", "Z:/Proyectos"], ids=["drive Y:", "drive Z:"])
def test_a_folder_on_either_drive_allows_no_sharing_setting(root: str) -> None:
    provider = _provider(_RootsControl(), organisation_root=f"{root}/PACHA · Invented Group")

    assert provider.sharing_lock_of(_ORGANISATION) is SharingLock.NOT_ALLOWED


def _read_in_chunks(store: SignedInStore) -> bytes:
    with store.reading_in_chunks(f"Z:/{_FILE}") as chunks:
        return b"".join(chunks)


_ACTS: Final[dict[str, tuple[Callable[[SignedInStore], object], list[str]]]] = {
    "write_file": (lambda store: store.write_file(f"Z:/{_FILE}", b"{}"), [_FILE]),
    "read_file": (lambda store: store.read_file(f"Z:/{_FILE}"), [_FILE]),
    "reading_in_chunks": (_read_in_chunks, [_FILE]),
    "list_files": (lambda store: store.list_files(f"Z:/{_FOLDER}"), [_FOLDER]),
    "list_folders": (lambda store: store.list_folders(f"Z:/{_FOLDER}"), [_FOLDER]),
    "remove_file": (lambda store: store.remove_file(f"Z:/{_FILE}"), [_FILE]),
    "make_folder": (lambda store: store.make_folder(f"Z:/{_FOLDER}/a"), [f"{_FOLDER}/a"]),
    "make_folders": (
        lambda store: store.make_folders(f"Z:/{_FOLDER}", ["a", "b"]),
        ["", f"{_FOLDER}/a", f"{_FOLDER}/b"],
    ),
    "remove_folder": (lambda store: store.remove_folder(f"Z:/{_FOLDER}"), [_FOLDER]),
    "offered": (lambda store: store.offered(f"Z:/{_FOLDER}"), [""]),
    "hashes_under": (
        lambda store: store.hashes_under(f"Z:/{_FOLDER}", HashKind.SHA256),
        [_FOLDER],
    ),
    "hash_of": (lambda store: store.hash_of(f"Z:/{_FILE}", HashKind.SHA256), [_FILE]),
}


@pytest.mark.parametrize(("act", "paths"), _ACTS.values(), ids=_ACTS.keys())
def test_each_call_reaches_the_drive_s_root_with_the_path_from_that_root(
    act: Callable[[SignedInStore], object], paths: list[str]
) -> None:
    control = _RootsControl("Y:/", "Z:/")
    control.roots["Z:/"].write_file(_FILE, b'{"person": "a"}')

    act(_signed_in(control, _Y, _Z))

    assert control.reached == [("Z:/", path) for path in paths]


def test_a_listing_gives_each_file_by_its_path_in_the_store_with_its_drive() -> None:
    control = _RootsControl("Z:/")
    control.roots["Z:/"].write_file(_FILE, b'{"person": "a"}')
    store = _signed_in(control, _Z)

    listed = store.list_files(f"Z:/{_FOLDER}")
    hashed = store.hashes_under(f"Z:/{_FOLDER}", HashKind.SHA256)

    assert listed == [StoredFile(path=f"Z:/{_FILE}", size=len(b'{"person": "a"}'))]
    assert hashed == {f"Z:/{_FILE}": hashlib.sha256(b'{"person": "a"}').hexdigest()}


@pytest.mark.parametrize(
    ("drives", "path", "root"),
    [
        ([PurePosixPath("/mnt/office")], "mnt/office/Proyectos", StoreRoot("/", "")),
        ([PurePosixPath("/")], "srv/Proyectos", StoreRoot("/", "")),
        ([_Y, _Z], "Z:", StoreRoot("Z:/", "Z:")),
        ([_Y, _Z], "Z:/Proyectos", StoreRoot("Z:/", "Z:")),
        (
            [PureWindowsPath("\\\\office\\share\\")],
            "office/share/Proyectos",
            StoreRoot("//office/share/", "office/share"),
        ),
    ],
    ids=[
        "a mount of Linux",
        "a drive at the root of the file system",
        "a drive's own root",
        "a folder on the second of two drives",
        "a share that Windows names by its server",
    ],
)
def test_the_root_of_a_path_is_the_root_of_the_drive_that_holds_it(
    drives: list[PurePath], path: str, root: StoreRoot
) -> None:
    assert drive_root_of(path, drives) == root


_NAME: Final = st.text(st.characters(exclude_characters="/\\\x00"), min_size=1, max_size=12)


@given(letter=st.sampled_from(string.ascii_uppercase), names=st.lists(_NAME, max_size=4))
def test_a_path_on_a_windows_drive_returns_from_its_root_unchanged(
    letter: str, names: list[str]
) -> None:
    path = "/".join([f"{letter}:", *names])

    root = drive_root_of(path, [PureWindowsPath(f"{letter}:\\")])

    assert root is not None
    assert root.inside(path) == "/".join(names)
    assert root.outside(root.inside(path)) == path


@given(names=st.lists(_NAME, min_size=1, max_size=4))
def test_a_path_on_a_mount_reaches_rclone_as_the_store_names_it(names: list[str]) -> None:
    path = "/".join(["mnt", "office", *names])

    root = drive_root_of(path, [PurePosixPath("/mnt/office")])

    assert root is not None
    assert root.inside(path) == path
    assert root.outside(path) == path


@pytest.mark.parametrize("letter", ["Z:", "z:"], ids=["as Windows lists it", "in lower case"])
def test_a_folder_opened_on_a_windows_drive_is_read_in_the_store_s_form(letter: str) -> None:
    control = _RootsControl("Y:/", "Z:/")
    founded = f"Z:/{_FOLDER}"
    content = founding_file(f"{founded}/{SHARED_FOLDER}").content
    control.roots["Z:/"].write_file(record_path(_FOLDER), content)
    # The folder lies on the second drive, so the search must ask every drive of the computer.
    drives = FakeNetworkDrives([_Y, _Z])
    store = SignedInStore(control, drives)
    # Windows reads both letters as one drive, and the store names the drive as Windows lists it.
    opened = DriveFolder(f"{letter}\\Proyectos\\{folder_name_of(ORGANISATION_NAME)}")

    reading = drive_folder_reading(store, DrivePlaces(store, drives), opened, PureWindowsPath)

    assert reading is not None
    assert reading.folder == SharedFolder(folder=f"{founded}/{SHARED_FOLDER}", shared_by="")


@pytest.mark.parametrize(
    "drive", [_Z, PurePosixPath("/mnt/office")], ids=["drive Z:", "a mount of Linux"]
)
def test_a_drive_opened_at_its_own_root_holds_no_organisation(drive: PurePath) -> None:
    places = DrivePlaces(FakeCloudStore(), FakeNetworkDrives([drive]))

    # The organisation's folder lies inside a place, and a place lies inside a drive, so the
    # drive's root holds no organisation (UC-44 E3.2).
    assert places.folder_opened(drive) is None
