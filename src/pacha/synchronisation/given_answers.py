"""The answers to the new computer keys, one row for each answer that this computer knows of.

A coordinator's computer countersigns or refuses a new key in a record (D-954). The handlers of
this module keep each such record in the table ``countersignature`` or ``registration_rejection``,
first when the record joins the outbox and again when it arrives. The check of the new keys reads
there what this computer answered in records that have not arrived yet (``key_check``).

The rows outlive a replay, so ``REBUILT`` of pacha.synchronisation.subscriber names neither table.
The outbox lets a record go once its file went up, and until an exchange reads the file back, no
replay could give the row again. An exchange can stop in that time and replay all the same. For
example, PACHA takes back the role that a coordinator just gave, because the store is full (UC-10
E3). The notices of that exchange would then take a refused key for a new computer (UC-44 E15).

A row therefore leaves only in the following three cases:

- Its record does not count, because PACHA took the record back or the arrival check refused it
  (D-370). The handler drops the row.
- Its file left the history, for example because the file breaks its series (UC-10 E14.2). The
  rows then equal those of a computer that never counted the file (D-694).
- The cloud store lost its file before this computer read the file back. The check of the new keys
  gives the answer again in a new record and drops the row.

A row without an arrived record is therefore always an answer of this computer.
"""

import sqlite3
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory, HandlerFactory
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation import records

_NOT_ARRIVED: Final = (
    'SELECT "id", "key", "person", NULL FROM "countersignature"'
    ' WHERE "id" NOT IN (SELECT "id" FROM "record")'
    ' UNION ALL SELECT "id", "key", "person", "reason" FROM "registration_rejection"'
    ' WHERE "id" NOT IN (SELECT "id" FROM "record")'
)
_IN_FILE: Final = ' WHERE "id" IN (SELECT "id" FROM "record" WHERE "file" = ?)'


@dataclass(frozen=True, slots=True)
class GivenAnswer:
    """An answer to a new key that this computer gave and that has not arrived yet.

    Attributes:
        record: The record that gives the answer.
        key: The key that the record answers.
        person: The person whom the key's registration names.
        refusal: The check that failed, for a refusal; None for a countersignature.
    """

    record: RecordId
    key: ComputerKeyId
    person: PersonId
    refusal: str | None


class KeyAnswerRows:
    """The rows of the countersignatures and the refusals in the module's file.

    A row says what a record states. Whether the key counts is for the chain of trust to tell,
    from the arrived records alone (``key_trust``, D-954).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Work on the module's file through one connection.

        Args:
            connection: The connection to the module's file, inside the caller's transaction.
        """
        self._connection = connection

    def keep_countersignature(self, record: RecordId, body: records.CountersignatureBody) -> None:
        """Keep a countersignature under its record's identifier; a repeat writes the same row.

        Args:
            record: The identifier of the Countersignature record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT INTO "countersignature" ("id", "key", "signed_by", "person")'
            ' VALUES (?, ?, ?, ?) ON CONFLICT("id") DO NOTHING',
            (to_column(record), body.computer_key, body.signed_by, to_column(body.person)),
        )

    def keep_refusal(self, record: RecordId, body: records.RegistrationRejectionBody) -> None:
        """Keep the refusal of a key under its record's identifier; a repeat writes the same row.

        Args:
            record: The identifier of the RegistrationRejection record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT INTO "registration_rejection" ("id", "key", "signed_by", "reason", "person")'
            ' VALUES (?, ?, ?, ?, ?) ON CONFLICT("id") DO NOTHING',
            (
                to_column(record),
                body.computer_key,
                body.signed_by,
                body.reason,
                to_column(body.person),
            ),
        )

    def drop(self, record: RecordId) -> None:
        """Drop the row of an answer, whichever of the two it is; a repeat finds none.

        Args:
            record: The identifier of the record that gave the answer.
        """
        for statement in (
            'DELETE FROM "countersignature" WHERE "id" = ?',
            'DELETE FROM "registration_rejection" WHERE "id" = ?',
        ):
            self._connection.execute(statement, (to_column(record),))

    def drop_answers_in(self, file: Fingerprint) -> None:
        """Drop the row of each answer in a file that leaves the history.

        Args:
            file: The fingerprint of the file, whose records still stand in the record table.
        """
        for delete in ('DELETE FROM "countersignature"', 'DELETE FROM "registration_rejection"'):
            self._connection.execute(delete + _IN_FILE, (file,))

    def not_arrived(self) -> Sequence[GivenAnswer]:
        """List the answers of this computer whose records have not arrived.

        Such a record waits for its send or its stamps, or its file went up and no exchange has
        read the file back.

        Returns:
            The answers.
        """
        rows = self._connection.execute(_NOT_ARRIVED)
        return [
            GivenAnswer(
                record=RecordId(uuid.UUID(record)),
                key=ComputerKeyId(key),
                person=PersonId(uuid.UUID(person)),
                refusal=refusal,
            )
            for record, key, person, refusal in rows
        ]


class KeyAnswerHandler[B: FrozenModel]:
    """Keeps the row of each answer of one type, and drops the row of one that does not count."""

    def __init__(
        self, own: OwnFile, body: type[B], keep: Callable[[KeyAnswerRows, RecordId, B], None]
    ) -> None:
        """Make the handler of one type over the module's file.

        Args:
            own: The module's own file, open for writing.
            body: The model of the type's body.
            keep: Writes the row of one record of the type.
        """
        self._own = own
        self._body = body
        self._keep = keep

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the row of an answer that waits or counts, and drop the row of any other.

        A body that does not read gives no row, since a handler that raised would hold every
        later record of the subscriber back for good.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key; None while it waits, and for a record that PACHA
                took back.
        """
        del arrival  # The row follows the record, never its position in the arrival order.
        rows = KeyAnswerRows(self._own.connection)
        if record.verdict is Verdict.NOT_COUNTED:
            # No replay clears the row, so it would stand for good. The check would then give
            # again an answer that the coordinator was told is not saved (UC-01 E6).
            rows.drop(record.identifier)
            return
        try:
            body = records.read_body(self._body, record)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            return
        self._keep(rows, record.identifier, body)


def _handler[B: FrozenModel](
    body: type[B], keep: Callable[[KeyAnswerRows, RecordId, B], None]
) -> HandlerFactory[OwnFile]:
    return lambda own: KeyAnswerHandler(own, body, keep)


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {
        records.COUNTERSIGNATURE: _handler(
            records.CountersignatureBody, KeyAnswerRows.keep_countersignature
        ),
        records.REGISTRATION_REJECTION: _handler(
            records.RegistrationRejectionBody, KeyAnswerRows.keep_refusal
        ),
    }
)
"""The handler of each record that answers a new computer key."""
