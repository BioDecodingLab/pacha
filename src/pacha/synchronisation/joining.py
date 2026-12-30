"""The folder through which a person joins an organisation (UC-44 main.2, E3).

A person joins through the shared folder whose founding record names the organisation and carries
its founder's valid signature (D-268). ``SignUpRequest`` names the organisation alone, while a
forged folder may name the same organisation under a founder's key of its own (UC-44 E12). The
queries of the sign-up screens therefore note here each folder that they showed her. The form
reads the commitment from the folder whose organisation she confirmed, and ``sign_up`` joins
through it.

A founding record is a file that anyone who reads the folder can copy. Its signature still checks in
the copy, so the holder of a second folder could receive the records of everyone who joins there.
PACHA therefore joins nobody while two holders show one founding record (``folder_of``).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import OrganisationFound, SharedFolder
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import OrganisationId, StorageAccountId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.ports import (
    ListingOccasion,
    SharedFolderReading,
    StorageProviderPort,
)


@dataclass(frozen=True, slots=True)
class JoinableFolder:
    """A shared folder whose founding record counts, so a person may join through it.

    Attributes:
        folder: The organisation's shared folder.
        held_by: The owner or the drive that holds the folder, as the storage identifies them.
        storage: The storage that holds the folder.
        shown: What the sign-up screen shows of it: the organisation, its name and the sharer.
        founding_record: The fingerprint of the founding record, which a join code carries and
            which tells the organisation's folder from a forged one (D-772, D-1092).
        founder_key: The public part of the first trusted key that the founding record carries,
            where trust starts (D-954).
    """

    folder: SharedFolder
    held_by: str
    storage: StorageKind
    shown: OrganisationFound
    founding_record: Fingerprint
    founder_key: bytes

    @classmethod
    def of(cls, reading: SharedFolderReading) -> Self | None:
        """Read a folder that the storage shares with a person (UC-44 main.2).

        Args:
            reading: The folder, with the reading of its founding record.

        Returns:
            The folder, or None when it holds no founding record, when its founder's signature
            does not check (UC-44 E5), or when its file does not name the organisation, whose
            name the person confirms (D-268).
        """
        founding = reading.founding_record
        if founding is None or not founding.signature_valid or founding.organisation_name is None:
            return None
        shown = OrganisationFound(
            organisation=founding.organisation,
            name=founding.organisation_name,
            shared_by=reading.folder.shared_by,
        )
        return cls(
            folder=reading.folder,
            held_by=reading.held_by,
            storage=reading.storage,
            shown=shown,
            founding_record=founding.fingerprint,
            founder_key=founding.founder_key,
        )


class FoldersToJoin:
    """Finds the folder of an organisation that a person joins, among the folders she can reach.

    One listing of a web storage serves a whole sign-in, since each costs several calls to the
    storage. ``list_again`` asks the storage, and the later steps read its answer (``listed_for``).

    The notes stay in memory. A core that restarts between the screen and the sign-up reads the
    storage's shared folders again, and a person on a network drive opens her folder again.
    """

    def __init__(self, storage: StorageProviderPort) -> None:
        """Note no folder yet.

        Args:
            storage: The storage provider, which lists the folders shared with an account.
        """
        self._storage = storage
        self._listed: dict[StorageAccountId, list[SharedFolderReading]] = {}
        self._shown: dict[tuple[StorageAccountId | None, OrganisationId], list[JoinableFolder]] = {}

    def list_again(self, storage_account: StorageAccountId) -> list[SharedFolderReading]:
        """Ask the storage for the folders shared with a person who signs in.

        Args:
            storage_account: The account that the storage confirmed.

        Returns:
            The folders, each with the reading of its founding record.

        Raises:
            CloudStoreError: When the storage did not answer. The last listing and its notes are
                gone by then, so no step joins her through a folder of an earlier look.
        """
        self._listed.pop(storage_account, None)
        for noted in [key for key in self._shown if key[0] == storage_account]:
            del self._shown[noted]
        listed = self._storage.folders_shared_with(storage_account, ListingOccasion.SIGN_IN)
        self._listed[storage_account] = listed
        return listed

    def listed_for(self, storage_account: StorageAccountId) -> list[SharedFolderReading]:
        """Give the last listing of this sign-in, or ask the storage where none was made.

        Args:
            storage_account: The account that the storage confirmed.

        Returns:
            The folders, each with the reading of its founding record.

        Raises:
            CloudStoreError: When the storage did not answer.
        """
        listed = self._listed.get(storage_account)
        return self.list_again(storage_account) if listed is None else listed

    def show(
        self, storage_account: StorageAccountId | None, reading: SharedFolderReading
    ) -> OrganisationFound | None:
        """Note a folder that a query shows to a person, and give what its screen shows.

        Args:
            storage_account: Her storage account; None where the storage has no accounts.
            reading: The folder that her join code matched, or that she opened on a network
                drive (UC-44 main.2, E3).

        Returns:
            The organisation, its name and who shared the folder; None for a folder through
            which nobody may join.
        """
        joinable = JoinableFolder.of(reading)
        if joinable is None:
            return None
        noted = self._shown.setdefault((storage_account, joinable.shown.organisation), [])
        if storage_account is None:
            # On a network drive she opens one folder at a time, so the last one is her choice.
            noted.clear()
        noted.append(joinable)
        return joinable.shown

    def folder_of(
        self, storage_account: StorageAccountId | None, organisation: OrganisationId
    ) -> JoinableFolder:
        """Give the folder of the organisation that a person confirmed.

        Args:
            storage_account: Her storage account; None where the storage has no accounts, which
                lists no shared folder, so she opens the folder first (UC-44 E3, D-812).
            organisation: The organisation that she joins.

        Returns:
            The folder that a query showed her, or else the one that the storage shares with her
            and whose founding record names the organisation.

        Raises:
            UnknownIdentifierError: When no folder she can reach names the organisation, when two
                founding records name it and no query showed her which one her code matches, or
                when two holders share folders with one founding record.
            CloudStoreError: When the storage did not answer.
        """
        naming = self._shown.get((storage_account, organisation))
        if naming is None:
            shared = [] if storage_account is None else self.listed_for(storage_account)
            naming = _folders_naming(organisation, shared)
        # Two founding records are two founders, of whom one is forged (UC-44 E12). One record
        # under two holders is the organisation's folder and a copy, and nothing in the files
        # tells which is which. One holder's second folder may be a copy too, since a member can
        # write into the organisation's own drive, and PACHA then joins through the first of the
        # listing. That case stays open in row RF-7 of docs/security/threat-model.md.
        if len({(folder.founding_record, folder.held_by) for folder in naming}) != 1:
            message = (
                f"PACHA joins organisation {organisation} through one founding record in the"
                f" folders of one holder, and {len(naming)} folders name it"
            )
            raise UnknownIdentifierError(message)
        return naming[0]


def _folders_naming(
    organisation: OrganisationId, shared: Iterable[SharedFolderReading]
) -> list[JoinableFolder]:
    """List the folders through which a person may join the organisation, in the storage's order."""
    joinable = (JoinableFolder.of(reading) for reading in shared)
    return [
        folder
        for folder in joinable
        if folder is not None and folder.shown.organisation == organisation
    ]
