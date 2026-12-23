"""The storage adapter founds on a network drive that rclone's local backend serves, and opens it.

The drive is a folder of the test, which the variable PACHA_NETWORK_DRIVES names as the drives'
adapter reads it in a journey (D-1119). The running core's store sends each call to rclone at the
root of the file system that holds the drive, «/» on Linux and macOS and the drive's own root on
Windows, as rclone serves a web storage from the root of a remote (D-263). A place is therefore
a folder's path, and the founding writes real folders on the disk. A person who signs up on the
drive opens the organisation's folder herself, and the adapter reads its founding record
(UC-44 E3.2).
"""

import string
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import (
    ConnectionState,
    ExistingOrganisation,
    SharedFolder,
    StorageAccess,
)
from pacha.shared_kernel.enumerations import PlaceKind, StorageKind
from pacha.shared_kernel.identifiers import StoragePlaceId
from pacha.shared_kernel.records import encode_record, fingerprint_of
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
)
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    DriveFolder,
    folder_name_of,
)
from pacha.synchronisation.ports import FolderFound, FoundingRecordReading
from pacha.synchronisation.records import FoundingBody, read_body
from tests.support.network_drive import (
    FOUNDER_NAME,
    ORGANISATION_NAME,
    FoundingFile,
    founding_file,
    record_path,
    with_broken_signature,
)

_ACCESS: Final = StorageAccess(
    storage=StorageKind.NETWORK_DRIVE, client=None, account=None, login=None
)
# Windows keeps these names for its devices in any case, so a folder named «NUL» never appears
# in a listing there.
_WINDOWS_DEVICES: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"{port}{digit}" for port in ("COM", "LPT") for digit in range(10)}
)
# Folder names that every system's file system keeps as written, with a space, a hash and the
# dot of PACHA's folder names; no two differ only in case, which macOS would merge.
_NAMES: Final = st.text(
    alphabet=string.ascii_letters + string.digits + " -_#·", min_size=1, max_size=12
).filter(lambda name: name.strip() == name and name.upper() not in _WINDOWS_DEVICES)


@pytest.fixture(scope="module")
def drives_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("drives")


def _provider(control: RcloneControl, drive: Path) -> RcloneStorageProvider:
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: str(drive)})
    return RcloneStorageProvider(SignedInStore(control, drives), (), drives=drives)


def _root(place: str) -> str:
    return f"{place.strip('/')}/{folder_name_of(ORGANISATION_NAME)}"


@pytest.fixture
def office(tmp_path: Path) -> Path:
    drive = tmp_path / "office drive"
    (drive / "Proyectos").mkdir(parents=True)
    (drive / "Archivo").mkdir()
    (drive / "notes.txt").write_text("not a place", encoding="utf-8")
    return drive


def test_the_founding_creates_its_folders_in_a_listed_place(
    rclone_control: RcloneControl, office: Path
) -> None:
    provider = _provider(rclone_control, office)
    places = provider.places_for(_ACCESS)
    assert [place.name for place in places] == [str(office / "Archivo"), str(office / "Proyectos")]
    proyectos = places[1]

    provider.create_folders(proyectos.place, ORGANISATION_NAME)

    assert proyectos.kind is PlaceKind.NETWORK_DRIVE_FOLDER
    assert proyectos.name == str(office / "Proyectos")
    made = office / "Proyectos" / folder_name_of(ORGANISATION_NAME)
    assert sorted(path.name for path in made.iterdir()) == sorted(
        [SHARED_FOLDER, COORDINATORS_FOLDER]
    )


def test_a_folder_without_a_record_file_holds_no_founding(
    rclone_control: RcloneControl, office: Path
) -> None:
    provider = _provider(rclone_control, office)
    place = StoragePlaceId((office / "Proyectos").as_posix())
    provider.create_folders(place, ORGANISATION_NAME)

    found = provider.folder_named(place, ORGANISATION_NAME)

    assert found == FolderFound(
        folder=SharedFolder(folder=_root(place), shared_by=""), founding=None
    )


def test_a_founding_file_on_the_drive_names_the_organisation(
    rclone_control: RcloneControl, office: Path
) -> None:
    place = StoragePlaceId((office / "Proyectos").as_posix())
    path = Path("/") / record_path(_root(place))
    path.parent.mkdir(parents=True)
    path.write_bytes(founding_file(f"{_root(place)}/{SHARED_FOLDER}").content)

    found = _provider(rclone_control, office).folder_named(place, ORGANISATION_NAME)

    assert found is not None
    assert found.founding == ExistingOrganisation(
        organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME
    )


def test_a_name_typed_in_other_capitals_reads_the_folder_as_the_drive_lists_it(
    rclone_control: RcloneControl, office: Path
) -> None:
    # A Linux disk tells capitals apart, so only the listed name reads the file; an SMB share
    # holds both spellings as one folder (UC-46 V1).
    place = StoragePlaceId((office / "Proyectos").as_posix())
    path = Path("/") / record_path(_root(place))
    path.parent.mkdir(parents=True)
    path.write_bytes(founding_file(f"{_root(place)}/{SHARED_FOLDER}").content)

    found = _provider(rclone_control, office).folder_named(place, ORGANISATION_NAME.upper())

    assert found is not None
    assert found.folder.folder == _root(place)
    assert found.founding == ExistingOrganisation(
        organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME
    )


