"""The rows of Synchronisation and membership's own file, as the handlers and the service use them.

The module's file holds the read model of the organisation: its settings, its people, their grants
and keys, and the founding record with its client (D-1050, D-1057). The module's handlers write
these rows from the records, on this computer and on every other. The service reads them to
decide. It writes only what no record carries, a person's full name and contact, which live in
her person files (D-770). Each exchange writes the two as well, from the files that changed
(``person_files``).

Every method runs on the connection that its caller opened, inside the caller's transaction.
"""

# pylint: disable=too-many-lines  # The handlers and the service share these rows, so their statements stay together.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import (
    InterfaceLanguage,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.role_grants import role_grant_at, role_was_given
from pacha.shared_kernel.values import Fingerprint, Interval
from pacha.synchronisation import ended_access, records
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.domain import (
    ComputerKey,
    FoundingRecord,
    Organisation,
    Person,
    RoleGrant,
)
from pacha.synchronisation.person_columns import PERSON_DEFAULTS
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


_PERSON_COLUMNS: Final = (
    'SELECT "id", "full_name", "contact", "display_name", "language", "specialties", "status",'
    ' "anonymised" FROM "person"'
)
# The first person in the order of her identifier, a UUID version 7 that starts with the time.
_PERSON_BY_ID: Final = _PERSON_COLUMNS + ' WHERE "id" = ?'
_PERSON_BY_CONTACT: Final = _PERSON_COLUMNS + ' WHERE "contact" = ? ORDER BY "id" LIMIT 1'
_PERSON_BY_FULL_NAME: Final = _PERSON_COLUMNS + ' WHERE "full_name" = ? ORDER BY "id" LIMIT 1'
# Of the people who hold a display name, the one whose record of it comes first in the record
# series counts (D-933). A person's place is the arrival key of her latest Person record that gave
# a display name and was not refused (D-1091). A record that waits has no place yet, nor has a
# refused one, so its author comes after every person whose record arrived. Two people without a
# place can hold one name, since a coordinator's computer on a network drive shows a newcomer whose
# record waits (UC-44 E2.4). Nothing tells whose record will come first, so the order between them
# means nothing, and a clash asks for arrived records alone. A NULL person to leave out leaves
# nobody out.
_PERSON_BY_DISPLAY_NAME: Final = """\
WITH "name_place" AS (
  SELECT "person", "arrived_at", "record", ROW_NUMBER() OVER (
    PARTITION BY "person" ORDER BY "arrived_at" IS NULL DESC, "arrived_at" DESC, "record" DESC
  ) AS "latest"
  FROM "display_name_record" WHERE "refused" = 0
)
SELECT "person"."id", "full_name", "contact", "display_name", "language", "specialties",
  "status", "anonymised"
FROM "person" LEFT JOIN "name_place"
  ON "name_place"."person" = "person"."id" AND "name_place"."latest" = 1
WHERE "display_name" = :display_name AND "person"."id" IS NOT :other_than
  AND ("name_place"."arrived_at" IS NOT NULL OR NOT :arrived_only)
ORDER BY "name_place"."arrived_at" IS NULL, "name_place"."arrived_at", "name_place"."record",
  "person"."id"
LIMIT 1
"""
# The acts that change a person's access, among the records that arrived and count: a grant's
# removal, a status set to Inactive and a revocation of one of her keys (UC-36 E12.2). The latest
# by arrival comes first, as every computer orders arrivals (D-694, D-1091).
_LATEST_ACCESS_ACT: Final = """\
SELECT "type", "author", "arrived_at" FROM "record"
WHERE "verdict" = :counts AND (
  ("type" = :grant AND json_extract("body", '$.person') = :person
    AND json_extract("body", '$.removed_at') IS NOT NULL)
  OR ("type" = :status AND json_extract("body", '$.person') = :person
    AND json_extract("body", '$.status') = :inactive)
  OR ("type" = :revocation AND json_extract("body", '$.computer_key') IN (
    SELECT "computer_key" FROM "computer_key" WHERE "person" = :person))
)
ORDER BY "arrived_at" DESC, "identifier" DESC LIMIT 1
"""

