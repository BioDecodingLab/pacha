"""Helpers that give a person a second computer, hand a revocation on, and read what it left.

The contract bindings and the tests of revoke_computer_key, disconnect_computer and
register_computer_key arrange their computers here, through the same operations and bus as the
product, without calling the operation under test (D-1047).
"""

import uuid
from dataclasses import dataclass

from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.records import COMPUTER_KEY_REVOCATION
from pacha.synchronisation.store import MembershipRows
from tests.support.bus import arrival
from tests.support.founding import FoundingWorld
from tests.support.people import (
    LENA_ACCOUNT,
    deliver,
    key_of,
    organisation_of,
    sign_up_request,
    waiting_of,
)


@dataclass(frozen=True, slots=True)
class KeyRow:
    """One row of a computer's keys, as a test reads it.

    Attributes:
        person: The person whose computer holds the key.
        computer: The computer.
        computer_key: The key's fingerprint.
        revoked: Whether the row marks the key revoked.
    """

    person: PersonId
    computer: ComputerId
    computer_key: ComputerKeyId
    revoked: bool


def sign_up_lena(
    world: FoundingWorld,
    laptop: FoundingWorld,
    *,
    account: StorageAccountId | None = LENA_ACCOUNT,
) -> PersonId:
    """Sign Lena up on her laptop and hand her records to the founder's computer.

    Args:
        world: The founder's computer.
        laptop: A computer that joined the founder's organisation.
        account: The storage account that she signs up with; None on a network drive, which
            has no accounts (UC-44 E3).

    Returns:
        Lena, a member awaiting a role, whose display name is «Lena A.».
    """
    request = sign_up_request(
        organisation_of(laptop), full_name="Lena Arce", display_name="Lena A."
    )
    laptop.service.sign_up(account, request)
    deliver(laptop, world)
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "display_name" = ?', ("Lena A.",)
    ).fetchone()
    return PersonId(uuid.UUID(row[0]))


def key_rows(world: FoundingWorld, person: PersonId) -> list[KeyRow]:
    """List a person's key rows in a computer's file, revoked keys included, in a fixed order.

    Args:
        world: The computer.
        person: The person.

    Returns:
        The rows, sorted by fingerprint.
    """
    rows = world.own.connection.execute(
        'SELECT "computer", "computer_key", "revoked" FROM "computer_key" WHERE "person" = ?'
        ' ORDER BY "computer_key"',
        (str(person),),
    ).fetchall()
    return [
        KeyRow(person, ComputerId(uuid.UUID(row[0])), ComputerKeyId(row[1]), bool(row[2]))
        for row in rows
    ]


def computer_of(world: FoundingWorld, person: PersonId) -> ComputerId:
    """Give the computer of the key that a computer's secure store holds for a person."""
    held = key_of(world, person).computer_key
    (row,) = [row for row in key_rows(world, person) if row.computer_key == held]
    return row.computer


def revocations_of(world: FoundingWorld) -> list[Record]:
    """List the revocations that wait in a computer's outbox, in the order they were made."""
    return waiting_of(world, COMPUTER_KEY_REVOCATION)


def arrive(world: FoundingWorld, *made: Record) -> None:
    """Hand records to a computer's bus as arrived and counted, as the exchange does.

    Each call lands its records one minute after the previous call's, so the subscriber reads them
    after its checkpoint and replays nothing.

    Args:
        world: The computer that receives the records.
        *made: The records as their author made them, without a verdict.
    """
    minute = len(world.arrivals.arrivals) + 1
    world.arrivals.land(*(arrival(record, minute) for record in made))
    world.bus.catch_up()


def revoked_keys(world: FoundingWorld) -> frozenset[ComputerKeyId]:
    """List the fingerprints that a computer's rows mark revoked, once each revocation arrived."""
    rows = world.own.connection.execute(
        'SELECT "computer_key" FROM "computer_key" WHERE "revoked" = 1'
    ).fetchall()
    return frozenset(ComputerKeyId(row[0]) for row in rows)


def has_key_of_computer(world: FoundingWorld, person: PersonId, computer: ComputerId) -> bool:
    """Tell whether a computer's rows pair a person with one of her computers."""
    with world.own.transaction() as connection:
        return MembershipRows(connection).key_of_computer(person, computer) is not None


def revocation_of(world: FoundingWorld, person: PersonId, computer: ComputerId) -> Record | None:
    """Give the one waiting revocation when it names the computer's key and the module kept it.

    The key's row stays unrevoked until the revocation arrives (D-603), so the record and the
    revocation's own row tell what the command did.

    Args:
        world: The computer that made the revocation.
        person: The person whose computer it revokes.
        computer: The computer whose key it revokes.

    Returns:
        The revocation, or None when the record, its body or the module's rows say otherwise.
    """
    (row,) = [row for row in key_rows(world, person) if row.computer == computer]
    made = revocations_of(world)
    if len(made) != 1:
        return None
    (record,) = made
    kept = world.own.connection.execute(
        'SELECT 1 FROM "computer_key_revocation" WHERE "id" = ?', (str(record.identifier),)
    ).fetchone()
    names_the_key = record.body == {"computer_key": row.computer_key}
    return record if kept is not None and names_the_key else None
