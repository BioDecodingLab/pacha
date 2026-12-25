"""One set of contract tests for the secure store, run on FakeComputerKeyStore and on keyring.

The adapter runs on an in-memory keyring backend, so no test writes into the computer's own
secure store (D-885, D-1119). The last tests give the adapter a backend that fails as a locked
or damaged store does.
"""

import traceback
import uuid
from typing import Final

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from keyring.backends.null import Keyring as NullKeyring
from keyring.errors import KeyringError, PasswordDeleteError, PasswordSetError

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import ClientId, ComputerKeyId, StorageAccountId
from pacha.shared_kernel.own_lock import DataFolderId, FileKey
from pacha.shared_kernel.record_files import computer_key_of
from pacha.synchronisation.adapters.key_store import SERVICE, KeyringSecretStore
from pacha.synchronisation.domain import ComputerKey, Organisation, Person, SpareKey
from pacha.synchronisation.ports import SecretStore, SecretStoreError, SigningKeyMissingError
from tests.support.clock import FakeClock
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.synchronisation import InMemoryKeyring

MESSAGE: Final = b"the signed part of an invented record file"
DATA_FOLDER: Final = DataFolderId(uuid.UUID("7d0c5a3e-3b1a-4a57-9a35-0c4d2f6b8e11"))
OTHER_FOLDER: Final = DataFolderId(uuid.UUID("1f6e2d4c-8a90-4b3e-8c2d-5e7f9a1b3c5d"))


@pytest.fixture(params=["fake", "keyring"])
def store(request: pytest.FixtureRequest) -> SecretStore:
    if request.param == "fake":
        return FakeComputerKeyStore()
    return KeyringSecretStore(InMemoryKeyring())


