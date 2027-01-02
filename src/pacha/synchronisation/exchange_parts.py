"""What the steps of an exchange read from the rest of the module, and who this computer is.

The exchange never reads another part's tables. It asks the folders, the signing keys and the
signer through the protocols below, which the module's own rows serve in PACHA and which a test
serves with a set answer (C12 of D-1066).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.record_files import RecordSigner
from pacha.synchronisation.ports import FileCopy, FolderAccess


@dataclass(frozen=True, slots=True)
class ThisComputer:
    """Who this computer is in the exchange.

    Attributes:
        organisation: The organisation whose folders the computer exchanges.
        key: The computer's key, by its full fingerprint.
    """

    organisation: OrganisationId
    key: ComputerKeyId


class FolderPlan(Protocol):
    """Names the folders that this computer writes and the folders that it may read (D-354)."""

    def written(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer sends.

        Returns:
            The folders, each by its name inside «PACHA · name», which every computer shares
            (D-581).
        """

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer receives.

        Returns:
            The folders this computer may read, the shared folder first, since every member reads
            it (D-354); none on a computer of no organisation.
        """


class SigningKeys(Protocol):
    """Gives the public key of a computer's key, which the members' records register."""

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the 32 bytes of the public key behind a key's fingerprint.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The public key, or None while no registration of the key has arrived. A file of an
            unknown key waits until the registration reaches this computer (UC-10 V6).
        """


class SignerSource(Protocol):
    """Gives the signer of this computer's key from the operating system's secure store."""

    def signer_of(self, key: ComputerKeyId) -> RecordSigner:
        """Give a signer that holds the private key kept under a fingerprint.

        Args:
            key: This computer's key.

        Returns:
            The signer.
        """


class FolderSharing(Protocol):
    """What a coordinator's computer asks of the storage beside its files.

    The access check calls the first four methods, which read and change who can open a folder
    (UC-10 E10, D-595). The check of the new computer keys calls ``account_that_wrote``, and so
    does the notice of a refused key. For a person who signed up unrecorded, the key check also
    calls ``accesses_of``, to find her account, and ``write_contact_file`` (UC-44 E2.3, D-954).
    Nothing calls ``share_folder`` and ``add_drive_member`` yet: task S-SHARE-GRANT (#1152)
    brings the calls (UC-36 main-create.2). ``StorageProviderPort`` has the same methods, so the
    storage adapter serves this protocol too.
    """

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Read who can open a folder, and change nothing.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove one access to a folder; False when the storage keeps it, such as an owner's.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Remove an account from the members of the folder's shared drive; False when it stays.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def lock_sharing(self, folder: str) -> bool:
        """Turn off «editors can share» on a folder; False when no such setting was on.

        Raises:
            CloudStoreError: When the storage did not answer, or keeps the setting on.
        """

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Let an account add and change files in a folder; False where PACHA shares nothing.

        Raises:
            CloudStoreRefusedError: When the storage refuses to share the folder.
            CloudStoreError: When the storage did not answer.
        """

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Make an account a manager of a folder's shared drive; False when none holds it.

        Raises:
            CloudStoreRefusedError: When the storage refuses.
            CloudStoreError: When the storage did not answer.
        """

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Give the account that wrote the bytes of a file, or None when the storage names none.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Write a person's contact into her file in the coordinators' folder (D-933).

        Raises:
            CloudStoreError: When the storage did not keep the file.
        """
