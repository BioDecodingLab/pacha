"""Fakes of the operating system's secure store, one for each protocol that uses it.

Synchronisation and membership keeps each computer key in the secure store (D-885), and the
Field register keeps the register's client secret there. A test plugs in these fakes, which
keep everything in memory and live for one test only (C12 of D-1066, D-1119).
"""

from dataclasses import dataclass, field

from pacha.field_register.ports import SecretStore as ClientSecretStore
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.domain import ComputerKey, SpareKey
from pacha.synchronisation.ports import SecretStore as ComputerKeySecretStore


@dataclass
class FakeComputerKeyStore(ComputerKeySecretStore):
    """Keeps the computer keys and the recovery codes shown, in memory.

    Attributes:
        keys: Each stored key under its fingerprint.
        recovery_codes_shown: The spare keys whose recovery code the store showed, in order.
    """

    keys: dict[ComputerKeyId, ComputerKey] = field(default_factory=dict)
    recovery_codes_shown: list[SpareKey] = field(default_factory=list)

    def store_key(self, key: ComputerKey) -> None:
        """Keep a key under its fingerprint, replacing any key with the same fingerprint.

        Args:
            key: The computer key to keep.
        """
        self.keys[key.computer_key] = key

    def show_recovery_code(self, spare: SpareKey) -> None:
        """Note that the store showed a spare key's recovery code.

        Args:
            spare: The spare key whose code the person reads.
        """
        self.recovery_codes_shown.append(spare)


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
