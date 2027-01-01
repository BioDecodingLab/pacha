"""Media's cloud store and backup places in the running core, which follow the sign-in at each call.

Media copies, checks and fetches its files in the organisation's cloud store, and copies them to
the backup places, through rclone (D-263, D-1050). Both adapters, ``RcloneCloudStore`` and
``RcloneBackupDestination``, need rclone's names of the organisation's folders. Those folders
exist only once this computer has founded or joined an organisation in a storage that it reaches,
and a person signs in and founds while the core runs (UC-46 main.1, UC-44 main.1). Each call
therefore asks again, and hands over the folder's name in «PACHA · name», as the exchange does
(``NamedFolderStore``).

Before a sign-in, each call raises ``StoreOutOfReachError``, which the local API answers with
503, so an act writes nothing outside PACHA's files (D-591). ``get_medium`` alone answers, and says
that the medium does not open, because the screen marks such a photo (UC-02 E1.1). Media reaches
only the folders that this computer may read, so a call that names another folder raises the same
error (D-354). Each computer keeps the locations of the backup places that it reaches in a file of
its own in the data folder (UC-15 V2.1).
"""

from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final, Protocol

from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.backup_destination import RcloneBackupDestination, RemoteControl
from pacha.media.card_files import CardFile
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.media.ports import BackupDestination, CloudStore
from pacha.media.store_paths import MediumPaths
from pacha.media.store_ports import StoreListing
from pacha.shared_kernel.enumerations import BackupPlaceProblemReason, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import ORGANISATION_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from pacha.synchronisation.ports import CloudStoreError

BACKUP_PLACES_FILE: Final = "backup_places.json"
"""The file of the data folder that keeps the location of each backup place this computer reaches.

The model gives a place no location, since a disk path or an account names a place only on the
computers that reach it (UC-15 V2.1)."""


class RcloneNames(Protocol):
    """Gives the running rclone and its own name of each folder of the organisation."""

    def rclone_name(self, path: str) -> tuple[RemoteControl, str]:
        """Give the running rclone and rclone's own name of a folder of the organisation.

        Args:
            path: The folder's name in «PACHA · name», such as «shared»; empty for that folder,
                in whose place a computer that reaches lone folders gives the shared one.

        Returns:
            The control of the rclone that runs with the core, and rclone's name of the path.

        Raises:
            CloudStoreError: When PACHA has no rclone, this computer has founded or joined no
                organisation, or no signed-in storage holds the path.
        """


class StoreOutOfReachError(CloudStoreError, ConnectionError):
    """The store of the sign-in, or the folder that a call names, lies out of this computer's reach.

    The error is a CloudStoreError, so the local API answers 503. It is also a ConnectionError,
    which Media's own code catches as a store that does not answer, since Media may not import
    Synchronisation's errors (C14 of D-1066): a download of an assignment's media then waits for
    the next run, as it does offline (UC-01 E9).
    """


@dataclass(frozen=True, slots=True)
class _Reached:
    """What rclone needs to reach the organisation's folders on this call.

    Attributes:
        control: The control of the rclone that runs with the core.
        organisation: rclone's name of the folder «PACHA · name» (D-779), or of the shared folder
            on a computer that reaches the organisation through lone folders.
        folders: rclone's name of each folder of the organisation that this computer may read.
    """

    control: RemoteControl
    organisation: str
    folders: Mapping[FolderKind, str]


def _reached(names: RcloneNames | None, folders: FolderPlan) -> _Reached:
    """Ask the store of the sign-in for rclone's names of the organisation's folders.

    Raises:
        StoreOutOfReachError: When PACHA has no rclone, this computer has founded or joined no
            organisation, or no signed-in storage holds the organisation's folder.
    """
    if names is None:
        message = "PACHA runs no rclone with this core, so Media reaches no cloud store"
        raise StoreOutOfReachError(message)
    readable = {folder.folder for folder in folders.readable()}
    if SHARED_FOLDER not in readable:
        message = "this computer has founded or joined no organisation, so Media reaches no store"
        raise StoreOutOfReachError(message)
    inside = {k: f.folder for k, f in ORGANISATION_FOLDERS.items() if f.folder in readable}
    try:
        control, organisation = names.rclone_name(ORGANISATION_FOLDER)
        named = {kind: names.rclone_name(folder)[1] for kind, folder in inside.items()}
    except CloudStoreError as error:
        raise StoreOutOfReachError(str(error)) from error
    return _Reached(control, organisation, MappingProxyType(named))


@contextmanager
def _answering_503() -> Iterator[None]:
    """Raise a store's silence as an error that the local API answers with 503.

    Media's adapter raises a plain ``ConnectionError``, which the local API does not know, so a
    preview of the space to free would answer 500 (UC-41 E7).
    """
    try:
        yield
    except ConnectionError as error:
        raise StoreOutOfReachError(str(error)) from error


