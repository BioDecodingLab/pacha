"""The adapter that keeps each computer key in the operating system's secure store (D-885).

The store also holds the key of each data folder, which locks PACHA's files on this computer
(D-880).

keyring reaches the secure store of each system: the Credential Manager on Windows, the
Keychain on macOS and the Secret Service on Linux (D-1050). A computer makes one key for each
organisation, so the store keeps each private key under its own fingerprint (D-885).
"""

from typing import Final

import keyring
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError, PasswordDeleteError

from pacha.shared_kernel.identifiers import ClientId, ComputerKeyId, StorageAccountId
from pacha.shared_kernel.own_lock import DataFolderId, FileKey
from pacha.shared_kernel.record_files import Ed25519Signer, RecordSigner, computer_key_of
from pacha.synchronisation.domain import ComputerKey, SpareKey
from pacha.synchronisation.ports import SecretStore, SecretStoreError, SigningKeyMissingError

SERVICE: Final = "PACHA"
"""The name under which the secure store lists PACHA's keys."""

_CLIENT_SECRET: Final = "client-secret:"  # noqa: S105  # A key prefix for the secure store, no secret.
_LOGIN_ACCOUNT: Final = "login-storage-account"
_FOLDER_KEY: Final = "data-folder-key:"
# A fingerprint is 64 hexadecimal characters, and a client identifier is a provider's text, so a
# prefix keeps the entries of the four kinds apart in the one list that the store keeps.


