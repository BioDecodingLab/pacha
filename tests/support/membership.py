"""Membership records for the tests of the arrival check of acts (D-370).

Each function makes one record on a computer of an exchange world and puts it in the
computer's outbox, as the operation that writes its type would. The founding, the sign-up and
the role grants give the other computers a membership to judge acts against (UC-10 E18, E23).
"""

import datetime as dt
import uuid
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import records
from pacha.synchronisation.domain import SpareKey
from tests.support.exchange_world import ORGANISATION, Computer
from tests.support.records import signer_for_test

# The spare key that a founding names by default; no test signs with it (D-1004).
_SPARE: Final = SpareKey.registered(
    PersonId(uuid.uuid5(uuid.NAMESPACE_URL, "pacha-test-spare")), signer_for_test().public_key()
)


def person_of(name: str) -> PersonId:
    """Name the invented person of a test computer, the same on every call.

    Args:
        name: The computer's name in the test.

    Returns:
        The person's identifier.
    """
    return PersonId(uuid.uuid5(uuid.NAMESPACE_URL, f"pacha-test-person/{name}"))


def put(
    computer: Computer, record_type: str, body: dict[str, JsonValue], **envelope: object
) -> Record:
    """Make a record of the computer's author and put it in the outbox.

    Args:
        computer: The computer that makes the record.
        record_type: The record's type.
        body: The record's body.
        **envelope: Other envelope fields, such as ``superseded_record``.

    Returns:
        The record.
    """
    record = computer.record(record_type).model_copy(update={"body": body, **envelope})
    computer.outbox.append(record)
    return record


def found(computer: Computer, *, spare: SpareKey = _SPARE) -> Record:
    """Found the organisation from a computer, whose author becomes its first coordinator.

    Args:
        computer: The founder's computer.
        spare: The founder's spare key, for a test that signs with it.

    Returns:
        The founding record.
    """
    return put(
        computer,
        records.FOUNDING_RECORD,
        {
            "organisation": str(ORGANISATION),
            "coordinator": str(computer.author),
            "computer": str(uuid.uuid5(uuid.NAMESPACE_URL, computer.name)),
            "computer_key": computer.key,
            "computer_public_key": computer.signer.public_key().hex(),
            "spare_key": spare.fingerprint,
            "spare_public_key": spare.public_key.hex(),
            "join_code": False,
            "client": None,
        },
    )


def sign_up(computer: Computer) -> None:
    """Write the sign-up of a computer's author: her person and her computer's key.

    Args:
        computer: The new member's computer.
    """
    about = str(computer.author)
    put(
        computer,
        records.PERSON,
        {"person": about, "organisation": str(ORGANISATION), "display_name": computer.name},
    )
    put(
        computer,
        records.COMPUTER_KEY_REGISTRATION,
        {
            "person": about,
            "computer": str(uuid.uuid5(uuid.NAMESPACE_URL, computer.name)),
            "computer_key": computer.key,
            "public_key": computer.signer.public_key().hex(),
        },
    )


def grant(
    computer: Computer,
    person: PersonId,
    role: Role,
    since: dt.datetime,
    *,
    removing: RecordId | None = None,
) -> Record:
    """Grant a role from a computer, or remove the grant that ``removing`` names.

    Args:
        computer: The computer that writes the grant.
        person: The person who receives the role.
        role: The role.
        since: The grant's first instant.
        removing: The grant's record, when the record removes that grant.

    Returns:
        The RoleGrant record.
    """
    body: dict[str, JsonValue] = {
        "person": str(person),
        "role": role.value,
        "valid_from": since.isoformat(),
        "valid_to": None,
    }
    if removing is not None:
        body["removed_at"] = since.isoformat()
    return put(computer, records.ROLE_GRANT, body, superseded_record=removing)


def set_status(computer: Computer, person: PersonId, status: PersonStatus) -> Record:
    """Set a person's status from a computer.

    Args:
        computer: The computer that writes the change.
        person: The person.
        status: Her new status.

    Returns:
        The Person record.
    """
    return put(
        computer,
        records.PERSON,
        {"person": str(person), "organisation": str(ORGANISATION), "status": status.value},
    )


def revoke(computer: Computer, key: ComputerKeyId) -> Record:
    """Revoke a computer's key from a computer.

    Args:
        computer: The computer that writes the revocation.
        key: The key to revoke.

    Returns:
        The ComputerKeyRevocation record.
    """
    return put(computer, records.COMPUTER_KEY_REVOCATION, {"computer_key": key})
