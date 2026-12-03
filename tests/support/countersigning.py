"""The founder's computer with a key registration or a new key of hers, for the key contracts.

The founder is the organisation's one coordinator, so her computer is the first coordinator's
computer that receives a registration (UC-10 V6.1), and her spare key is the one that a recovery
code spells (UC-10 E30, D-1004).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.domain import ComputerKey, SpareKey
from pacha.synchronisation.key_trust import waiting_registrations
from pacha.synchronisation.records import FOUNDING_RECORD
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import FoundingWorld, waiting_records
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting, new_key_file
from tests.support.people import founded_world, holds_coordinator_role, key_of


@dataclass(frozen=True)
class RegistrationWaits:
    """The founder's computer, on which the registration of her second computer's key waits.

    Attributes:
        world: The founder's computer.
        founder: The coordinator.
        signer: Her key on this computer.
        registered: The new key, with the private part that only its own computer holds.
    """

    world: FoundingWorld
    founder: PersonId
    signer: ComputerKeyId
    registered: ComputerKey

    def signer_is_a_trusted_coordinators_key(self, key: object) -> bool:
        """Read P1: a key that this computer holds, of a coordinator."""
        return (
            key == self.signer
            and key in self.world.secrets.private_keys
            and holds_coordinator_role(self.world, self.founder)
        )

    def registration_waits(self, key: object) -> bool:
        """Read P2: a registration of the key waits in a file of that key."""
        return key in waiting_registrations(self.world.own)


@contextmanager
def registration_waits(folder: Path) -> Iterator[RegistrationWaits]:
    """Open the founder's computer with the registration of her second computer's key waiting.

    Args:
        folder: The folder of the state.

    Yields:
        The state.
    """
    with founded_world(folder) as (world, founder):
        registered, file = new_key_file(founder, world.clock)
        keep_waiting(world.own, registered, file, world.clock)
        signer = key_of(world, founder).computer_key
        yield RegistrationWaits(world, founder, signer, registered)


@dataclass(frozen=True)
class NewKeyWaits:
    """The coordinator's new computer, whose new key no coordinator's computer countersigned.

    Attributes:
        world: Her new computer, which holds the founding record as counted.
        coordinator: The founder, the organisation's one coordinator.
        spare: Her spare key, with the private part that her recovery code spells.
        first_key: Her first key, which signed the founding record's file and which this
            computer no longer holds.
        new_key: Her new key on this computer.
    """

    world: FoundingWorld
    coordinator: PersonId
    spare: SpareKey
    first_key: ComputerKeyId
    new_key: ComputerKeyId


@contextmanager
def new_key_waits(folder: Path) -> Iterator[NewKeyWaits]:
    """Open a coordinator's computer whose first key is gone and whose new key waits (UC-10 E30).

    The founding record counts here, as on any computer that received it, and the computer makes
    its new key with ``make_computer_key``, which forgets the first key.

    Args:
        folder: The folder of the state.

    Yields:
        The state.
    """
    with founded_world(folder) as (world, founder):
        founding = waiting_records(world)[FOUNDING_RECORD]
        keep_arrived_in_file(world.own, founding, founding.key)
        spare = world.secrets.recovery_codes_shown[-1]
        world.service.make_computer_key(founder)
        keys = MembershipRows(world.own.connection).keys_of(founder)
        (new_key,) = [key for key in keys if key in world.secrets.private_keys]
        yield NewKeyWaits(world, founder, spare, founding.key, new_key)