def _fingerprint(private: Ed25519PrivateKey) -> ComputerKeyId:
    return computer_key_of(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def test_a_kept_key_signs_under_its_own_fingerprint(store: SecretStore) -> None:
    private = Ed25519PrivateKey.generate()

    key = store.keep_private_key(private)
    signer = store.signer_of(key)

    assert key == _fingerprint(private) == signer.key
    private.public_key().verify(signer.sign(MESSAGE), MESSAGE)


def test_each_organisation_key_is_kept_apart(store: SecretStore) -> None:
    first = store.keep_private_key(Ed25519PrivateKey.generate())
    second = store.keep_private_key(Ed25519PrivateKey.generate())

    assert store.signer_of(first).key == first
    assert store.signer_of(second).key == second


def test_a_key_the_store_never_kept_is_missing(store: SecretStore) -> None:
    with pytest.raises(SigningKeyMissingError):
        store.signer_of(ComputerKeyId("ab" * 32))


def test_a_forgotten_key_is_missing(store: SecretStore) -> None:
    key = store.keep_private_key(Ed25519PrivateKey.generate())

    store.forget_private_key(key)

    with pytest.raises(SigningKeyMissingError):
        store.signer_of(key)


def test_forgetting_a_key_twice_changes_nothing(store: SecretStore) -> None:
    key = store.keep_private_key(Ed25519PrivateKey.generate())
    store.forget_private_key(key)

    store.forget_private_key(key)

    with pytest.raises(SigningKeyMissingError):
        store.signer_of(key)


def test_keeping_a_key_again_keeps_one_copy(store: SecretStore) -> None:
    private = Ed25519PrivateKey.generate()

    assert store.keep_private_key(private) == store.keep_private_key(private)


def test_the_keyring_holds_the_raw_key_under_pacha_and_the_fingerprint() -> None:
    backend = InMemoryKeyring()
    private = Ed25519PrivateKey.generate()

    key = KeyringSecretStore(backend).keep_private_key(private)

    assert list(backend.passwords) == [(SERVICE, key)]
    assert len(bytes.fromhex(backend.passwords[(SERVICE, key)])) == 32


class _FailingKeyring(InMemoryKeyring):
    """A secure store that refuses every act, as a locked keychain does."""

    def get_password(self, service: str, username: str) -> str | None:
        message = f"the store is locked: {service}, {username}"
        raise KeyringError(message)

    def set_password(self, service: str, username: str, password: str) -> None:
        message = f"the store is locked: {service}, {username}, {len(password)} characters"
        raise PasswordSetError(message)

    def delete_password(self, service: str, username: str) -> None:
        message = f"the store is locked: {service}, {username}"
        raise KeyringError(message)


def test_a_store_that_refuses_raises_secret_store_error() -> None:
    store = KeyringSecretStore(_FailingKeyring())
    key = ComputerKeyId("ab" * 32)

    with pytest.raises(SecretStoreError):
        store.keep_private_key(Ed25519PrivateKey.generate())
    with pytest.raises(SecretStoreError):
        store.signer_of(key)
    with pytest.raises(SecretStoreError):
        store.forget_private_key(key)


class _KeychainThatKeeps(InMemoryKeyring):
    """A store that refuses every removal as keyring's macOS backend reports it."""

    def delete_password(self, service: str, username: str) -> None:
        message = f"Can't delete password in keychain: {service}, {username}"
        raise PasswordDeleteError(message)


def test_a_store_that_refuses_a_removal_as_a_missing_key_raises_secret_store_error() -> None:
    store = KeyringSecretStore(_KeychainThatKeeps())
    key = store.keep_private_key(Ed25519PrivateKey.generate())

    with pytest.raises(SecretStoreError, match="refused to remove"):
        store.forget_private_key(key)
    assert store.signer_of(key).key == key


class _KeychainThatKeepsAndLocks(_KeychainThatKeeps):
    """A store that refuses a removal and then refuses to give the key."""

    def get_password(self, service: str, username: str) -> str | None:
        message = f"the store is locked: {service}, {username}"
        raise KeyringError(message)


def test_a_store_that_refuses_a_removal_and_a_reading_raises_secret_store_error() -> None:
    store = KeyringSecretStore(_KeychainThatKeepsAndLocks())

    with pytest.raises(SecretStoreError, match="whether it keeps"):
        store.forget_private_key(ComputerKeyId("ab" * 32))


@pytest.mark.parametrize("secret", ["not hexadecimal", "ab" * 31])
def test_damaged_bytes_in_the_store_raise_secret_store_error(secret: str) -> None:
    backend = InMemoryKeyring()
    key = ComputerKeyId("ab" * 32)
    backend.set_password(SERVICE, key, secret)

    with pytest.raises(SecretStoreError, match="damaged"):
        KeyringSecretStore(backend).signer_of(key)


def test_a_key_kept_under_another_fingerprint_raises_secret_store_error() -> None:
    backend = InMemoryKeyring()
    store = KeyringSecretStore(backend)
    kept = store.keep_private_key(Ed25519PrivateKey.generate())
    other = ComputerKeyId("cd" * 32)
    backend.set_password(SERVICE, other, backend.passwords[(SERVICE, kept)])

    with pytest.raises(SecretStoreError, match="under fingerprint"):
        store.signer_of(other)


def _new_key() -> ComputerKey:
    clock = FakeClock()
    organisation = Organisation.create("Group", clock=clock)
    person = Person.create(
        "Ana Quispe", language=InterfaceLanguage.ENGLISH, organisation=organisation, clock=clock
    )
    return ComputerKey.create(person.id, clock=clock)


def test_a_stored_key_signs_under_the_fingerprint_that_names_it(store: SecretStore) -> None:
    key = _new_key()

    store.store_key(key)

    signer = store.signer_of(key.computer_key)
    key.private.public_key().verify(signer.sign(MESSAGE), MESSAGE)
    assert signer.key == key.computer_key


def test_the_recovery_code_is_given_once_and_then_forgotten(store: SecretStore) -> None:
    spare = SpareKey.create(_new_key().person)

    store.show_recovery_code(spare)

    assert store.take_recovery_code(spare.fingerprint) == spare.recovery_code
    assert store.take_recovery_code(spare.fingerprint) is None


def test_a_spare_key_whose_code_was_never_shown_has_none_to_take(store: SecretStore) -> None:
    assert store.take_recovery_code(ComputerKeyId("cd" * 32)) is None


def test_the_keyring_never_holds_the_recovery_code() -> None:
    backend = InMemoryKeyring()
    store = KeyringSecretStore(backend)
    spare = SpareKey.create(_new_key().person)

    store.show_recovery_code(spare)

    assert not backend.passwords


def test_a_key_whose_fingerprint_differs_from_its_public_part_is_refused() -> None:
    key = _new_key()
    key.computer_key = ComputerKeyId("ef" * 32)

    with pytest.raises(SecretStoreError, match="was kept under the fingerprint"):
        KeyringSecretStore(InMemoryKeyring()).store_key(key)


CLIENT = ClientId("1234-invented.apps.example.org")
SECRET = "an invented secret"  # noqa: S105  # An invented value for a fake client.


def test_a_client_secret_is_given_back_under_its_clients_identifier(store: SecretStore) -> None:
    store.keep_client_secret(CLIENT, SECRET)

    assert store.client_secret_of(CLIENT) == SECRET


def test_a_client_the_store_never_kept_has_no_secret(store: SecretStore) -> None:
    assert store.client_secret_of(CLIENT) is None


def test_a_renewed_secret_replaces_the_old_one_and_leaves_other_clients_alone(
    store: SecretStore,
) -> None:
    other = ClientId("5678-other.apps.example.org")
    store.keep_client_secret(CLIENT, SECRET)
    store.keep_client_secret(other, "another invented secret")

    store.keep_client_secret(CLIENT, "a renewed secret")

    assert store.client_secret_of(CLIENT) == "a renewed secret"  # An invented value.
    assert store.client_secret_of(other) == "another invented secret"  # An invented value.


def test_a_login_that_founded_nothing_holds_no_account(store: SecretStore) -> None:
    assert store.login_account() is None


def test_the_account_that_a_login_keeps_is_given_back(store: SecretStore) -> None:
    account = StorageAccountId("ana@example.org")

    store.keep_login_account(account)

    assert store.login_account() == account


def test_a_second_account_replaces_the_first_one_of_the_login(store: SecretStore) -> None:
    store.keep_login_account(StorageAccountId("ana@example.org"))

    store.keep_login_account(StorageAccountId("otra@example.org"))

    assert store.login_account() == StorageAccountId("otra@example.org")


def test_the_keyring_keeps_a_client_secret_apart_from_the_keys() -> None:
    backend = InMemoryKeyring()
    store = KeyringSecretStore(backend)

    store.keep_client_secret(CLIENT, SECRET)

    assert backend.passwords == {(SERVICE, f"client-secret:{CLIENT}"): SECRET}


def test_the_keyring_keeps_the_login_account_under_its_own_name() -> None:
    backend = InMemoryKeyring()

    KeyringSecretStore(backend).keep_login_account(StorageAccountId("ana@example.org"))

    assert backend.passwords == {(SERVICE, "login-storage-account"): "ana@example.org"}


def test_the_keyring_gives_the_account_that_the_login_holds() -> None:
    backend = InMemoryKeyring()
    backend.set_password(SERVICE, "login-storage-account", "ana@example.org")

    assert KeyringSecretStore(backend).login_account() == StorageAccountId("ana@example.org")


def test_a_store_that_refuses_raises_secret_store_error_for_a_secret_and_an_account() -> None:
    store = KeyringSecretStore(_FailingKeyring())

    with pytest.raises(SecretStoreError, match="keep the secret"):
        store.keep_client_secret(CLIENT, SECRET)
    with pytest.raises(SecretStoreError, match="give the secret"):
        store.client_secret_of(CLIENT)
    with pytest.raises(SecretStoreError, match="storage account"):
        store.login_account()
    with pytest.raises(SecretStoreError, match="keep the login's storage account"):
        store.keep_login_account(StorageAccountId("ana@example.org"))


def test_each_data_folder_gets_its_own_key_back(store: SecretStore) -> None:
    key, other = FileKey.random(), FileKey.random()

    store.keep_folder_key(DATA_FOLDER, key)
    store.keep_folder_key(OTHER_FOLDER, other)

    assert store.folder_key_of(DATA_FOLDER) == key
    assert store.folder_key_of(OTHER_FOLDER) == other


def test_a_data_folder_without_a_key_gets_none(store: SecretStore) -> None:
    assert store.folder_key_of(DATA_FOLDER) is None


@pytest.mark.parametrize("damaged", ["", "ab", "not hexadecimal"])
def test_a_damaged_key_of_a_data_folder_counts_as_lost(damaged: str) -> None:
    keyring = InMemoryKeyring()
    store = KeyringSecretStore(keyring)
    store.keep_folder_key(DATA_FOLDER, FileKey.random())
    entry = next(iter(keyring.passwords))

    keyring.passwords[entry] = damaged

    assert store.folder_key_of(DATA_FOLDER) is None


class _QuotingKeyring(InMemoryKeyring):
    """A locked store whose errors quote what the caller gave, the worst that a backend may do."""

    def get_password(self, service: str, username: str) -> str | None:
        """Refuse, and quote the entry.

        Raises:
            KeyringError: Always.
        """
        message = f"{service} {username}"
        raise KeyringError(message)

    def set_password(self, service: str, username: str, password: str) -> None:
        """Refuse, and quote the password.

        Raises:
            PasswordSetError: Always.
        """
        message = f"{service} {username} {password}"
        raise PasswordSetError(message)


def test_a_refused_key_never_reaches_the_error(capsys: pytest.CaptureFixture[str]) -> None:
    key = FileKey.random()
    store = KeyringSecretStore(_QuotingKeyring())

    with pytest.raises(SecretStoreError, match=f"refused to keep the key.*{DATA_FOLDER}") as kept:
        store.keep_folder_key(DATA_FOLDER, key)
    with pytest.raises(SecretStoreError, match=f"refused to give the key.*{DATA_FOLDER}"):
        store.folder_key_of(DATA_FOLDER)

    # A crash prints the error with every error that it hides or names as its cause.
    traceback.print_exception(kept.value)
    assert key.secret.hex() not in capsys.readouterr().err


def test_a_store_that_forgets_the_key_at_once_is_refused() -> None:
    # keyring takes its null backend where a computer has no secure store.
    store = KeyringSecretStore(NullKeyring())  # type: ignore[no-untyped-call]  # keyring gives this constructor no types.

    with pytest.raises(SecretStoreError, match="did not keep the key"):
        store.keep_folder_key(DATA_FOLDER, FileKey.random())
