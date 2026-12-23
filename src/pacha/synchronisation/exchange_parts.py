"""What the steps of an exchange read from the rest of the module, and who this computer is.

The exchange never reads another part's tables. It asks the folders, the signing keys and the
signer through the protocols below, which the module's own rows serve in PACHA and which a test
serves with a set answer (C12 of D-1066).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId
from pacha.shared_kernel.record_files import RecordSigner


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
            The folders, each by the text that the storage gives it.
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
