"""The storage adapter serves a network drive: its places, its connection, its sharing and folders.

A place of a network drive is a folder of this computer's file system, named by its path, and
the computer reaches the drive with the office's network account (D-812). The adapter reads the
drive through the cloud store, which rclone's local backend serves (D-263); these tests put the
fake store and the drives of the test behind the same protocols (C12 of D-1066).
"""

import unicodedata
import uuid
from pathlib import PurePosixPath

import pytest

from pacha.shared_kernel.dtos import (
    ConnectionState,
    ExistingOrganisation,
    NetworkDriveLogin,
    SharedFolder,
    StorageAccess,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import PlaceKind, StorageKind
from pacha.shared_kernel.identifiers import OrganisationId, StoragePlaceId
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    FolderFound,
    SharingLock,
    StoredFileMissingError,
)
from tests.support.network_drive import (
    FOUNDER_NAME,
    ORGANISATION_NAME,
    PASSWORD,
    FakeNetworkDrives,
    founding_file,
    record_path,
    with_broken_signature,
)
from tests.support.synchronisation import FakeCloudStore

_OFFICE = PurePosixPath("/mnt/office")
_LAB = PurePosixPath("/mnt/lab")
_PLACE = StoragePlaceId("/mnt/office/Proyectos")
_ROOT = f"mnt/office/Proyectos/{folder_name_of(ORGANISATION_NAME)}"
_SHARED = f"{_ROOT}/{SHARED_FOLDER}"
_ORGANISATION = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607101"))
_ACCESS = StorageAccess(
    storage=StorageKind.NETWORK_DRIVE,
    client=None,
    account=None,
    login=NetworkDriveLogin(user_name="oficina", password=PASSWORD),
)


def _provider(store: FakeCloudStore, *drives: PurePosixPath) -> RcloneStorageProvider:
    return RcloneStorageProvider(store, (), drives=FakeNetworkDrives(list(drives)))


def _place(path: str) -> StoragePlace:
    return StoragePlace(place=StoragePlaceId(path), name=path, kind=PlaceKind.NETWORK_DRIVE_FOLDER)


# places_for -------------------------------------------------------------------------------------


def test_a_computer_without_a_network_drive_lists_no_place() -> None:
    provider = _provider(FakeCloudStore())

    places = provider.places_for(_ACCESS)

    assert not places


def test_a_drive_without_a_folder_lists_no_place() -> None:
    store = FakeCloudStore(folders={"mnt", "mnt/office"})

    places = _provider(store, _OFFICE).places_for(_ACCESS)

    assert not places


def test_a_drive_with_one_folder_lists_that_folder_by_its_path() -> None:
    store = FakeCloudStore()
    store.make_folder("mnt/office/Proyectos")

    places = _provider(store, _OFFICE).places_for(_ACCESS)

    assert places == [_place("/mnt/office/Proyectos")]


def test_several_folders_come_drive_by_drive_in_order_and_files_are_no_places() -> None:
    store = FakeCloudStore()
    for folder in ("mnt/office/Proyectos", "mnt/office/Archivo", "mnt/lab/Cámaras 2026"):
        store.make_folder(folder)
    store.write_file("mnt/office/notes.txt", b"not a folder")
    store.make_folder("mnt/office/Archivo/2025")

    places = _provider(store, _OFFICE, _LAB).places_for(_ACCESS)

    assert places == [
        _place("/mnt/office/Archivo"),
        _place("/mnt/office/Proyectos"),
        _place("/mnt/lab/Cámaras 2026"),
    ]


def test_a_drive_that_went_away_hides_no_other_drive() -> None:
    store = FakeCloudStore()
    store.make_folder("mnt/lab/Fauna")

    places = _provider(store, _OFFICE, _LAB).places_for(_ACCESS)

    assert places == [_place("/mnt/lab/Fauna")]


def test_a_listing_fails_when_no_drive_answers() -> None:
    store = FakeCloudStore(unreachable=True)

    with pytest.raises(CloudStoreUnreachableError):
        _provider(store, _OFFICE, _LAB).places_for(_ACCESS)


def test_the_only_drive_that_went_away_fails_the_listing() -> None:
    with pytest.raises(StoredFileMissingError):
        _provider(FakeCloudStore(), _OFFICE).places_for(_ACCESS)


@pytest.mark.parametrize("storage", [StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE])
def test_the_places_of_a_web_storage_wait_for_its_sign_in(storage: StorageKind) -> None:
    access = _ACCESS.model_copy(update={"storage": storage, "login": None})

    with pytest.raises(NotImplementedError, match="S19"):
        _provider(FakeCloudStore(), _OFFICE).places_for(access)


# connection_state -------------------------------------------------------------------------------


def test_a_drive_that_answers_shows_the_network_and_the_drive_answering() -> None:
    store = FakeCloudStore(folders={"mnt", "mnt/office"})

    state = _provider(store, _OFFICE).connection_state(StorageKind.NETWORK_DRIVE)

    assert state == ConnectionState(network_answers=True, storage_answers=True)


