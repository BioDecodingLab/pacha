"""The place of each display name in the record series, which decides two equal names (D-933).

A person writes her display name herself, and every record that gives one is a Person record
(D-810). Two computers may each let one member take a name before either hears of the other. Of
the two, the member whose record comes first in the record series counts the name, on every
computer alike (UC-44 E13.1). The series orders records by the later notary stamp of their
files, then by the record's identifier (D-694, D-1091).

The person's row holds her current display name, and the table ``display_name_record`` holds one
row per Person record that gave a name, in one of the following states:

- A record that waits keeps a row without a place, since its file's stamp has not arrived.
- A record that arrives and counts takes its file's later notary stamp.
- A record that the arrival check refuses keeps its row, marked refused, which gives no place
  (D-370).

``MembershipRows.person_with_display_name`` reads the rows and orders the holders of a name.
"""

import datetime as dt
import sqlite3
from typing import Final

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
from pacha.synchronisation.store import MembershipRows

# A record handed as waiting after its arrival keeps the row of its arrival, counted or refused,
# because a handler leaves the same rows whatever the order in which the bus hands a record as
# waiting and as arrived (C52 of D-1079).
_KEEP_WAITING: Final = (
    'INSERT INTO "display_name_record" ("record", "person", "arrived_at", "refused")'
    ' VALUES (?, ?, NULL, 0) ON CONFLICT ("record") DO NOTHING'
)
_KEEP_ARRIVED: Final = (
    'INSERT INTO "display_name_record" ("record", "person", "arrived_at", "refused")'
    ' VALUES (?, ?, ?, ?) ON CONFLICT ("record")'
    ' DO UPDATE SET "arrived_at" = excluded."arrived_at", "refused" = excluded."refused"'
)


class DisplayNameRows:
    """The rows of ``display_name_record``, one per Person record that gave a display name."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Work on the module's file through one connection.

        Args:
            connection: The connection to the module's file, inside the caller's transaction.
        """
        self._connection = connection

    def keep_waiting(self, record: RecordId, person: PersonId) -> None:
        """Keep a record that waits for its file's stamp, unless the record has a row already.

        Args:
            record: The identifier of the Person record.
            person: The person whom the record names.
        """
        self._connection.execute(_KEEP_WAITING, (to_column(record), to_column(person)))

    def keep_arrived(
        self, record: RecordId, person: PersonId, stamp: dt.datetime, *, refused: bool
    ) -> None:
        """Keep a record that arrived, at its place in the record series.

        Args:
            record: The identifier of the Person record.
            person: The person whom the record names.
            stamp: The later notary stamp of the record's file (D-371).
            refused: Whether the arrival check refused the record, which then gives no name
                (D-370).
        """
        values = (to_column(record), to_column(person), to_column(stamp), int(refused))
        self._connection.execute(_KEEP_ARRIVED, values)


class PersonHandler:
    """Writes the person that a Person record gives, and keeps the place of the name it gives."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the person of a record that counts, and keep the place of the name it gives.

        A body that does not read gives no row. A record handed as waiting after its arrival
        keeps the row of its arrival, so either order of the two handings leaves the same rows
        (C52 of D-1079).

        Args:
            record: The Person record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        try:
            body = records.read_body(records.PersonBody, record)
        except ValueError:
            # The check refuses such a record, and a handler that raised on it would hold every
            # later record of the subscriber back for good (C52 of D-1079).
            return
        refused = record.verdict is Verdict.NOT_COUNTED
        if not refused:
            MembershipRows(self._own.connection).put_person(body)
        if body.display_name is None:
            # A coordinator's record of a person carries no display name, since the person writes
            # it herself (D-810), so it moves no name in the record series.
            return
        rows = DisplayNameRows(self._own.connection)
        if arrival is not None:
            rows.keep_arrived(record.identifier, body.person, arrival.stamp, refused=refused)
        elif not refused:
            rows.keep_waiting(record.identifier, body.person)