class KeyringSecretStore(SecretStore):
    """Keeps each computer's private key in the secure store, through keyring (D-885, D-1050).

    The store holds the 32 raw bytes of each Ed25519 private key, in hexadecimal, under the
    key's full fingerprint, and hands the key on only inside a signer (D-581).
    """

    def __init__(self, backend: KeyringBackend | None = None) -> None:
        """Choose the secure store.

        Args:
            backend: The keyring backend to use; the system's own by default. A test passes an
                in-memory backend, so no test writes into the computer's secure store.
        """
        self._backend = backend or keyring.get_keyring()
        self._recovery_codes: dict[ComputerKeyId, str] = {}

    def store_key(self, key: ComputerKey) -> None:
        """Keep a new computer key's private part, which the key object holds until now.

        Args:
            key: A key that ``ComputerKey.create`` made, with its private part.

        Raises:
            SecretStoreError: When the secure store refuses to keep the key, or keeps it under
                another fingerprint than the key's own.
            ValueError: When the key holds no private part, as one read from PACHA's file.
        """
        kept = self.keep_private_key(key.private)
        if kept != key.computer_key:
            # The fingerprint comes from the public part, so a mismatch means a damaged key
            # object, and a signer made from it would name the wrong key in every file.
            message = f"the key {key.computer_key} was kept under the fingerprint {kept}"
            raise SecretStoreError(message)

    def show_recovery_code(self, spare: SpareKey) -> None:
        """Keep the spare key's recovery code in memory until the founder has read it once.

        The code never reaches the disk or the secure store: it exists on the founder's paper,
        and nowhere else once she has read it (D-1004).

        Args:
            spare: A spare key that ``SpareKey.create`` made, with its private part.

        Raises:
            ValueError: When the spare key holds no private part.
        """
        self._recovery_codes[spare.fingerprint] = spare.recovery_code

    def take_recovery_code(self, spare_key: ComputerKeyId) -> str | None:
        """Give the recovery code that ``show_recovery_code`` kept, once, and forget it.

        Args:
            spare_key: The spare key's fingerprint.

        Returns:
            The code, or None when none is kept.
        """
        return self._recovery_codes.pop(spare_key, None)

    def keep_private_key(self, private: Ed25519PrivateKey) -> ComputerKeyId:
        """Keep a computer key's private part, under the fingerprint of its public part.

        Args:
            private: The key's private part.

        Returns:
            The key's full fingerprint.

        Raises:
            SecretStoreError: When the secure store refuses to keep the key.
        """
        key = computer_key_of(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        secret = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex()
        try:
            self._backend.set_password(SERVICE, key, secret)
        except KeyringError as error:
            message = f"the secure store refused to keep key {key}: {error}"
            raise SecretStoreError(message) from error
        return key

    def signer_of(self, key: ComputerKeyId) -> RecordSigner:
        """Give a signer that holds the private key kept under a fingerprint.

        Args:
            key: The key's full fingerprint.

        Returns:
            A signer with the key's private part.

        Raises:
            SigningKeyMissingError: When the store keeps no key under the fingerprint.
            SecretStoreError: When the store refuses to give the key, or gives one that does
                not match its fingerprint.
        """
        try:
            secret = self._backend.get_password(SERVICE, key)
        except KeyringError as error:
            message = f"the secure store refused to give key {key}: {error}"
            raise SecretStoreError(message) from error
        if secret is None:
            message = f"the secure store keeps no key {key}"
            raise SigningKeyMissingError(message)
        try:
            signer = Ed25519Signer(Ed25519PrivateKey.from_private_bytes(bytes.fromhex(secret)))
        except ValueError as error:
            message = f"the secure store holds damaged bytes under key {key}"
            raise SecretStoreError(message) from error
        if signer.key != key:
            # A key kept under another fingerprint would sign files that name the wrong key.
            message = f"the secure store holds key {signer.key} under fingerprint {key}"
            raise SecretStoreError(message)
        return signer

    def forget_private_key(self, key: ComputerKeyId) -> None:
        """Remove the private key kept under a fingerprint; a key the store lacks stays absent.

        Args:
            key: The key's full fingerprint.

        Raises:
            SecretStoreError: When the secure store refuses to remove the key, or to tell
                whether it still keeps the key after a removal it reports as failed.
        """
        try:
            self._backend.delete_password(SERVICE, key)
        except PasswordDeleteError as error:
            # keyring reports a missing key this way, and a missing key is already forgotten.
            # macOS's backend reports every refusal of the Keychain the same way, so only a
            # key that the store no longer gives counts as forgotten (D-885).
            if self._holds(key):
                message = f"the secure store refused to remove key {key}: {error}"
                raise SecretStoreError(message) from error
        except KeyringError as error:
            message = f"the secure store refused to remove key {key}: {error}"
            raise SecretStoreError(message) from error

    def keep_client_secret(self, client: ClientId, secret: str) -> None:
        """Keep the secret of the organisation's client, under the client's identifier.

        Args:
            client: The client's identifier at the storage provider.
            secret: The client's secret; a second call replaces it.

        Raises:
            SecretStoreError: When the secure store refuses to keep the secret.
        """
        try:
            self._backend.set_password(SERVICE, f"{_CLIENT_SECRET}{client}", secret)
        except KeyringError as error:
            message = f"the secure store refused to keep the secret of client {client}: {error}"
            raise SecretStoreError(message) from error

    def client_secret_of(self, client: ClientId) -> str | None:
        """Give the secret kept for a client.

        Args:
            client: The client's identifier at the storage provider.

        Returns:
            The secret, or None when this computer keeps none.

        Raises:
            SecretStoreError: When the secure store refuses to give the secret.
        """
        try:
            return self._backend.get_password(SERVICE, f"{_CLIENT_SECRET}{client}")
        except KeyringError as error:
            message = f"the secure store refused to give the secret of client {client}: {error}"
            raise SecretStoreError(message) from error

    def login_account(self) -> StorageAccountId | None:
        """Give the storage account that PACHA already uses under this computer login.

        Returns:
            The account, or None when no organisation was founded or joined under this login.

        Raises:
            SecretStoreError: When the secure store refuses to give the account.
        """
        try:
            account = self._backend.get_password(SERVICE, _LOGIN_ACCOUNT)
        except KeyringError as error:
            message = f"the secure store refused to give the login's storage account: {error}"
            raise SecretStoreError(message) from error
        return None if account is None else StorageAccountId(account)

    def keep_login_account(self, account: StorageAccountId) -> None:
        """Keep the storage account that this computer login uses.

        Args:
            account: The account that the founder of the first organisation signed in with; a
                second call replaces it.

        Raises:
            SecretStoreError: When the secure store refuses to keep the account.
        """
        try:
            self._backend.set_password(SERVICE, _LOGIN_ACCOUNT, account)
        except KeyringError as error:
            message = f"the secure store refused to keep the login's storage account: {error}"
            raise SecretStoreError(message) from error

    def keep_folder_key(self, folder: DataFolderId, key: FileKey) -> None:
        """Keep the key that locks the files of a data folder on this computer (D-880).

        Args:
            folder: The data folder.
            key: The folder's key.

        Raises:
            SecretStoreError: When the secure store refuses to keep the key, or does not give it
                back afterwards.
        """
        try:
            self._backend.set_password(SERVICE, f"{_FOLDER_KEY}{folder}", key.secret.hex())
        except KeyringError as error:
            raise SecretStoreError(_refused("keep", folder, error)) from None
        # keyring's null backend keeps nothing and reports no error, and a file locked with a
        # forgotten key is lost at the next start, so only a key that comes back counts as kept.
        if self.folder_key_of(folder) != key:
            message = f"the secure store did not keep the key of data folder {folder}"
            raise SecretStoreError(message)

    def folder_key_of(self, folder: DataFolderId) -> FileKey | None:
        """Give the key that locks the files of a data folder.

        Args:
            folder: The data folder.

        Returns:
            The key, or None when the store holds none, or holds something else in its place.

        Raises:
            SecretStoreError: When the secure store does not answer, as while it is locked.
        """
        try:
            secret = self._backend.get_password(SERVICE, f"{_FOLDER_KEY}{folder}")
        except KeyringError as error:
            raise SecretStoreError(_refused("give", folder, error)) from None
        if secret is None:
            return None
        try:
            return FileKey(bytes.fromhex(secret))
        except ValueError:
            return None

    def _holds(self, key: ComputerKeyId) -> bool:
        try:
            return self._backend.get_password(SERVICE, key) is not None
        except KeyringError as error:
            message = f"the secure store refused to tell whether it keeps key {key}: {error}"
            raise SecretStoreError(message) from error


def _refused(act: str, folder: DataFolderId, error: KeyringError) -> str:
    """Name a refusal of the store by its act and keyring's error type only.

    keyring's own message may quote what PACHA handed the store, so the text leaves it out (QA-0).
    """
    kind = type(error).__name__
    return f"the secure store refused to {act} the key of data folder {folder} ({kind})"