def test_one_drive_that_answers_is_enough() -> None:
    store = FakeCloudStore(folders={"mnt", "mnt/lab"})

    state = _provider(store, _OFFICE, _LAB).connection_state(StorageKind.NETWORK_DRIVE)

    assert state == ConnectionState(network_answers=True, storage_answers=True)


@pytest.mark.parametrize(
    ("store", "drives"),
    [
        (FakeCloudStore(unreachable=True), [_OFFICE]),
        (FakeCloudStore(), [_OFFICE]),
        (FakeCloudStore(folders={"mnt", "mnt/office"}), []),
    ],
    ids=["drive does not answer", "drive went away", "no drive"],
)
def test_without_an_answer_neither_the_network_nor_the_drive_answers(
    store: FakeCloudStore, drives: list[PurePosixPath]
) -> None:
    state = _provider(store, *drives).connection_state(StorageKind.NETWORK_DRIVE)

    assert state == ConnectionState(network_answers=False, storage_answers=False)


@pytest.mark.parametrize("storage", [StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE])
def test_the_connection_of_a_web_storage_waits_for_its_sign_in(storage: StorageKind) -> None:
    with pytest.raises(NotImplementedError, match="S19"):
        _provider(FakeCloudStore(), _OFFICE).connection_state(storage)


# sharing_lock_of --------------------------------------------------------------------------------


def test_a_folder_on_a_network_drive_allows_no_sharing_setting() -> None:
    store = FakeCloudStore()
    store.make_folder("mnt/office/Proyectos")
    provider = _provider(store, _OFFICE)
    provider.create_folders(_PLACE, ORGANISATION_NAME)

    lock = provider.sharing_lock_of(_ORGANISATION)

    assert lock is SharingLock.NOT_ALLOWED


def test_a_folder_on_the_second_of_two_drives_allows_no_sharing_setting() -> None:
    store = FakeCloudStore()
    store.make_folder("mnt/office/Proyectos")
    provider = _provider(store, _LAB, _OFFICE)
    provider.create_folders(_PLACE, ORGANISATION_NAME)

    lock = provider.sharing_lock_of(_ORGANISATION)

    assert lock is SharingLock.NOT_ALLOWED


def test_a_drive_at_the_root_of_the_file_system_holds_every_folder() -> None:
    provider = RcloneStorageProvider(
        FakeCloudStore(),
        (),
        organisation_root=_ROOT,
        drives=FakeNetworkDrives([PurePosixPath("/")]),
    )

    lock = provider.sharing_lock_of(_ORGANISATION)

    assert lock is SharingLock.NOT_ALLOWED


def test_a_sharing_setting_without_a_known_folder_fails_as_the_store_does() -> None:
    with pytest.raises(CloudStoreError):
        _provider(FakeCloudStore(), _OFFICE).sharing_lock_of(_ORGANISATION)


@pytest.mark.parametrize(
    ("root", "drives"),
    [
        (f"Mi unidad/{folder_name_of(ORGANISATION_NAME)}", [_OFFICE]),
        (f"mnt/office2/{folder_name_of('X')}", [_OFFICE]),
        (f"Mi unidad/{folder_name_of(ORGANISATION_NAME)}", []),
    ],
    ids=["web storage", "drive whose name starts like the drive", "computer without a drive"],
)
def test_a_folder_outside_every_network_drive_waits_for_the_web_storages(
    root: str, drives: list[PurePosixPath]
) -> None:
    provider = RcloneStorageProvider(
        FakeCloudStore(), (), organisation_root=root, drives=FakeNetworkDrives([*drives])
    )

    with pytest.raises(NotImplementedError, match="S20"):
        provider.sharing_lock_of(_ORGANISATION)


# folder_named -----------------------------------------------------------------------------------


def test_a_place_without_the_folder_holds_none() -> None:
    store = FakeCloudStore()
    store.make_folder("mnt/office/Proyectos/PACHA · Another Group")

    found = _provider(store, _OFFICE).folder_named(_PLACE, ORGANISATION_NAME)

    assert found is None


def test_a_place_that_does_not_exist_fails_as_a_drive_that_went_away() -> None:
    with pytest.raises(StoredFileMissingError):
        _provider(FakeCloudStore(), _OFFICE).folder_named(_PLACE, ORGANISATION_NAME)


def test_a_folder_without_a_record_file_holds_no_founding() -> None:
    store = FakeCloudStore()
    provider = _provider(store, _OFFICE)
    provider.create_folders(_PLACE, ORGANISATION_NAME)

    found = provider.folder_named(_PLACE, ORGANISATION_NAME)

    assert found == FolderFound(folder=SharedFolder(folder=_ROOT, shared_by=""), founding=None)


def test_a_signed_founding_names_the_organisation_and_its_founder() -> None:
    store = FakeCloudStore()
    store.write_file(record_path(_ROOT), founding_file(_SHARED).content)

    found = _provider(store, _OFFICE).folder_named(_PLACE, ORGANISATION_NAME)

    assert found is not None
    assert found.founding == ExistingOrganisation(
        organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME
    )


