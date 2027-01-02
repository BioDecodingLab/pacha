"""The people whose access to the organisation's folders ended, and the accounts that find them.

A person's access ends when a coordinator deletes her or sets her inactive, and it ends only once
that act arrived and counts (UC-36 main-update.2 and main-delete.2, D-370). The access check then
withdraws every access of hers, which it finds by her storage account (UC-10 E8, D-769).

Deleting or anonymising a person erases her contact from this computer, and her contact is that
account (D-770, D-933). The act erases it as soon as the act is written or read here, before any
check can withdraw her accesses. The table ``access_to_withdraw`` therefore keeps the account of
each such person until the check has withdrawn them. PACHA's own lock encrypts the table with the
rest of the module's file, and no record, notice or log names the account.
"""

import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.records import PERSON, PERSON_REMOVAL

# The people deleted by a removal that counts.
_DELETED_PEOPLE: Final = """\
SELECT "id" FROM "person_removal" WHERE EXISTS (
  SELECT 1 FROM "record"
  WHERE "verdict" = :counts AND "type" = :removal
    AND json_extract("body", '$.person') = "person_removal"."id")
"""
# The people whose latest counted status says inactive, each with the status of her row. A person's
# row changes as soon as a coordinator's computer writes the act, so the row alone would change who
# opens a folder on an act that may still be refused (D-370). The latest status by arrival decides,
# in the order that every computer shares (D-694, D-1091). An act that arrived too late takes the
# arrival of the decision that counted it, which ``late_count`` holds (``late_counts``, CE-7).
_INACTIVE_BY_ARRIVAL: Final = """\
SELECT "id", "status" FROM "person" WHERE (
  SELECT json_extract("body", '$.status')
  FROM "record" LEFT JOIN "late_count" ON "late_count"."id" = "record"."id"
  WHERE "verdict" = :counts AND "type" = :person
    AND json_extract("body", '$.person') = "person"."id"
    AND json_extract("body", '$.status') IS NOT NULL
  ORDER BY COALESCE("counted_from", "arrived_at") DESC, "identifier" DESC LIMIT 1) = :inactive
"""


class EndedAccess:
    """Reads whose access ended, and keeps each erased contact until her accesses are withdrawn.

    Every method runs on the connection that its caller opened; one that writes runs inside the
    caller's transaction.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Serve the rows of one connection to the module's own file.

        Args:
            connection: The connection.
        """
        self._connection = connection

    def people(self) -> frozenset[PersonId]:
        """Give each person whose removal or inactive status arrived and counts.

        A coordinator who sets her active again changes her row at once, so she leaves these
        people before that act counts, and no check withdraws her folders meanwhile.
        """
        deleted = self._connection.execute(
            _DELETED_PEOPLE, {"counts": Verdict.COUNTS.value, "removal": PERSON_REMOVAL}
        )
        inactive = (
            who
            for who, status in self._rows_inactive_by_arrival().items()
            if status is PersonStatus.INACTIVE
        )
        return frozenset([*(_person(column) for (column,) in deleted), *inactive])

    def inactive_by_arrival(self) -> frozenset[PersonId]:
        """Give each person whose latest status that counts is inactive, whatever her row says.

        Until the act that sets her active again counts, nobody shares a folder with her (D-896).
        """
        return frozenset(self._rows_inactive_by_arrival())

    def _rows_inactive_by_arrival(self) -> dict[PersonId, PersonStatus]:
        """Give the status in the row of each person whose latest counted status is inactive."""
        rows = self._connection.execute(
            _INACTIVE_BY_ARRIVAL,
            {
                "counts": Verdict.COUNTS.value,
                "person": PERSON,
                "inactive": PersonStatus.INACTIVE.value,
            },
        )
        return {_person(column): PersonStatus(status) for column, status in rows}

    def keep_account(self, person: PersonId) -> None:
        """Keep the person's contact, just before the act that erases it from her row.

        A repeat of the act finds no contact in her row, so it changes nothing (C52 of D-1079).

        Args:
            person: The person whom a record deletes or anonymises.
        """
        self._connection.execute(
            'INSERT OR REPLACE INTO "access_to_withdraw" ("person", "account")'
            ' SELECT "id", "contact" FROM "person" WHERE "id" = ? AND "contact" IS NOT NULL',
            (to_column(person),),
        )

    def kept_accounts(self) -> dict[PersonId, StorageAccountId]:
        """Give the storage account of each person whose contact an act erased here."""
        rows = self._connection.execute('SELECT "person", "account" FROM "access_to_withdraw"')
        return {_person(person): StorageAccountId(account) for person, account in rows}

    def forget_accounts(self, people: Collection[PersonId]) -> None:
        """Erase the kept account of each person, once no access of hers is left to withdraw.

        Args:
            people: The people; one with no kept account changes nothing.
        """
        self._connection.executemany(
            'DELETE FROM "access_to_withdraw" WHERE "person" = ?',
            [(to_column(person),) for person in people],
        )


def _person(column: str) -> PersonId:
    """Read a person's identifier from its column."""
    return PersonId(uuid.UUID(column))
