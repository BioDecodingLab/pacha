"""The folder checks of founding and sign-up: find a folder and read its founding record.

A founder names the organisation, and PACHA looks in the picked place for the folder of that name
before it writes anything there (UC-46 V1, E12). The lookup reads the place through the cloud
store, so it serves a network drive, Google Drive and OneDrive alike (D-263). A folder's founding
record names the organisation only when its file passes the checks of ``founding_check``.

A person who signs up reaches the organisation through its shared folder, inside «PACHA · name» or
alone. ``shared_folder_reading`` opens that folder for every storage (UC-44 main.2, E3).
"""

import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePath
from typing import Final

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StoragePlaceId
from pacha.synchronisation.adapters.network_drives import DrivePlaces, store_path
from pacha.synchronisation.domain import SHARED_FOLDER, DriveFolder, folder_name_of
from pacha.synchronisation.file_parts import FILE_SUFFIX, RECORDS_FOLDER, names_an_upload_day
from pacha.synchronisation.founding_check import founding_in, founding_record_in
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreRefusedError,
    FolderFound,
    FoundingRecordReading,
    SharedFolderReading,
    StoredFileMissingError,
)


def path_in(place: StoragePlaceId, folder: str) -> str:
    """Join a place and a folder's name into a path from the store's root.

    Args:
        place: The place, as ``places_for`` gives it.
        folder: The name of a folder directly inside the place.

    Returns:
        The path in «/» form, such as «mnt/office/Proyectos/PACHA · Bosque».
    """
    return "/".join(part for part in (place.strip("/"), folder) if part)


def folder_in_place(
    store: CloudStore, place: StoragePlaceId, organisation_name: str
) -> FolderFound | None:
    """Find «PACHA · name» in the place and read the founding record of its shared folder.

    A listed name that differs only in capitals or in the encoding of an accent counts as the
    folder, which is then read under the listed name. Only the files of «shared/records» count,
    because the exchange reads no record file elsewhere (D-582). The founding record lies in the
    founder's first record file, which sorts first by its upload time, so a founded folder costs
    one file. A folder without a valid founding record costs every file of its records folder
    (UC-46 E12). No storage reports here who shared the folder, so its sharer stays empty;
    get_folder_check does not read it.

    Args:
        store: The cloud store that holds the place.
        place: The place that the founder picked, as ``places_for`` gives it.
        organisation_name: The organisation's name, which names the folder (D-779).

    Returns:
        The folder, with the organisation and founder of the first founding record whose
        signature checks, or with none (UC-46 V1, E12; D-268); None when no folder has the name.

    Raises:
        CloudStoreError: When the store did not answer or the place does not exist.
    """
    listed = store.list_folders(store_path(place))
    name = _listed_folder(listed, folder_name_of(organisation_name))
    if name is None:
        return None
    root = path_in(place, name)
    files = store.list_files(f"{root}/{SHARED_FOLDER}/{RECORDS_FOLDER}")
    readings = (founding_in(store.read_file(stored.path)) for stored in files)
    founding = next((reading for reading in readings if reading is not None), None)
    return FolderFound(folder=SharedFolder(folder=root, shared_by=""), founding=founding)


ORGANISATION_FOLDER_START: Final = folder_name_of("")
"""How the name of every organisation's folder starts, «PACHA · » (D-779)."""


@dataclass(frozen=True, slots=True)
class ListedFolder:
    """A folder of a storage that may hold an organisation, as a listing gives it.

    Attributes:
        name: The folder's name in the storage: «PACHA · name», or «shared» for a lone folder.
        path: The folder's path from the store's root.
        held_by: The owner or the drive that holds the folder, as the storage identifies them.
        shared_by: The person who shared the folder; empty when the storage names nobody.
    """

    name: str
    path: str
    held_by: str
    shared_by: str

    @property
    def lone(self) -> bool:
        """Whether the storage gives the shared folder without «PACHA · name» around it."""
        return self.name == SHARED_FOLDER

    @property
    def shared_folder(self) -> str:
        """The path of the organisation's shared folder, which holds «records» (D-354, D-582)."""
        return self.path if self.lone else f"{self.path}/{SHARED_FOLDER}"


def may_hold_an_organisation(name: str) -> bool:
    """Tell whether a folder's name is one that PACHA gives to a folder that it shares.

    Args:
        name: The folder's name in the storage.

    Returns:
        True for «shared» and for «PACHA · name», and False for any other name, such as
        «PACHA fotos».
    """
    return name == SHARED_FOLDER or (
        name.startswith(ORGANISATION_FOLDER_START) and name != ORGANISATION_FOLDER_START
    )


