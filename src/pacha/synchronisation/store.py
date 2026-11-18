"""The rows of Synchronisation and membership's own file, as the handlers and the service use them.

The module's file holds the read model of the organisation: its settings, its people, their grants
and keys, and the founding record with its client (D-1050, D-1057). The module's handlers write
these rows from the records, on this computer and on every other. The service reads them to
decide, and writes only what no record carries: a person's full name and contact, which live in
her person files (D-770).

Every method runs on the connection that its caller opened, inside the caller's transaction.
"""

import datetime as dt
import json
import sqlite3
import uuid
from typing import Final

from pacha.shared_kernel.enumerations import PersonStatus, Role, RoleGrantState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import Interval
from pacha.synchronisation import records
from pacha.synchronisation.domain import FoundingRecord, Organisation
from pacha.synchronisation.records import derived_identifier

# The statement lists every column of the organisation table, one named value for each, so that
# the values of an ``Organisation`` object fill it as they are (D-1057). A repeat of the record
# only sets the name again, so a setting that a later record changed stays.
_INSERT_ORGANISATION: Final = """\
INSERT INTO "organisation" (
  "id", "name", "default_data_licence", "default_media_licence", "recycle_bin_days",
  "default_grouping_interval", "arrival_photo_tolerance", "station_join_metres_with_name",
  "station_join_metres_any_name", "far_coordinates_metres", "assignment_idle_days",
  "reminder_field_count", "reminder_wait_days", "includes_people_media", "allows_clip_sound",
  "frames_per_second", "crops_per_track", "test_share", "minimum_held_back_stations",
  "maximum_draws", "minimum_crops", "default_threshold", "default_independence_interval",
  "minimum_stations_with_effort", "minimum_detections_per_species", "national_threat_list",
  "experts_check_size", "calibration_clock_on", "has_active_expert", "minimum_effort",
  "inference_time_limit", "inference_frame_stride", "calibration_schedule"
) VALUES (
  :id, :name, :default_data_licence, :default_media_licence, :recycle_bin_days,
  :default_grouping_interval, :arrival_photo_tolerance, :station_join_metres_with_name,
  :station_join_metres_any_name, :far_coordinates_metres, :assignment_idle_days,
  :reminder_field_count, :reminder_wait_days, :includes_people_media, :allows_clip_sound,
  :frames_per_second, :crops_per_track, :test_share, :minimum_held_back_stations,
  :maximum_draws, :minimum_crops, :default_threshold, :default_independence_interval,
  :minimum_stations_with_effort, :minimum_detections_per_species, :national_threat_list,
  :experts_check_size, :calibration_clock_on, :has_active_expert, :minimum_effort,
  :inference_time_limit, :inference_frame_stride, :calibration_schedule
) ON CONFLICT("id") DO UPDATE SET "name" = excluded."name"
"""