def test_a_founding_whose_signature_fails_names_nobody() -> None:
    store = FakeCloudStore()
    store.write_file(record_path(_ROOT), with_broken_signature(founding_file(_SHARED).content))

    found = _provider(store, _OFFICE).folder_named(_PLACE, ORGANISATION_NAME)

    assert found == FolderFound(folder=SharedFolder(folder=_ROOT, shared_by=""), founding=None)


def test_a_forged_file_before_the_founding_leaves_the_founding_found() -> None:
    store = FakeCloudStore()
    forged = with_broken_signature(founding_file(_SHARED, organisation_name="Forged").content)
    store.write_file(record_path(_ROOT, "080000-aaaaaaaaaaaaaaaa-0001.jsonl"), forged)
    store.write_file(record_path(_ROOT), founding_file(_SHARED).content)

    found = _provider(store, _OFFICE).folder_named(_PLACE, ORGANISATION_NAME)

    assert found is not None
    assert found.founding is not None
    assert found.founding.organisation_name == ORGANISATION_NAME


def test_a_web_storage_place_is_read_from_the_root_of_its_store() -> None:
    root = f"Fauna/{folder_name_of(ORGANISATION_NAME)}"
    store = FakeCloudStore()
    store.write_file(record_path(root), founding_file(f"{root}/{SHARED_FOLDER}").content)

    found = _provider(store).folder_named(StoragePlaceId("Fauna"), ORGANISATION_NAME)

    assert found is not None
    assert found.folder.folder == root
    assert found.founding is not None


@pytest.mark.parametrize(
    ("listed", "typed"),
    [
        (ORGANISATION_NAME, ORGANISATION_NAME.lower()),
        ("Asociación Bosque", unicodedata.normalize("NFD", "Asociación Bosque")),
        # A Mac lists «ó» as «o» and a combining accent, and a keyboard types it as one character.
        (unicodedata.normalize("NFD", "Asociación Bosque"), "Asociación Bosque"),
        ("Straße Group", "STRASSE GROUP"),
        # The capital of «ΐ» takes three characters, and composing them gives «Ϊ» and an accent,
        # which fold to another text; only a name decomposed before folding matches here.
        ("Grupo \u0390", "Grupo \u0390".upper()),
    ],
    ids=[
        "other capitals",
        "accent typed as two characters",
        "accent listed as two characters",
        "sharp s in capitals",
        "greek capital of three characters",
    ],
)
def test_a_name_in_other_capitals_or_accent_form_finds_the_folder_as_listed(
    listed: str, typed: str
) -> None:
    # An SMB share holds both spellings as one folder, so founding under the typed one would
    # write into the listed organisation's folder (UC-46 V1).
    root = f"mnt/office/Proyectos/{folder_name_of(listed)}"
    store = FakeCloudStore()
    store.write_file(record_path(root), founding_file(f"{root}/{SHARED_FOLDER}").content)

    found = _provider(store, _OFFICE).folder_named(_PLACE, typed)

    assert found is not None
    assert found.folder.folder == root
    assert found.founding == ExistingOrganisation(
        organisation_name=ORGANISATION_NAME, founder=FOUNDER_NAME
    )


def test_a_place_that_holds_both_spellings_reads_the_typed_one() -> None:
    lower = f"mnt/office/Proyectos/{folder_name_of(ORGANISATION_NAME.lower())}"
    store = FakeCloudStore()
    # The capitals sort first, so only the preference for the exact spelling reads the other.
    store.make_folder(_ROOT)
    store.write_file(record_path(lower), founding_file(f"{lower}/{SHARED_FOLDER}").content)

    found = _provider(store, _OFFICE).folder_named(_PLACE, ORGANISATION_NAME.lower())

    assert found is not None
    assert found.folder.folder == lower
    assert found.founding is not None


def test_a_founding_file_outside_the_records_folder_names_nobody() -> None:
    store = FakeCloudStore()
    provider = _provider(store, _OFFICE)
    provider.create_folders(_PLACE, ORGANISATION_NAME)
    # Someone copied a signed founding file into the shared folder by hand; the exchange reads
    # only «shared/records», so the file founds nothing (D-582).
    store.write_file(f"{_SHARED}/copied by hand.jsonl", founding_file(_SHARED).content)

    found = provider.folder_named(_PLACE, ORGANISATION_NAME)

    assert found == FolderFound(folder=SharedFolder(folder=_ROOT, shared_by=""), founding=None)


def test_a_place_at_the_root_of_the_store_reads_the_folder_from_the_root() -> None:
    root = folder_name_of(ORGANISATION_NAME)
    store = FakeCloudStore()
    store.write_file(record_path(root), founding_file(f"{root}/{SHARED_FOLDER}").content)

    found = _provider(store).folder_named(StoragePlaceId(""), ORGANISATION_NAME)

    assert found is not None
    assert found.folder.folder == root
    assert found.founding is not None