# The active people whom no grant ever names, each with the author of the first counted Person
# record that names a language, by arrival, or NULL when none counts. The record that creates a
# person always names one, so the first such record created her. A coordinator's later change names
# none, and it can count while the sign-up itself still waits on a network drive (UC-44 E2.4). A
# grant later withdrawn still shows that a coordinator accepted her, and a record that does not
# count changes nothing (D-370).
_UNGRANTED_PEOPLE: Final = """\
SELECT "person"."id", (
  SELECT "author" FROM "record"
  WHERE "verdict" = :counts AND "type" = :person_type
    AND json_extract("body", '$.person') = "person"."id"
    AND json_extract("body", '$.language') IS NOT NULL
  ORDER BY "arrived_at", "identifier" LIMIT 1
) FROM "person"
WHERE "status" = :active
AND NOT EXISTS (SELECT 1 FROM "role_grant" WHERE "role_grant"."person" = "person"."id")
ORDER BY "person"."id"
"""


@dataclass(frozen=True, slots=True)
class ArrivedAct:
    """A record that arrived, as a query of people and their computers shows it.

    Attributes:
        type: The record's type, such as «ComputerKeyRevocation».
        author: The author in the record's envelope (D-580).
        arrived_at: The later notary stamp of the file that carried it (D-371).
    """

    type: str
    author: PersonId
    arrived_at: dt.datetime