class MembershipRows:
    """Reads and writes the rows of one organisation on one connection of the module's file.

    A local store holds one organisation (D-776), so no query takes an organisation's identifier.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Use a connection that is inside a transaction of the module's own file.

        Args:
            connection: The connection of the module's ``OwnFile``.
        """
        self._connection = connection

    # -- Rows that records give ------------------------------------------------------------

    def put_organisation(self, body: records.OrganisationBody) -> None:
        """Write the organisation with its starting settings, or rename it if it exists.

        A repeat only sets the name again.

        Args:
            body: The body of an Organisation record.
        """
        organisation = Organisation(body.organisation, body.name)
        values = {name: to_column(value) for name, value in vars(organisation).items()}
        self._connection.execute(_INSERT_ORGANISATION, values)

    def put_person(self, body: records.PersonBody) -> None:
        """Write the person with her display name and language, or update those two.

        Her full name and contact come from her person files, so a repeat leaves them as they
        are (D-770).

        Args:
            body: The body of a Person record.
        """
        self._connection.execute(
            'INSERT INTO "person" ("id", "status", "anonymised", "display_name", "language",'
            ' "awaiting_role", "specialties", "organisation") VALUES (?, ?, 0, ?, ?, 0, ?, ?)'
            ' ON CONFLICT("id") DO UPDATE SET "display_name" = excluded."display_name",'
            ' "language" = excluded."language", "organisation" = excluded."organisation"',
            (
                to_column(body.person),
                to_column(PersonStatus.ACTIVE),
                body.display_name,
                to_column(body.language),
                to_column(frozenset()),
                to_column(body.organisation),
            ),
        )

    def put_role_grant(self, record: RecordId, body: records.RoleGrantBody) -> None:
        """Write a grant under the identifier of the record that gave it.

        Args:
            record: The identifier of the RoleGrant record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT OR REPLACE INTO "role_grant" ("id", "role", "validity", "removed_at",'
            ' "escalation_days", "review_batch_days", "state", "person")'
            " VALUES (?, ?, ?, NULL, NULL, NULL, ?, ?)",
            (
                to_column(record),
                to_column(body.role),
                to_column(Interval(body.valid_from, body.valid_to)),
                to_column(RoleGrantState.GRANTED),
                to_column(body.person),
            ),
        )

    def put_founding(self, record: RecordId, body: records.FoundingBody) -> None:
        """Write the founding record and the rows it gives.

        The record gives the first key, the spare key, the join code and the client.

        Each row but the client's has an identifier derived from the record's, so a repeat or a
        replay writes the same rows (C52 of D-1079). The client's row takes the record's own
        identifier, so that the client of the newest record is the current one.

        Args:
            record: The identifier of the FoundingRecord record.
            body: The record's body.
        """
        connection = self._connection
        join_code = str(derived_identifier(record, "join code")) if body.join_code else None
        client = None if body.client is None else body.client.client_id
        connection.execute(
            'INSERT OR REPLACE INTO "founding_record" ("id", "organisation", "computer_key",'
            ' "spare_key", "join_code", "client") VALUES (?, ?, ?, ?, ?, ?)',
            (
                to_column(record),
                to_column(body.organisation),
                body.computer_key,
                body.spare_key,
                join_code,
                client,
            ),
        )
        connection.execute(
            'INSERT OR REPLACE INTO "computer_key" ("id", "person", "computer", "computer_key",'
            ' "revoked") VALUES (?, ?, ?, ?, 0)',
            (
                to_column(derived_identifier(record, "computer key")),
                to_column(body.coordinator),
                to_column(body.computer),
                body.computer_key,
            ),
        )
        connection.execute(
            'INSERT OR REPLACE INTO "spare_key" ("id", "person") VALUES (?, ?)',
            (to_column(derived_identifier(record, "spare key")), to_column(body.coordinator)),
        )
        if join_code is not None:
            connection.execute(
                'INSERT OR REPLACE INTO "join_code" ("id", "organisation") VALUES (?, ?)',
                (join_code, to_column(body.organisation)),
            )
        if client is not None:
            self._put_client(record, client)

    def put_client_record(self, record: RecordId, body: records.ClientRecordBody) -> None:
        """Write a client record and the client it brings.

        Args:
            record: The identifier of the ClientRecord record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT OR REPLACE INTO "client_record" ("id") VALUES (?)', (to_column(record),)
        )
        self._put_client(record, body.client.client_id)

    def _put_client(self, record: RecordId, client: ClientId) -> None:
        self._connection.execute(
            'INSERT OR REPLACE INTO "storage_client" ("id", "client_id") VALUES (?, ?)',
            (to_column(record), client),
        )

    # -- The one row that no record gives ---------------------------------------------------

    def put_person_names(self, person: PersonId, full_name: str, contact: str | None) -> None:
        """Keep the person's full name and contact, which no record carries (D-770).

        Args:
            person: The person's identifier.
            full_name: Her full name.
            contact: How to reach her.

        Raises:
            LookupError: When no row of that person exists.
        """
        changed = self._connection.execute(
            'UPDATE "person" SET "full_name" = ?, "contact" = ? WHERE "id" = ?',
            (full_name, contact, to_column(person)),
        ).rowcount
        if changed != 1:
            message = f"no person {person} exists to keep her names"
            raise LookupError(message)

    # -- Reads ------------------------------------------------------------------------------

    def organisation_id(self) -> OrganisationId | None:
        """Give the identifier of the organisation of this store, or None before founding."""
        row = self._connection.execute('SELECT "id" FROM "organisation"').fetchone()
        return None if row is None else OrganisationId(_uuid(row[0]))

    def founding_record(self) -> FoundingRecord | None:
        """Read the founding record of this store, or None before founding."""
        row = self._connection.execute(
            'SELECT "id", "organisation", "computer_key", "spare_key", "join_code", "client"'
            ' FROM "founding_record"'
        ).fetchone()
        if row is None:
            return None
        return FoundingRecord(
            RecordId(_uuid(row[0])),
            OrganisationId(_uuid(row[1])),
            ComputerKeyId(row[2]),
            ComputerKeyId(row[3]),
            has_join_code=row[4] is not None,
            client=None if row[5] is None else ClientId(row[5]),
        )

    def latest_client_record(self) -> RecordId | None:
        """Give the identifier of the newest client record, or None while no client was replaced.

        A record identifier is a UUID version 7, so the text of the newest sorts last. The
        identifier holds the instant at which the coordinator made the record. The order that
        every computer shares is the arrival order, the later notary stamp of the record's file
        (D-694, D-1091), and a record that no notary has stamped has no place in it yet. The
        identifier therefore decides, and two coordinators who replace the client seconds or
        minutes apart can get the two orders to disagree. A file waits in the outbox for up to
        fifteen minutes before it goes out (D-583), so a record made at 10:00:00 and stamped at
        10:00:20 arrives after one made at 10:00:05 on another computer and stamped at 10:00:07.
        The identifier picks the 10:00:05 record, and the arrival order picks the 10:00:00 one.
        """
        row = self._connection.execute(
            'SELECT "id" FROM "client_record" ORDER BY "id" DESC LIMIT 1'
        ).fetchone()
        return None if row is None else RecordId(_uuid(row[0]))

    def current_client(self) -> ClientId | None:
        """Give the client that the organisation uses now, or None where it has none.

        The current client is the one of the newest record that brought a client, by record
        identifier as latest_client_record chooses it.
        """
        row = self._connection.execute(
            'SELECT "client_id" FROM "storage_client" ORDER BY "id" DESC LIMIT 1'
        ).fetchone()
        return None if row is None else ClientId(row[0])

    def keys_of(self, person: PersonId) -> list[ComputerKeyId]:
        """List the keys of a person's computers that are not revoked, in a fixed order.

        Args:
            person: The person's identifier.

        Returns:
            Each key's fingerprint, sorted.
        """
        rows = self._connection.execute(
            'SELECT "computer_key" FROM "computer_key" WHERE "person" = ? AND "revoked" = 0'
            ' ORDER BY "computer_key"',
            (to_column(person),),
        ).fetchall()
        return [ComputerKeyId(row[0]) for row in rows]

    def roles_in_force(self, person: PersonId, at: dt.datetime) -> frozenset[Role]:
        """List the roles a person holds at an instant.

        A grant holds from its first instant to its last, both included, as the grant's interval
        of instants says; the end stays open while the grant has none. A grant holds no more from
        the instant PACHA withdrew it.

        Args:
            person: The person's identifier.
            at: The instant, from the trusted clock (D-371).

        Returns:
            The roles in force.
        """
        rows = self._connection.execute(
            'SELECT "role", "validity", "removed_at" FROM "role_grant" WHERE "person" = ?',
            (to_column(person),),
        ).fetchall()
        held: set[Role] = set()
        for role, validity, removed_at in rows:
            span = json.loads(validity)
            start = dt.datetime.fromisoformat(span["start"])
            end = None if span["end"] is None else dt.datetime.fromisoformat(span["end"])
            ended = removed_at is not None and dt.datetime.fromisoformat(removed_at) <= at
            if start <= at and (end is None or at <= end) and not ended:
                held.add(Role(role))
        return frozenset(held)


def _uuid(text: str) -> uuid.UUID:
    """Read an identifier's text as the UUID it names."""
    return uuid.UUID(text)
