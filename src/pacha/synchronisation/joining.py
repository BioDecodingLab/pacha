"""The folder through which a person joins an organisation (UC-44 main.2, E3).

A person joins through the shared folder whose founding record names the organisation and carries
its founder's valid signature (D-268). ``SignUpRequest`` names the organisation alone, while a
forged folder may name the same organisation under a founder's key of its own (UC-44 E12). The
queries of the sign-up screens therefore note here each folder that they showed her. The form
reads the commitment from the folder whose organisation she confirmed, and ``sign_up`` joins
through it.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import OrganisationFound, SharedFolder
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import OrganisationId, StorageAccountId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.ports import SharedFolderReading, StorageProviderPort


@dataclass(frozen=True, slots=True)
class JoinableFolder:
    """A shared folder whose founding record counts, so a person may join through it.

    Attributes:
        folder: The organisation's shared folder.
        storage: The storage that holds the folder.
        shown: What the sign-up screen shows of it: the organisation, its name and the sharer.
        founding_record: The fingerprint of the founding record, which a join code carries and
            which tells the organisation's folder from a forged one (D-772, D-1092).
        founder_key: The public part of the first trusted key that the founding record carries,
            where trust starts (D-954).
    """

    folder: SharedFolder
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
            reading.folder, reading.storage, shown, founding.fingerprint, founding.founder_key
        )


class FoldersToJoin:
    """Finds the folder of an organisation that a person joins, among the folders she can reach.

    The notes stay in memory. A core that restarts between the screen and the sign-up reads the
    storage's shared folders again, and a person on a network drive opens her folder again.
    """

    def __init__(self, storage: StorageProviderPort) -> None:
        """Note no folder yet.

        Args:
            storage: The storage provider, which lists the folders shared with an account.
        """
        self._storage = storage
        self._shown: dict[tuple[StorageAccountId | None, OrganisationId], JoinableFolder] = {}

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
        self._shown[storage_account, joinable.shown.organisation] = joinable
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
            UnknownIdentifierError: When no folder she can reach names the organisation, or when
                two founding records name it and no query showed her which one her code matches.
            CloudStoreError: When the storage did not answer.
        """
        shown = self._shown.get((storage_account, organisation))
        if shown is not None:
            return shown
        shared = (
            [] if storage_account is None else self._storage.folders_shared_with(storage_account)
        )
        naming = _folders_naming(organisation, shared)
        # One organisation may be shared in two folders under one founding record, and either
        # serves her. Two records are two founders, of whom one is forged (UC-44 E12).
        if len({folder.founding_record for folder in naming}) != 1:
            message = (
                f"PACHA joins organisation {organisation} through the one founding record that a"
                f" folder shared with the person holds, and {len(naming)} folders name it"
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