# pylint: disable-next=too-many-public-methods  # One method for each read or write of a table.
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

    def put_default_licences(self, data_licence: str | None, media_licence: str | None) -> None:
        """Set the organisation's two default licences, which every later export starts with.

        A local store holds one organisation (D-776), so the statement names none; before the
        organisation's row exists, it changes nothing.

        Args:
            data_licence: The licence of the data, or None for none.
            media_licence: The licence of the media files, or None for none.
        """
        self._connection.execute(
            'UPDATE "organisation" SET "default_data_licence" = ?, "default_media_licence" = ?',
            (data_licence, media_licence),
        )

    def put_person(self, body: records.PersonBody) -> None:
        """Write the person, or change what the record changes and leave the rest as it is.

        A record that names no value for an attribute leaves it alone, so a status change never
        restores a display name that the person wrote later. Her full name and contact come from
        her person files, so a repeat leaves them as they are (D-770).

        An anonymised person keeps no full name, contact or display name, whichever record comes
        later, since anonymising cannot be undone (UC-36 main-update.2). Her row also forgets which
        versions of her person files this computer read. When the arrival check refuses the act, the
        next exchange therefore reads the files again and gives both back (D-370). A deleted person
        gets no row again: a record of hers that arrives after her removal changes nothing (D-228).

        Args:
            body: The body of a Person record.
        """
        if self.is_removed(body.person):
            return
        if body.anonymised:
            ended_access.EndedAccess(self._connection).keep_account(body.person)
        language = body.language
        specialties = None if body.specialties is None else to_column(body.specialties)
        status = None if body.status is None else to_column(body.status)
        self._connection.execute(
            'INSERT INTO "person" ("id", "status", "anonymised", "display_name", "language",'
            ' "awaiting_role", "specialties", "organisation")'
            " VALUES (:id, COALESCE(:status, :initial_status), :anonymised,"
            " CASE WHEN :anonymised = 1 THEN NULL ELSE :display_name END,"
            " COALESCE(:language, :initial_language), 0,"
            " COALESCE(:specialties, :initial_specialties), :organisation)"
            ' ON CONFLICT("id") DO UPDATE SET'
            ' "display_name" = CASE WHEN :anonymised = 1 OR "anonymised" = 1 THEN NULL'
            ' ELSE COALESCE(:display_name, "display_name") END,'
            ' "full_name" = CASE WHEN :anonymised = 1 THEN NULL ELSE "full_name" END,'
            ' "contact" = CASE WHEN :anonymised = 1 THEN NULL ELSE "contact" END,'
            ' "names_version" = CASE WHEN :anonymised = 1 THEN NULL ELSE "names_version" END,'
            ' "contact_version" = CASE WHEN :anonymised = 1 THEN NULL ELSE "contact_version" END,'
            ' "anonymised" = MAX("anonymised", :anonymised),'
            ' "language" = COALESCE(:language, "language"),'
            ' "specialties" = COALESCE(:specialties, "specialties"),'
            ' "status" = COALESCE(:status, "status"),'
            ' "organisation" = :organisation',
            {
                "id": to_column(body.person),
                "anonymised": 1 if body.anonymised else 0,
                "status": status,
                "initial_status": PERSON_DEFAULTS["status"],
                "display_name": body.display_name,
                "language": None if language is None else to_column(language),
                "initial_language": PERSON_DEFAULTS["language"],
                "specialties": specialties,
                "initial_specialties": PERSON_DEFAULTS["specialties"],
                "organisation": to_column(body.organisation),
            },
        )

    def put_role_grant(
        self,
        record: RecordId,
        body: records.RoleGrantBody,
        superseded: RecordId | None = None,
    ) -> None:
        """Write a grant under the identifier of the record that gave it, or withdraw a grant.

        A record that carries a removal and supersedes the record of a grant withdraws that grant
        and leaves its other columns as they are (D-265). Every other record gives a grant.

        Args:
            record: The identifier of the RoleGrant record.
            body: The record's body.
            superseded: The record that this one supersedes, if any.
        """
        if superseded is not None and body.removed_at is not None:
            self._connection.execute(
                'UPDATE "role_grant" SET "removed_at" = ?, "state" = ? WHERE "id" = ?',
                (
                    to_column(body.removed_at),
                    to_column(RoleGrantState.WITHDRAWN),
                    to_column(superseded),
                ),
            )
            return
        self._connection.execute(
            'INSERT OR REPLACE INTO "role_grant" ("id", "role", "validity", "removed_at",'
            ' "escalation_days", "review_batch_days", "state", "person")'
            " VALUES (?, ?, ?, NULL, ?, ?, ?, ?)",
            (
                to_column(record),
                to_column(body.role),
                to_column(Interval(body.valid_from, body.valid_to)),
                body.escalation_days,
                body.review_batch_days,
                to_column(RoleGrantState.GRANTED),
                to_column(body.person),
            ),
        )

    def put_person_removal(self, body: records.PersonRemovalBody) -> None:
        """Remove the person's row and keep the removal, which names her (D-228).

        A person is removed once, so the removal's row takes her identifier, and get_person_removal
        finds it by her. Her grants stay, so that query can tell which folders her roles held. A
        repeat finds no row to remove and keeps the same removal (C52 of D-1079).

        Args:
            body: The body of a PersonRemoval record.
        """
        ended_access.EndedAccess(self._connection).keep_account(body.person)
        person = to_column(body.person)
        self._connection.execute(
            'INSERT OR IGNORE INTO "person_removal" ("id") VALUES (?)', (person,)
        )
        self._connection.execute('DELETE FROM "person" WHERE "id" = ?', (person,))

    def put_blanking_act(self, record: RecordId, body: records.BlankingActBody) -> None:
        """Keep the blanking act, which names the person whose display name it blanks.

        Args:
            record: The identifier of the BlankingAct record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT OR IGNORE INTO "blanking_act" ("id", "person") VALUES (?, ?)',
            (to_column(record), to_column(body.person)),
        )

    def blank_display_name(self, person: PersonId) -> None:
        """Blank the display name of a person's Person records kept here.

        The kept records lose the text of the display name and keep every other field, as each
        computer does with its copy of the record series (D-933, D-953). A repeat finds no text
        left to blank.

        Args:
            person: The person whom a BlankingAct names.
        """
        self._connection.execute(
            'UPDATE "record" SET "body" = json_set("body", \'$.display_name\', NULL)'
            ' WHERE "type" = ? AND json_extract("body", \'$.person\') = ?'
            " AND json_extract(\"body\", '$.display_name') IS NOT NULL",
            (records.PERSON, to_column(person)),
        )

    def put_computer_key_registration(
        self, record: RecordId, body: records.ComputerKeyRegistrationBody
    ) -> None:
        """Write the key that a registration record gives, under an identifier derived from it.

        A repeat leaves the row as it is, so a revocation that came between two handlings stays.

        Args:
            record: The identifier of the ComputerKeyRegistration record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT INTO "computer_key" ("id", "person", "computer", "computer_key", "revoked")'
            ' VALUES (?, ?, ?, ?, 0) ON CONFLICT("id") DO NOTHING',
            (
                to_column(derived_identifier(record, "computer key")),
                to_column(body.person),
                to_column(body.computer),
                body.computer_key,
            ),
        )

    def put_computer_key_revocation(self, record: RecordId) -> None:
        """Keep a revocation under its record's identifier; a repeat writes the same row.

        Args:
            record: The identifier of the ComputerKeyRevocation record.
        """
        self._connection.execute(
            'INSERT INTO "computer_key_revocation" ("id") VALUES (?) ON CONFLICT("id") DO NOTHING',
            (to_column(record),),
        )

    def mark_key_revoked(self, computer_key: ComputerKeyId) -> None:
        """Mark a key revoked, so that the readers of unrevoked keys pass over it.

        Once the key is marked, keys_of and people_with_keys leave it out, and a coordinator can
        no longer countersign or reject a registration with it. The function this_computer
        passes over it too, unless it is the founder's first key, which that function tries
        whatever its mark. Two readers still return the key: every_key_of, because a deletion
        counts every key a person ever registered (UC-36 E2), and key_of_computer, which gives
        the key with its mark. A repeat writes the same mark (C52 of D-1079).

        Args:
            computer_key: The key's fingerprint.
        """
        self._connection.execute(
            'UPDATE "computer_key" SET "revoked" = 1 WHERE "computer_key" = ?', (computer_key,)
        )

    def put_founding(
        self,
        record: RecordId,
        body: records.FoundingBody,
        fingerprint: Fingerprint | None = None,
    ) -> None:
        """Write the founding record and the rows it gives.

        The record gives the first key, the spare key, the join code and the client. Its
        fingerprint goes with it, since the join code carries it and the line that it covers is
        out of reach once the record's file is sent (D-772, D-1092).

        Each row but the client's has an identifier derived from the record's, so a repeat or a
        replay writes the same rows (C52 of D-1079). The client's row takes the record's own
        identifier, so that the client of the newest record is the current one.

        Args:
            record: The identifier of the FoundingRecord record.
            body: The record's body.
            fingerprint: The fingerprint of the record's line; None where the caller has none, as
                in a test of the other rows.
        """
        connection = self._connection
        join_code = str(derived_identifier(record, "join code")) if body.join_code else None
        client = body.client
        connection.execute(
            'INSERT OR REPLACE INTO "founding_record" ("id", "organisation", "computer_key",'
            ' "spare_key", "join_code", "client", "fingerprint") VALUES (?, ?, ?, ?, ?, ?, ?)',
            (
                to_column(record),
                to_column(body.organisation),
                body.computer_key,
                body.spare_key,
                join_code,
                None if client is None else client.client_id,
                fingerprint,
            ),
        )
        # A repeat leaves the key's row as it is, so a revocation of the founder's first key
        # that came between two handlings stays (D-603).
        connection.execute(
            'INSERT INTO "computer_key" ("id", "person", "computer", "computer_key",'
            ' "revoked") VALUES (?, ?, ?, ?, 0) ON CONFLICT("id") DO NOTHING',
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
            ClientRows(connection).put(record, client)

    def put_client_record(self, record: RecordId, body: records.ClientRecordBody) -> None:
        """Write a client record and the client it brings.

        Args:
            record: The identifier of the ClientRecord record.
            body: The record's body.
        """
        self._connection.execute(
            'INSERT OR REPLACE INTO "client_record" ("id") VALUES (?)', (to_column(record),)
        )
        ClientRows(self._connection).put(record, body.client)

    # -- The one row that no record gives ---------------------------------------------------

    def put_person_names(
        self, person: PersonId, full_name: str | None, contact: str | None
    ) -> None:
        """Keep the person's full name and contact, which no record carries (D-770).

        Args:
            person: The person's identifier.
            full_name: Her full name; None while no file has given it.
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

    def keep_full_name(self, person: PersonId, full_name: str) -> None:
        """Keep the person's full name and leave her contact as it is.

        The full name comes from her person file in the shared folder, at her own sign-up or at an
        exchange. Her contact stays in the coordinators' folder, which only a coordinator's computer
        opens (D-770).

        Args:
            person: The person's identifier.
            full_name: Her full name.

        Raises:
            LookupError: When no row of that person exists.
        """
        changed = self._connection.execute(
            'UPDATE "person" SET "full_name" = ? WHERE "id" = ?', (full_name, to_column(person))
        ).rowcount
        if changed != 1:
            message = f"no person {person} exists to keep her full name"
            raise LookupError(message)

    # -- Reads ------------------------------------------------------------------------------

    def organisation(self) -> Organisation | None:
        """Read the organisation of this store with its identifier and name, or None.

        The other settings keep their starting values here; the tasks that read a setting load it.
        """
        row = self._connection.execute('SELECT "id", "name" FROM "organisation"').fetchone()
        return None if row is None else Organisation(OrganisationId(_uuid(row[0])), row[1])

    def person(self, person: PersonId) -> Person | None:
        """Read a person with her grants, or None when no row of that person exists.

        Args:
            person: The person's identifier.
        """
        return self._read_one(_PERSON_BY_ID, (to_column(person),))

    def person_by_contact(self, contact: str) -> Person | None:
        """Read the person whose contact this computer holds and that equals the given one.

        Args:
            contact: The contact as it was written.
        """
        return self._read_one(_PERSON_BY_CONTACT, (contact,))

    def person_with_display_name(
        self, display_name: str, *, other_than: PersonId | None = None, arrived_only: bool = False
    ) -> Person | None:
        """Read the person who uses a display name and whose record of it counts first, or None.

        Of two people who hold the name, the one whose record of it comes first in the record
        series counts, on every computer alike (D-933, UC-44 E13.1).

        Args:
            display_name: The display name as it was written.
            other_than: A person to leave out, such as the one who asks for the name; None leaves
                nobody out.
            arrived_only: Whether to leave out each person whose record of the name still waits.
        """
        other = None if other_than is None else to_column(other_than)
        return self._read_one(
            _PERSON_BY_DISPLAY_NAME,
            {"display_name": display_name, "other_than": other, "arrived_only": arrived_only},
        )

    def is_removed(self, person: PersonId) -> bool:
        """Tell whether a coordinator deleted the person (D-228).

        Args:
            person: The person's identifier.
        """
        row = self._connection.execute(
            'SELECT 1 FROM "person_removal" WHERE "id" = ?', (to_column(person),)
        ).fetchone()
        return row is not None

    def records_signed_by(self, person: PersonId) -> list[Record]:
        """List the records kept here whose author is the person, in the order of their identifiers.

        The exchange keeps a row for each record that arrives, whatever its type and its verdict.
        A record that failed the arrival check still points at her, since a coordinator may count
        it later (D-370).

        Args:
            person: The person's identifier.

        Returns:
            The records, each with its verdict and reason.
        """
        rows = self._connection.execute(
            'SELECT "identifier", "type", "version", "author", "key", "time",'
            ' "superseded_record", "body", "verdict", "reason" FROM "record"'
            ' WHERE "author" = ? ORDER BY "identifier"',
            (to_column(person),),
        ).fetchall()
        return [
            Record.model_validate_json(
                json.dumps(
                    {
                        "identifier": row[0],
                        "type": row[1],
                        "version": row[2],
                        "author": row[3],
                        "key": row[4],
                        "time": row[5],
                        "superseded_record": row[6],
                        "body": json.loads(row[7]),
                        "verdict": row[8],
                        "reason": row[9],
                    }
                )
            )
            for row in rows
        ]

    def active_coordinators(self, at: dt.datetime) -> set[Person]:
        """Read the people who are active and hold the coordinator role at an instant.

        Args:
            at: The instant, from the trusted clock (D-371).
        """
        ids = self._connection.execute(
            'SELECT "id" FROM "person" WHERE "status" = ?', (to_column(PersonStatus.ACTIVE),)
        ).fetchall()
        found = (self.person(PersonId(_uuid(row[0]))) for row in ids)
        return {
            person
            for person in found
            if person is not None and Role.COORDINATOR in self.roles_in_force(person.id, at)
        }

    def person_by_full_name(self, full_name: str) -> Person | None:
        """Read the first person, in the order of her identifier, whose full name is the given one.

        Args:
            full_name: The full name as it was written.
        """
        return self._read_one(_PERSON_BY_FULL_NAME, (full_name,))

    def people(self) -> list[Person]:
        """Read every person of the organisation with her grants, in the order of her identifier."""
        rows = self._connection.execute('SELECT "id" FROM "person" ORDER BY "id"').fetchall()
        found = (self.person(PersonId(_uuid(row[0]))) for row in rows)
        return [person for person in found if person is not None]

    def awaiting_role(self, waiting_authors: Mapping[PersonId, PersonId]) -> list[PersonId]:
        """List the active members who await a role and whom no coordinator invited (UC-44 E2).

        Such a member signed up through the shared folder alone, so the Person record that made
        her known is her own, and no grant has named her since. A coordinator who records a
        person writes that record herself (UC-36 main-create). The counted records come first, by
        arrival. The records that still wait follow, since each arrives later, so a person
        recorded here stays out of the report while her record waits (D-597). A member with
        neither record awaits a role too, since nothing shows that a coordinator recorded her.

        Args:
            waiting_authors: The author of the Person record that made each person known among the
                records that still wait on this computer, by the person.

        Returns:
            Each such member, in the order of her identifier.
        """
        rows = self._connection.execute(
            _UNGRANTED_PEOPLE,
            {
                "active": to_column(PersonStatus.ACTIVE),
                "counts": Verdict.COUNTS.value,
                "person_type": records.PERSON,
            },
        ).fetchall()
        awaiting: list[PersonId] = []
        for column, counted_author in rows:
            person = PersonId(_uuid(column))
            first_author = (
                waiting_authors.get(person, person)
                if counted_author is None
                else PersonId(_uuid(counted_author))
            )
            if first_author == person:
                awaiting.append(person)
        return awaiting

    def computer_keys_of(self, person: PersonId) -> list[ComputerKey]:
        """List the keys of every computer a person registered, revoked ones included.

        Args:
            person: The person's identifier.

        Returns:
            Each key with its mark, in the order of the computer's identifier, which starts with
            the instant its key was made.
        """
        rows = self._connection.execute(
            'SELECT "computer", "computer_key", "revoked" FROM "computer_key" WHERE "person" = ?'
            ' ORDER BY "computer"',
            (to_column(person),),
        ).fetchall()
        return [
            ComputerKey.stored(
                person, ComputerId(_uuid(row[0])), ComputerKeyId(row[1]), revoked=bool(row[2])
            )
            for row in rows
        ]

    def last_arrival_of_key(self, computer_key: ComputerKeyId) -> dt.datetime | None:
        """Give the arrival of the latest record file that a key signed, or None before its first.

        Each arrived record keeps the later notary stamp of its file (D-371), so the latest
        stamp among the key's records is the arrival of its latest file.

        Args:
            computer_key: The key's fingerprint.
        """
        row = self._connection.execute(
            'SELECT MAX("arrived_at") FROM "record" WHERE "key" = ?', (computer_key,)
        ).fetchone()
        return None if row[0] is None else dt.datetime.fromisoformat(row[0])

    def arrived_revocation(self, computer_key: ComputerKeyId) -> ArrivedAct | None:
        """Give the first revocation of a key that arrived and counts, or None.

        Args:
            computer_key: The key's fingerprint.
        """
        row = self._connection.execute(
            'SELECT "type", "author", "arrived_at" FROM "record" WHERE "type" = ?'
            ' AND "verdict" = ? AND json_extract("body", \'$.computer_key\') = ?'
            ' ORDER BY "arrived_at", "identifier" LIMIT 1',
            (records.COMPUTER_KEY_REVOCATION, Verdict.COUNTS.value, computer_key),
        ).fetchone()
        return None if row is None else _arrived_act(row)

    def latest_access_act(self, person: PersonId) -> ArrivedAct | None:
        """Give the latest act that arrived, counts and changed the person's access, or None.

        Three acts change her access (UC-36 E12.2): a record that removes one of her grants, a
        Person record that sets her inactive and the revocation of one of her keys.

        Args:
            person: The person's identifier.
        """
        row = self._connection.execute(
            _LATEST_ACCESS_ACT,
            {
                "person": to_column(person),
                "counts": Verdict.COUNTS.value,
                "grant": records.ROLE_GRANT,
                "status": records.PERSON,
                "inactive": to_column(PersonStatus.INACTIVE),
                "revocation": records.COMPUTER_KEY_REVOCATION,
            },
        ).fetchone()
        return None if row is None else _arrived_act(row)

    def envelope_of(self, record: RecordId) -> tuple[PersonId, dt.datetime] | None:
        """Give the author and the time of an arrived record, or None while it has not arrived.

        Args:
            record: The record's identifier.
        """
        row = self._connection.execute(
            'SELECT "author", "time" FROM "record" WHERE "identifier" = ?', (to_column(record),)
        ).fetchone()
        return None if row is None else (PersonId(_uuid(row[0])), dt.datetime.fromisoformat(row[1]))

    def arrived_removal_time(self, person: PersonId) -> dt.datetime | None:
        """Give the time in the envelope of the first removal of a person that arrived and counts.

        A deletion keeps her grants (``put_person_removal``), so ``roles_in_force`` at this time
        gives the roles she held when she was deleted (D-955).

        Args:
            person: The person's identifier.

        Returns:
            The time, or None while no removal of her has arrived.
        """
        row = self._connection.execute(
            'SELECT "time" FROM "record" WHERE "type" = ? AND "verdict" = ?'
            " AND json_extract(\"body\", '$.person') = ?"
            ' ORDER BY "arrived_at", "identifier" LIMIT 1',
            (records.PERSON_REMOVAL, Verdict.COUNTS.value, to_column(person)),
        ).fetchone()
        return None if row is None else dt.datetime.fromisoformat(row[0])

    def people_with_keys(self) -> frozenset[tuple[PersonId, ComputerKeyId]]:
        """List every person's keys that are not revoked, each as the person and its fingerprint."""
        rows = self._connection.execute(
            'SELECT "person", "computer_key" FROM "computer_key" WHERE "revoked" = 0'
        ).fetchall()
        return frozenset((PersonId(_uuid(row[0])), ComputerKeyId(row[1])) for row in rows)

    def _read_one(
        self, query: str, arguments: tuple[object, ...] | Mapping[str, object]
    ) -> Person | None:
        """Read the first person that a query selects, with her grants."""
        row = self._connection.execute(query, arguments).fetchone()
        organisation = self.organisation()
        if row is None or organisation is None:
            return None
        identifier = PersonId(_uuid(row[0]))
        person = Person.restore(
            identifier,
            full_name=row[1],
            contact=row[2],
            display_name=row[3],
            language=InterfaceLanguage(row[4]),
            organisation=organisation,
            specialties=frozenset(TaxonomicGroupId(_uuid(item)) for item in json.loads(row[5])),
            status=PersonStatus(row[6]),
            anonymised=bool(row[7]),
            role_grants=[],
        )
        person.role_grants.extend(self._grants_of(person))
        return person

    def _grants_of(self, person: Person) -> list[RoleGrant]:
        """Read a person's grants in the order of their records, removed ones included."""
        rows = self._connection.execute(
            'SELECT "id", "role", "validity", "removed_at", "escalation_days",'
            ' "review_batch_days", "state" FROM "role_grant" WHERE "person" = ? ORDER BY "id"',
            (to_column(person.id),),
        ).fetchall()
        grants = []
        for identifier, role, validity, removed_at, escalation, review, state in rows:
            span = json.loads(validity)
            grants.append(
                RoleGrant.restore(
                    RecordId(_uuid(identifier)),
                    Role(role),
                    Interval(
                        dt.datetime.fromisoformat(span["start"]),
                        None if span["end"] is None else dt.datetime.fromisoformat(span["end"]),
                    ),
                    person,
                    escalation_days=escalation,
                    review_batch_days=review,
                    removed_at=None
                    if removed_at is None
                    else dt.datetime.fromisoformat(removed_at),
                    state=RoleGrantState(state),
                )
            )
        return grants

    def organisation_id(self) -> OrganisationId | None:
        """Give the identifier of the organisation of this store, or None before founding."""
        row = self._connection.execute('SELECT "id" FROM "organisation"').fetchone()
        return None if row is None else OrganisationId(_uuid(row[0]))

    def organisation_named(self, name: str) -> Organisation | None:
        """Read the organisation of this store when its name is the given one.

        The result holds the identifier and the name. No query that uses it needs the settings of
        the stored row, so the object carries the starting ones.

        Args:
            name: The organisation's name, compared as written.

        Returns:
            The organisation, or None when the store holds none of that name.
        """
        row = self._connection.execute(
            'SELECT "id", "name" FROM "organisation" WHERE "name" = ?', (name,)
        ).fetchone()
        return None if row is None else Organisation(OrganisationId(_uuid(row[0])), row[1])

    def founding_fingerprint(self) -> Fingerprint | None:
        """Give the fingerprint of the founding record, or None before founding."""
        row = self._connection.execute('SELECT "fingerprint" FROM "founding_record"').fetchone()
        return None if row is None or row[0] is None else Fingerprint(row[0])

    def person_count(self) -> int:
        """Count the people of the organisation, the founder included."""
        row = self._connection.execute('SELECT COUNT(*) FROM "person"').fetchone()
        return int(row[0])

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

    def every_key_of(self, person: PersonId) -> frozenset[ComputerKeyId]:
        """List the keys of every computer a person ever registered, revoked ones included.

        Args:
            person: The person's identifier.

        Returns:
            Each key's fingerprint.
        """
        rows = self._connection.execute(
            'SELECT "computer_key" FROM "computer_key" WHERE "person" = ?', (to_column(person),)
        ).fetchall()
        return frozenset(ComputerKeyId(row[0]) for row in rows)

    def key_of_computer(self, person: PersonId, computer: ComputerId) -> ComputerKey | None:
        """Give the key of one of a person's computers, revoked or not.

        Each key that a computer makes takes a new computer identifier, so the pair names one key
        at most (D-361).

        Args:
            person: The person's identifier.
            computer: The computer's identifier.

        Returns:
            The key, known by its fingerprint alone, or None when no row pairs the two.
        """
        row = self._connection.execute(
            'SELECT "computer_key", "revoked" FROM "computer_key"'
            ' WHERE "person" = ? AND "computer" = ?',
            (to_column(person), to_column(computer)),
        ).fetchone()
        if row is None:
            return None
        return ComputerKey.stored(person, computer, ComputerKeyId(row[0]), revoked=bool(row[1]))

    def roles_in_force(
        self, person: PersonId, at: dt.datetime, *, arrived_only: bool = False
    ) -> frozenset[Role]:
        """List the roles a person holds at an instant.

        The kernel's ``role_grant_at`` decides each grant, so these rows and the people view
        apply one rule: a grant holds from the second of its first instant to its last instant,
        and no more from the instant a coordinator removed it (D-278, D-1114).

        Args:
            person: The person's identifier.
            at: The instant, from the trusted clock (D-371).
            arrived_only: Whether to leave out each grant whose record still waits or does not
                count. A coordinator's computer writes the grant's row as she acts, and a folder
                is shared only once the act passed the arrival check (D-370, D-896).

        Returns:
            The roles in force.
        """
        spans = self._role_spans_of(person, arrived_only=arrived_only)
        return frozenset(
            role for role, held, removed in spans if role_grant_at(held, removed, at).in_force
        )

    def roles_given_by(self, person: PersonId, by: dt.datetime) -> frozenset[Role]:
        """List the roles that a person held at an instant or earlier, whatever ended them since.

        Args:
            person: The person's identifier.
            by: The instant.

        Returns:
            Those roles; a deletion leaves the person's grants, so hers come too (D-228).
        """
        spans = self._role_spans_of(person)
        return frozenset(
            role for role, held, removed in spans if role_was_given(held.start, removed, by)
        )

    def _role_spans_of(
        self, person: PersonId, *, arrived_only: bool = False
    ) -> Iterator[tuple[Role, Interval[dt.datetime], dt.datetime | None]]:
        """Read each grant of a person: its role, its validity and the instant of its removal."""
        rows = self._connection.execute(
            'SELECT "role", "validity", "removed_at" FROM "role_grant" WHERE "person" = :person'
            ' AND (NOT :arrived_only OR EXISTS (SELECT 1 FROM "record"'
            ' WHERE "record"."id" = "role_grant"."id" AND "record"."verdict" = :counts))',
            {
                "person": to_column(person),
                "arrived_only": arrived_only,
                "counts": Verdict.COUNTS.value,
            },
        ).fetchall()
        for role, validity, removed_at in rows:
            span = json.loads(validity)
            start = dt.datetime.fromisoformat(span["start"])
            end = None if span["end"] is None else dt.datetime.fromisoformat(span["end"])
            removal = None if removed_at is None else dt.datetime.fromisoformat(removed_at)
            yield Role(role), Interval(start, end), removal


def _uuid(text: str) -> uuid.UUID:
    """Read an identifier's text as the UUID it names."""
    return uuid.UUID(text)


def _arrived_act(row: tuple[str, str, str]) -> ArrivedAct:
    """Read the type, the author and the arrival of a record's row."""
    return ArrivedAct(row[0], PersonId(_uuid(row[1])), dt.datetime.fromisoformat(row[2]))