def test_a_record_file_whose_signature_fails_names_no_organisation(
    rclone_control: RcloneControl, office: Path
) -> None:
    place = StoragePlaceId((office / "Proyectos").as_posix())
    path = Path("/") / record_path(_root(place))
    path.parent.mkdir(parents=True)
    content = founding_file(f"{_root(place)}/{SHARED_FOLDER}").content
    path.write_bytes(with_broken_signature(content))

    found = _provider(rclone_control, office).folder_named(place, ORGANISATION_NAME)

    assert found is not None
    assert found.founding is None
    assert path.read_bytes() == with_broken_signature(content)


def _write_founded(folder: Path) -> FoundingFile:
    """Write a founder's first record file into an organisation's folder on the disk."""
    root = folder.as_posix().strip("/")
    written = founding_file(f"{root}/{SHARED_FOLDER}")
    path = Path("/") / record_path(root)
    path.parent.mkdir(parents=True)
    path.write_bytes(written.content)
    return written


def test_a_drive_folder_gives_its_founding_record_with_no_sharer(
    rclone_control: RcloneControl, office: Path
) -> None:
    folder = office / "Proyectos" / folder_name_of(ORGANISATION_NAME)
    written = _write_founded(folder)

    reading = _provider(rclone_control, office).folder_at(DriveFolder(str(folder)))

    assert reading is not None
    shared = f"{folder.as_posix().strip('/')}/{SHARED_FOLDER}"
    assert reading.folder == SharedFolder(folder=shared, shared_by="")
    assert reading.storage is StorageKind.NETWORK_DRIVE
    assert reading.founding_record == FoundingRecordReading(
        fingerprint=fingerprint_of(encode_record(written.records[0])),
        organisation=read_body(FoundingBody, written.records[0]).organisation,
        organisation_name=ORGANISATION_NAME,
        signature_valid=True,
        founder_key=bytes.fromhex(read_body(FoundingBody, written.records[0]).computer_public_key),
    )


def _off_the_drives(office: Path) -> Path:
    folder = office.parent / "elsewhere" / folder_name_of(ORGANISATION_NAME)
    _write_founded(folder)
    return folder


def _missing(office: Path) -> Path:
    return office / "Proyectos" / folder_name_of("Nobody")


def _without_shared_folder(office: Path) -> Path:
    folder = office / "Proyectos" / folder_name_of(ORGANISATION_NAME)
    (folder / COORDINATORS_FOLDER).mkdir(parents=True)
    return folder


@pytest.mark.parametrize(
    "folder_of",
    [
        pytest.param(_off_the_drives, id="a founded folder off the drives"),
        pytest.param(_missing, id="a missing folder"),
        pytest.param(_without_shared_folder, id="a folder without its shared folder"),
    ],
)
def test_a_drive_folder_gives_nothing_unless_a_drive_holds_its_shared_folder(
    rclone_control: RcloneControl, office: Path, folder_of: Callable[[Path], Path]
) -> None:
    folder = folder_of(office)

    reading = _provider(rclone_control, office).folder_at(DriveFolder(str(folder)))

    assert reading is None


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows ignores a folder's mode bits, so chmod(0) leaves the folder readable",
)
def test_a_drive_that_denies_its_folder_answers_and_offers_nothing(
    rclone_control: RcloneControl, office: Path
) -> None:
    provider = _provider(rclone_control, office)
    office.chmod(0)
    try:
        places = provider.places_for(_ACCESS)
        connection = provider.connection_state(StorageKind.NETWORK_DRIVE)
        reading = provider.folder_at(DriveFolder(str(office / "Proyectos")))
    finally:
        office.chmod(0o755)

    assert not places
    assert connection == ConnectionState(network_answers=True, storage_answers=True)
    assert reading is None


@settings(max_examples=20, deadline=None)
@given(
    folders=st.lists(_NAMES, min_size=1, max_size=3, unique_by=str.casefold),
    organisation=_NAMES,
)
def test_every_listed_place_takes_the_founding_folders_and_reads_them_back(
    rclone_control: RcloneControl, drives_root: Path, folders: list[str], organisation: str
) -> None:
    drive = Path(tempfile.mkdtemp(dir=drives_root))
    for name in folders:
        (drive / name).mkdir()
    provider = _provider(rclone_control, drive)

    places = provider.places_for(_ACCESS)

    assert {place.name for place in places} == {str(drive / name) for name in folders}
    for place in places:
        assert provider.folder_named(place.place, organisation) is None
        provider.create_folders(place.place, organisation)
        found = provider.folder_named(place.place, organisation)
        root = f"{place.place.strip('/')}/{folder_name_of(organisation)}"
        assert found == FolderFound(folder=SharedFolder(folder=root, shared_by=""), founding=None)
        assert (Path(place.place) / folder_name_of(organisation) / SHARED_FOLDER).is_dir()
