"""How many of the 100 places of an unverified Google client the organisation has used.

Google admits 100 people through a client that it has not verified, and a person who left keeps her
place, because Google never gives one back (UC-44 E14, D-933). A coordinator who replaces the client
starts a new count, since every member signs in again through the new one (UC-46 V3).
"""

import sqlite3
from typing import Final

from pacha.shared_kernel.enumerations import ItemWarning, PersonStatus
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ClientId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.guide import PEOPLE_LIMIT, is_external_google_client
from pacha.synchronisation.records import PERSON, PERSON_REMOVAL

PLACES_WARNING: Final = 80
"""The places used from which PACHA warns the coordinators, 20 before Google refuses (D-933)."""

_REGISTERED: Final = 'SELECT "person" FROM "computer_key"'
# The newest record's client is the one in force, so the replacement is the oldest record after
# the last one that named another client. A new secret for the same client replaces nothing. A
# replacement that still waits will arrive after every record that did, so it takes a last instant.
_REPLACEMENT: Final = (
    """SELECT COALESCE("record"."arrived_at", '9999'), "storage_client"."id\""""
    ' FROM "storage_client" LEFT JOIN "record" ON "record"."id" = "storage_client"."id"'
    ' WHERE "storage_client"."id" > (SELECT MAX("id") FROM "storage_client" WHERE "client_id" <> ?)'
    ' ORDER BY "storage_client"."id" LIMIT 1'
)
# A new display name, a change of language and an anonymisation each write a Person record without a
# status. None of them brings back a person who left, so only a record with a status counts here.
# The order is that of the arrivals (D-1091). The file of a return may wait for its stamps while a
# leaving that another coordinator made later arrives first (D-597).
_COMINGS_AND_GOINGS: Final = (
    """SELECT json_extract("body", '$.person'),"""
    """ "type" = ? OR json_extract("body", '$.status') = ?, ("arrived_at", "id") <= (?, ?)"""
    ' FROM "record" WHERE "type" IN (?, ?) AND "verdict" = ?'
    """ AND ("type" = ? OR json_extract("body", '$.status') IS NOT NULL)"""
    ' ORDER BY "arrived_at", "id"'
)


def client_places_used(connection: sqlite3.Connection) -> int | None:
    """Count the people who signed up through the client in force.

    Each person who registered a computer signed in through the client first, the founder
    included, and her second computer takes no second place. After a replacement, the people who
    had left before it never signed in through the new client.

    Args:
        connection: A connection to the module's own file.

    Returns:
        The places used; None when Google counts nobody: without a client, for a client of
        another storage and for the Internal client of a Workspace organisation (D-772).
    """
    rows = ClientRows(connection)
    client = rows.in_force()
    if client is None or not is_external_google_client(rows.folder_storage(), client.audience):
        return None
    signed_up = {str(person) for (person,) in connection.execute(_REGISTERED)}
    return len(signed_up - _gone_before(client.client_id, connection))


def places_warning(used: int) -> ItemWarning | None:
    """Tell what the coordinators read about the places used (UC-44 E14, D-933).

    Args:
        used: The places used, as ``client_places_used`` counts them.

    Returns:
        That the client is full, from the last place on, or that it nears its limit, from
        ``PLACES_WARNING`` on; None below.
    """
    if used >= PEOPLE_LIMIT:
        return ItemWarning.CLIENT_FULL
    return ItemWarning.CLIENT_PLACES_NEAR_LIMIT if used >= PLACES_WARNING else None


def _gone_before(client: ClientId, connection: sqlite3.Connection) -> set[str]:
    """Give the people who left before a client replaced another and never returned since."""
    replacement = connection.execute(_REPLACEMENT, (client,)).fetchone()
    if replacement is None:
        return set()
    gone: set[str] = set()
    for person, left, before in connection.execute(
        _COMINGS_AND_GOINGS,
        (
            PERSON_REMOVAL,
            to_column(PersonStatus.INACTIVE),
            *replacement,
            PERSON,
            PERSON_REMOVAL,
            to_column(Verdict.COUNTS),
            PERSON_REMOVAL,
        ),
    ):
        if not left:
            gone.discard(str(person))
        elif before:
            gone.add(str(person))
    return gone
