"""The rows of the organisation's storage client and of the storage that holds its folder.

A coordinator replaces the organisation's client before its secret expires (UC-46 V3), so the
module needs the client in force and the storage whose console made it. Two tables answer:

- ``storage_client`` holds one row per record that brought a client: the founding record and each
  client record. The row never holds the secret, because no record carries it (D-772).
- ``organisation_folder`` holds the storage beside the folder's path, because no record carries
  either (D-1057). The storage adapter writes that row through ``KeptOrganisationFolder``.
"""

import datetime as dt
import sqlite3

from pacha.shared_kernel.enumerations import ClientAudience, StorageKind
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ClientId, RecordId
from pacha.synchronisation.records import ClientFacts


class ClientRows:
    """Reads and writes the organisation's client on one connection of the module's file.

    A local store holds one organisation (D-776), so no query takes an organisation's identifier.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Use a connection that is inside a transaction of the module's own file.

        Args:
            connection: The connection of the module's ``OwnFile``.
        """
        self._connection = connection

    def put(self, record: RecordId, client: ClientFacts) -> None:
        """Write the client that a record brings.

        The row takes the record's own identifier, so a repeat or a replay writes the same row
        (C52 of D-1079) and the newest record's client sorts last.

        Args:
            record: The identifier of the founding record or of the client record.
            client: What the record keeps of the client.
        """
        self._connection.execute(
            'INSERT OR REPLACE INTO "storage_client" ("id", "client_id", "secret_expiry",'
            ' "audience") VALUES (?, ?, ?, ?)',
            (
                to_column(record),
                client.client_id,
                to_column(client.secret_expiry),
                to_column(client.audience),
            ),
        )

    def in_force(self) -> ClientFacts | None:
        """Give the client that the organisation uses now.

        The client in force is the one of the newest record that brought a client, by record
        identifier, as ``MembershipRows.latest_client_record`` chooses the record that the next
        one supersedes. The join code and get_storage_client both read it here, so a coordinator
        never sees another client than the one her members paste.

        Returns:
            What the records keep of the client, or None while the founding record carries none,
            as before a founding and on a network drive (D-812).
        """
        row = self._connection.execute(
            'SELECT "client_id", "secret_expiry", "audience" FROM "storage_client"'
            ' WHERE EXISTS (SELECT 1 FROM "founding_record" WHERE "client" IS NOT NULL)'
            ' ORDER BY "id" DESC LIMIT 1'
        ).fetchone()
        if row is None:
            return None
        return ClientFacts(
            client_id=ClientId(row[0]),
            secret_expiry=None if row[1] is None else dt.date.fromisoformat(row[1]),
            audience=None if row[2] is None else ClientAudience(row[2]),
        )

    def folder_storage(self) -> StorageKind | None:
        """Give the storage that holds the organisation's folder.

        Returns:
            The storage, or None while this computer keeps no folder: before a founding or a
            sign-up, and after an update that rebuilt the module's file (S2 of D-1061).
        """
        row = self._connection.execute(
            'SELECT "storage" FROM "organisation_folder" WHERE "id" = 1'
        ).fetchone()
        return None if row is None else StorageKind(row[0])
