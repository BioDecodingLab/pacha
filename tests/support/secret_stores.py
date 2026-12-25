"""Fakes of the operating system's secure store, one for each protocol that uses it.

Synchronisation and membership keeps each computer key in the secure store (D-885), and the
Field register keeps the register's client secret there. A test plugs in these fakes, which
keep everything in memory and live for one test only (C12 of D-1066, D-1119).
"""

from dataclasses import dataclass, field

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.field_register.ports import SecretStore as ClientSecretStore
from pacha.shared_kernel.identifiers import ClientId, ComputerKeyId, StorageAccountId
from pacha.shared_kernel.own_lock import DataFolderId, FileKey
from pacha.shared_kernel.record_files import Ed25519Signer, RecordSigner
from pacha.synchronisation.domain import ComputerKey, SpareKey
from pacha.synchronisation.ports import SecretStore as ComputerKeySecretStore
from pacha.synchronisation.ports import SigningKeyMissingError


@dataclass
class FakeComputerKeyStore(ComputerKeySecretStore):
    """Keeps the computer keys and the recovery codes shown, in memory.

    Attributes:
        keys: Each stored key under its fingerprint.
        recovery_codes_shown: The spare keys whose recovery code the store showed, in order.
        private_keys: Each kept private key under the fingerprint of its public part.
        recovery_codes: The recovery code of each spare key whose code the person has not read,
            under the spare key's fingerprint.
        client_secrets: The secret of each storage client, under the client's identifier.
        account_of_login: The storage account that PACHA uses under this login; None before the
            first organisation. ``keep_login_account`` sets it, as the adapter does.
        folder_keys: The key of each data folder's files. A test removes one to lose it (D-880).
    """

    keys: dict[ComputerKeyId, ComputerKey] = field(default_factory=dict)
    recovery_codes_shown: list[SpareKey] = field(default_factory=list)
    private_keys: dict[ComputerKeyId, Ed25519PrivateKey] = field(default_factory=dict)
    recovery_codes: dict[ComputerKeyId, str] = field(default_factory=dict)
    client_secrets: dict[ClientId, str] = field(default_factory=dict)
    account_of_login: StorageAccountId | None = None
    folder_keys: dict[DataFolderId, FileKey] = field(default_factory=dict)

    def store_key(self, key: ComputerKey) -> None:
        """Keep a key under its fingerprint, with its private part, as the adapter does.

        Args:
            key: The computer key to keep.
        """
        self.keys[key.computer_key] = key
        self.private_keys[key.computer_key] = key.private

    def show_recovery_code(self, spare: SpareKey) -> None:
        """Note that the store showed a spare key's recovery code, and keep the code.

        Args:
            spare: The spare key whose code the person reads.
        """
        self.recovery_codes_shown.append(spare)
        self.recovery_codes[spare.fingerprint] = spare.recovery_code

    def take_recovery_code(self, spare_key: ComputerKeyId) -> str | None:
        """Give the recovery code once, and forget it.

        Args:
            spare_key: The spare key's fingerprint.

        Returns:
            The code, or None when none is kept.
        """
        return self.recovery_codes.pop(spare_key, None)

    def keep_private_key(self, private: Ed25519PrivateKey) -> ComputerKeyId:
        """Keep a private key under the fingerprint of its public part.

        Args:
            private: The key's private part.

        Returns:
            The key's full fingerprint.
        """
        key = Ed25519Signer(private).key
        self.private_keys[key] = private
        return key

    def keep_client_secret(self, client: ClientId, secret: str) -> None:
        """Keep a client's secret, replacing an earlier one.

        Args:
            client: The client's identifier.
            secret: The client's secret.
        """
        self.client_secrets[client] = secret

    def client_secret_of(self, client: ClientId) -> str | None:
        """Give the secret kept for a client.

        Args:
            client: The client's identifier.

        Returns:
            The secret, or None when none is kept.
        """
        return self.client_secrets.get(client)

    def login_account(self) -> StorageAccountId | None:
        """Give the storage account that this login already uses, as the test arranged it.

        Returns:
            The account, or None.
        """
        return self.account_of_login

    def keep_login_account(self, account: StorageAccountId) -> None:
        """Keep the storage account of this login, replacing an earlier one.

        Args:
            account: The account that the founder signed in with.
        """
        self.account_of_login = account

    def signer_of(self, key: ComputerKeyId) -> RecordSigner:
        """Give a signer with the private key kept under a fingerprint.

        Args:
            key: The key's full fingerprint.

        Returns:
            A signer with the key's private part.

        Raises:
            SigningKeyMissingError: When no key is kept under the fingerprint.
        """
        private = self.private_keys.get(key)
        if private is None:
            message = f"the fake store keeps no key {key}"
            raise SigningKeyMissingError(message)
        return Ed25519Signer(private)

    def keep_folder_key(self, folder: DataFolderId, key: FileKey) -> None:
        """Keep the key that locks the files of a data folder.

        Args:
            folder: The data folder.
            key: The folder's key.
        """
        self.folder_keys[folder] = key

    def folder_key_of(self, folder: DataFolderId) -> FileKey | None:
        """Give the key that locks the files of a data folder.

        Args:
            folder: The data folder.

        Returns:
            The key, or None when none is kept.
        """
        return self.folder_keys.get(folder)

    def forget_private_key(self, key: ComputerKeyId) -> None:
        """Remove the private key kept under a fingerprint, if any.

        Args:
            key: The key's full fingerprint.
        """
        self.private_keys.pop(key, None)


@dataclass
class FakeClientSecretStore(ClientSecretStore):
    """Keeps the field register's one client identifier and secret, in memory.

    Attributes:
        client: The client identifier and secret, or None when the store holds none.
    """

    client: tuple[str, str] | None = None

    def keep_secret(self, client_id: str, client_secret: str) -> None:
        """Keep a client identifier and secret, as the secure store keeps the last one given.

        Args:
            client_id: The identifier of the register's client.
            client_secret: The secret of that client.
        """
        self.client = (client_id, client_secret)

    def replace_secret(self, client_id: str, client_secret: str) -> None:
        """Replace the client identifier and secret.

        Args:
            client_id: The new identifier of the register's client.
            client_secret: The new secret of that client.
        """
        self.client = (client_id, client_secret)

    def remove_secret(self) -> None:
        """Forget the client identifier and secret; an empty store stays empty."""
        self.client = None