class SignedInMediaCloud:
    """Serves Media's CloudStore through ``RcloneCloudStore`` over the folders of the sign-in.

    The shared folder holds the files that every member reads, and the coordinators' folder the
    originals with GPS, which only coordinators read (D-354, D-881). The adapter therefore gets
    the folders that this computer may read, as the exchange lists them: the shared folder, and
    the coordinators' folder for a coordinator (``role_folders.RoleFolders``).
    """

    def __init__(self, names: RcloneNames | None, folders: FolderPlan, paths: MediumPaths) -> None:
        """Keep where each call reads the sign-in, and the path of each card's file.

        Args:
            names: rclone's name of each path of the store of the sign-in, or None when PACHA has
                no rclone.
            folders: The folders that this computer exchanges, which follow its founding.
            paths: Gives the path that the import of each card's medium recorded, where the
                upload put the file (D-227).
        """
        self._names = names
        self._folders = folders
        self._paths = paths

    def copy_file(
        self, file: CardFile, card_folder: str, path: PurePosixPath, folder: FolderKind
    ) -> bool:
        """Copy a card file into a folder of the cloud store, then check the copy.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            path: The path that the medium's record carries, under the media folder.
            folder: The folder that takes the copy.

        Returns:
            True when the copy has the file's fingerprint (D-584).

        Raises:
            StoreOutOfReachError: Before a sign-in, or for a folder that this computer may not read.
        """
        return self._store(folder).copy_file(file, card_folder, path, folder)

    def free_space(self) -> int:
        """Give the bytes free in the shared folder's account.

        Returns:
            The free bytes that the provider reports.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._store().free_space()

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Write a medium's file into a folder of the cloud store, then check it there.

        Args:
            medium: The medium.
            content: The file's bytes.
            folder: The folder that takes the file.

        Returns:
            True when the file in the cloud store has the content's SHA-256 (D-584).

        Raises:
            StoreOutOfReachError: Before a sign-in, or for a folder that this computer may not read.
        """
        return self._store(folder).restore_file(medium, content, folder)

    def hash_of(self, medium: MediaId, folder: FolderKind) -> str:
        """Give the SHA-256 of a medium's file in a folder of the cloud store.

        Args:
            medium: The medium.
            folder: The folder that holds the file.

        Returns:
            The SHA-256 in lower-case hexadecimal.

        Raises:
            StoreOutOfReachError: Before a sign-in, for a folder that this computer may not read,
                or when the store does not answer.
        """
        store = self._store(folder)
        with _answering_503():
            return store.hash_of(medium, folder)

    def reachable(self) -> bool:
        """Tell whether the shared folder lists.

        Returns:
            True when the cloud store answers.

        Raises:
            StoreOutOfReachError: Before a sign-in, since no store exists to answer.
        """
        return self._store().reachable()

    def fetch(self, medium: MediaId) -> bytes:
        """Download a medium's file from the first folder that holds it.

        Args:
            medium: The medium.

        Returns:
            The file's bytes.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._store().fetch(medium)

    def fetch_from(self, medium: MediaId, folder: FolderKind) -> bytes:
        """Download a medium's file from one folder.

        Args:
            medium: The medium.
            folder: The folder that holds the file.

        Returns:
            The file's bytes.

        Raises:
            StoreOutOfReachError: Before a sign-in, for a folder that this computer may not read,
                or when the store does not answer.
        """
        store = self._store(folder)
        with _answering_503():
            return store.fetch_from(medium, folder)

    def listing_now(self) -> StoreListing:
        """Fix the folders that this computer reaches now, and give the listing over them.

        The reach reads Synchronisation's file, which only the core's thread may use, so call
        this on that thread. The listing it gives calls rclone alone and may run on a thread
        apart, where the check lists a store of 390,000 files (SC1 in docs/design/media.md). A
        folder that this computer may not read raises ``PermissionError`` in the listing, so
        the check skips it (D-354).

        Returns:
            The listing and the deletion of files over the folders of this call.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        reached = _reached(self._names, self._folders)
        return MEDIA_ADAPTERS.store_listing(reached.control, reached.folders, self._paths)

    def cloud_for(self, media: Collection[MediaId]) -> CloudStore:
        """Fix the folders that this computer reaches now, and give the store over them.

        The folders lie in Synchronisation's file and the paths of a card's files in Media's,
        which only the core's thread may use, so call this on that thread. The store it gives
        calls rclone alone and may run on a thread apart, where a batch's photos download (MS4
        in docs/design/media.md).

        Args:
            media: The media that the caller fetches or sends.

        Returns:
            The cloud store over the folders of this call, with the path of each of the media.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        reached = _reached(self._names, self._folders)
        paths = {medium: self._paths(medium) for medium in media}
        return MEDIA_ADAPTERS.cloud_store(reached.control, reached.folders, paths.get)

    def _store(self, folder: FolderKind = FolderKind.SHARED_FOLDER) -> CloudStore:
        """Make the adapter over the folders of this call, once it reaches the folder named.

        Raises:
            StoreOutOfReachError: Before a sign-in, or for a folder that this computer may not
                read, as a member's computer may not read the coordinators' folder (D-354).
        """
        reached = _reached(self._names, self._folders)
        if folder not in reached.folders:
            message = f"this computer may not read the organisation's {folder}"
            raise StoreOutOfReachError(message)
        return MEDIA_ADAPTERS.cloud_store(reached.control, reached.folders, self._paths)


class SignedInBackupPlaces:
    """Serves Media's BackupDestination through ``RcloneBackupDestination`` after a sign-in.

    The destination refuses a place on the local store's disk or in the cloud store's account
    (UC-15 E4), so it receives the local store's folder and rclone's name of «PACHA · name», or
    of the shared folder where the storage shares that one alone.
    """

    def __init__(self, names: RcloneNames | None, folders: FolderPlan, data: Path) -> None:
        """Keep where each call reads the sign-in, and the data folder.

        Args:
            names: rclone's name of each path of the store of the sign-in, or None when PACHA has
                no rclone.
            folders: The folders that this computer exchanges, which follow its founding.
            data: PACHA's data folder, which holds the local store and the file of locations.
        """
        self._names = names
        self._folders = folders
        self._data = data

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Keep where a new place lies, and create its folder there when it lacks one.

        Args:
            place: The new place.
            location: rclone's name of the place's folder.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        self._destination().keep_location(place, location)

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Give the password in rclone's obscured form, which rclone's crypt layer reads.

        Args:
            backup_password: The password in clear text.

        Returns:
            The obscured form.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().keep_password(backup_password)

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Give the bytes free at a place, or at a location not yet recorded.

        Args:
            place: The place, or a location as rclone names it.

        Returns:
            The free bytes that the provider reports.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().free_space(place)

    def copy_and_check(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        content: bytes,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Write a medium's file to a place, then check the copy there.

        Args:
            place: The place.
            medium: The medium, whose identifier names the copy.
            content: The file's bytes.
            locked: The coordinators' password for an original that carries GPS, or None.

        Returns:
            True when the copy equals the content.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().copy_and_check(place, medium, content, locked)

    def check_copy(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        fingerprint: Fingerprint,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Check a copy already on a place against its medium's fingerprint (UC-15 V1.3).

        Args:
            place: The place.
            medium: The medium.
            fingerprint: The SHA-256 that the import recorded.
            locked: The coordinators' password when the copy lies in their part, or None.

        Returns:
            True when the place holds the copy, rclone reads it and it matches.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().check_copy(place, medium, fingerprint, locked)

    def lock_coordinators_part(self, place: BackupPlaceId, password: ProtectedPassword) -> None:
        """Create the place's coordinators' part, which rclone's crypt layer locks.

        Args:
            place: The place.
            password: The password that locks this run.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        self._destination().lock_coordinators_part(place, password)

    def remove_listed_files(
        self,
        place: BackupPlaceId,
        media: set[MediaId],
        passwords: Sequence[ProtectedPassword],
    ) -> None:
        """Remove the copies of erased files from both parts of a place (D-956).

        Args:
            place: The place.
            media: The erased media.
            passwords: The passwords that may lock the coordinators' part.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        self._destination().remove_listed_files(place, media, passwords)

    def restore_record_files(
        self, place: BackupPlaceId | None, backup_password: str | None
    ) -> None:
        """Restore the record files of a backup (UC-15 V5).

        Args:
            place: The place, or None.
            backup_password: The coordinators' backup password, or None.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        self._destination().restore_record_files(place, backup_password)

    def connected(self, place: BackupPlaceId) -> bool:
        """Tell whether this computer reaches a place now (UC-15 E1.1).

        Args:
            place: The place.

        Returns:
            True when the place's folder lists.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().connected(place)

    def problem(self, location: str) -> BackupPlaceProblemReason | None:
        """Tell why a location cannot hold the organisation's backup, if it cannot.

        Args:
            location: A disk folder or a cloud account as rclone names it.

        Returns:
            The reason, or None when the location is a recorded place.

        Raises:
            StoreOutOfReachError: Before a sign-in, since the cloud store's account is unknown.
        """
        return self._destination().problem(location)

    def opens_coordinators_part(self, place: BackupPlaceId, backup_password: str) -> bool:
        """Tell whether a password opens a backup's coordinators' part.

        Args:
            place: The place.
            backup_password: The password to try.

        Returns:
            True when the password opens the part.

        Raises:
            StoreOutOfReachError: Before a sign-in.
            ConnectionError: When this computer does not reach the place.
        """
        return self._destination().opens_coordinators_part(place, backup_password)

    def read_file(
        self, place: BackupPlaceId, medium: MediaId, locked: ProtectedPassword | None
    ) -> bytes:
        """Read a medium's copy from the plain part of a place, or from its locked part.

        Args:
            place: The place.
            medium: The medium.
            locked: A password that may open the coordinators' part; None for the plain part.

        Returns:
            The copy's bytes.

        Raises:
            StoreOutOfReachError: Before a sign-in.
        """
        return self._destination().read_file(place, medium, locked)

    def _destination(self) -> BackupDestination:
        reached = _reached(self._names, self._folders)
        return RcloneBackupDestination(
            reached.control,
            self._data / BACKUP_PLACES_FILE,
            local_store=self._data / MEDIA_STORE_FOLDER,
            cloud_store=reached.organisation,
        )