def shared_folder_reading(
    store: CloudStore, listed: ListedFolder, storage: StorageKind
) -> SharedFolderReading:
    """Read the founding record of a shared folder that a person may join.

    The founder's first record file lies in the folder of the first upload day, so a founded
    folder costs one day's listing and one file, however many seasons follow it. A record whose
    signature checks wins over one that fails, so a forged file added to a valid folder never
    hides the organisation (UC-44 E5).

    Args:
        store: The cloud store that holds the folder.
        listed: The folder, as the listing gives it.
        storage: The storage that holds it: the one that the person signed in to, or a network
            drive.

    Returns:
        The folder with the reading of its founding record, or with none (UC-44 E12).

    Raises:
        CloudStoreError: When the store did not answer.
    """
    folder = listed.shared_folder
    found: FoundingRecordReading | None = None
    for content in _record_files_by_day(store, f"{folder}/{RECORDS_FOLDER}"):
        reading = founding_record_in(content)
        if reading is not None and reading.signature_valid:
            found = reading
            break
        found = found or reading
    return SharedFolderReading(
        folder=SharedFolder(folder=folder, shared_by=listed.shared_by),
        name=listed.name,
        held_by=listed.held_by,
        storage=storage,
        founding_record=found,
    )


def _record_files_by_day(store: CloudStore, records: str) -> Iterator[bytes]:
    """Yield the record files of a folder from the earliest upload day, as the caller asks.

    The name of a day's folder starts with the year, so the order of the names is that of the
    days (D-582). A folder without «records» yields nothing.

    A stranger may share a folder «shared» with other files in «records», and PACHA looks at every
    start. The function therefore opens only the folders of upload days, and in them only the files
    whose names end as a record file's does.
    """
    try:
        days = store.list_folders(records)
    except StoredFileMissingError:
        return
    for day in sorted(filter(names_an_upload_day, days)):
        for stored in store.list_files(f"{records}/{day}"):
            if stored.path.endswith(FILE_SUFFIX):
                yield store.read_file(stored.path)


def drive_folder_reading(
    store: CloudStore,
    network: DrivePlaces,
    drive_folder: DriveFolder,
    system_path: type[PurePath] = PurePath,
) -> SharedFolderReading | None:
    r"""Open the organisation's folder on a network drive and read its founding record.

    The person opens the folder «PACHA · name» herself, and the computer reaches it with the
    office's network account, so PACHA's own user name and password reach no call (D-812). She
    names it in her system's form, such as «z:\Proyectos\PACHA · X» on Windows, and the store
    reads it in «/» form under its drive as the system lists it, as «Z:/Proyectos/PACHA · X».

    Args:
        store: The cloud store, which reads a drive's folder at its path in «/» form.
        network: The network drives of this computer.
        drive_folder: The folder that she opened.
        system_path: The pure path class of the system that names the folder, such as
            PureWindowsPath; this computer's by default.

    Returns:
        The organisation's shared folder with its founding record, its sharer empty since a drive
        without accounts names nobody; None when no network drive of this computer holds the
        folder, or the folder holds no shared folder.

    Raises:
        CloudStoreError: When the drive did not answer.
    """
    root = network.folder_opened(system_path(drive_folder.path))
    if root is None:
        return None
    try:
        inside = store.list_folders(root)
    except (StoredFileMissingError, CloudStoreRefusedError):
        # A drive that denies her the folder shows her no shared folder inside it either.
        return None
    if SHARED_FOLDER not in inside:
        return None
    # A drive without accounts names no owner, and she opened this one folder herself.
    opened = ListedFolder(name=root.rpartition("/")[2], path=root, held_by="", shared_by="")
    return shared_folder_reading(store, opened, StorageKind.NETWORK_DRIVE)


def _listed_folder(listed: Sequence[str], wanted: str) -> str | None:
    """Find a folder's name among a place's folders, as a storage that ignores capitals does.

    An SMB share, OneDrive and the disks of Windows and macOS hold «PACHA · Bosque» and
    «PACHA · bosque» as one folder. An exact match would find no folder there, and the founding
    would write into the other organisation's folder (UC-46 V1, E12). On a storage that tells
    capitals apart, the same rule costs the founder only another name, and every computer gives
    the same answer. The exact spelling wins when the place holds it.

    Args:
        listed: The names of the folders directly inside the place.
        wanted: The folder's name as PACHA writes it, «PACHA · name» (D-779).

    Returns:
        The name as the listing gives it, under which every storage reads the folder; None when
        no folder matches.
    """
    if wanted in listed:
        return wanted
    key = _caseless(wanted)
    return next((name for name in listed if _caseless(name) == key), None)


def _caseless(name: str) -> str:
    """Give the form of a folder's name in which capitals and the encodings of an accent agree.

    The name is decomposed first, so «ó» typed as one character equals the «o» and combining
    accent that a Mac may list, and then case-folded, as Unicode's caseless match does.
    """
    return unicodedata.normalize("NFD", name).casefold()
