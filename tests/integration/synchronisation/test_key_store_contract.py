"""One set of contract tests for the secure store, run on FakeComputerKeyStore and on keyring.

The adapter runs on an in-memory keyring backend, so no test writes into the computer's own
secure store (D-885, D-1119). The last tests give the adapter a backend that fails as a locked
or damaged store does.
"""

from typing import Final

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from keyring.errors import KeyringError, PasswordDeleteError, PasswordSetError

from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.synchronisation.adapters.key_store import SERVICE, KeyringSecretStore
from pacha.synchronisation.ports import SecretStore, SecretStoreError, SigningKeyMissingError
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.synchronisation import InMemoryKeyring

MESSAGE: Final = b"the signed part of an invented record file"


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
