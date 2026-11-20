"""The handlers that derive the catalogue of individuals from its records (UC-49, D-1056).

An individual, its reference photos and each characteristic of a species' list change only by
records. The handlers keep every version in ``catalogue_version`` and every photo change in
``reference_photo_change``, then derive the rows that the catalogue shows from what they keep:

- The version of an entry that counts follows ``versions.chain_of``: the version whose record
  arrived first wins over a rival that replaces the same version (UC-49 E3.1, D-370).
- A creation counts only when no other individual of the organisation, in any species, took
  its code first (UC-49 E1.1, I-16). A deletion counts only when no sighting and no counting
  answer that arrived named the individual first (UC-49 E2.1). Each is judged once, when its
  record arrives, from the records that arrived before it, so every computer that replays the
  records in arrival order judges alike.
- A photo change counts while the individual's version of its act counts, so the photos of an
  overtaken change leave with it.

Each handler then rebuilds the shown rows of the entry from the kept rows. The rebuilt rows
depend only on what the file keeps, never on the order in which records of one act came, so a
second handing leaves the same rows (C52 of D-1079).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.annotation.domain import RemovalRecord, wording_from_json
from pacha.annotation.versions import CHANGE_ORDER, CatalogueVersion, PhotoChange, chain_of
from pacha.shared_kernel.enumerations import IndividualState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

INDIVIDUAL: Final = "Individual"
CHARACTERISTIC: Final = "Characteristic"
REFERENCE_PHOTO: Final = "ReferencePhoto"

_KEEP_VERSION: Final = (
    "INSERT OR REPLACE INTO catalogue_version"
    " (id, entity, number, supersedes, body, arrived_stamp, counts) VALUES (?, ?, ?, ?, ?, ?, ?)"
)
# An arrived creation that counts and gives another individual the same code, in any species:
# two individuals of one organisation never share a code (I-16).
_CODE_TAKEN: Final = (
    "SELECT 1 FROM catalogue_version WHERE supersedes IS NULL AND counts = 1"
    " AND arrived_stamp IS NOT NULL AND entity != ? AND json_extract(body, '$.code') = ? LIMIT 1"
)
# A sighting of the individual, or an arrived answer that names it and still counts. An answer
# that still waits in one computer's outbox keeps the individual on no computer, so every
# computer judges a deletion alike (UC-49 E2.1, D-1091).
_NAMED: Final = (
    "SELECT EXISTS (SELECT 1 FROM track WHERE individual = ?)"
    " OR EXISTS (SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.named_individual = ? AND a.counted = 1 AND o.arrived_at IS NOT NULL)"
)
_Entry = IndividualId | CharacteristicId
_UPSERT_INDIVIDUAL: Final = (
    "INSERT INTO individual (id, code, description, confirmed, deleted_at, state, last_seen,"
    " sighting_count, species, version, record) VALUES (?, ?, ?, 1, ?, ?, NULL, 0, ?, ?, ?)"
    " ON CONFLICT (id) DO UPDATE SET code = excluded.code, description = excluded.description,"
    " deleted_at = excluded.deleted_at, state = excluded.state, species = excluded.species,"
    " version = excluded.version, record = excluded.record"
)


def _json(value: object) -> str:
    # The column keeps a value in the form that to_column writes: sorted keys, no spaces.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    # A record's body writes each identifier as text; the handler converts it once, here, so
    # the rows below take typed identifiers (C7 of D-1066).
    return uuid.UUID(_text(body, name))


class CatalogueRows:
    """Keeps the versions and photo changes, and rebuilds the rows that the catalogue shows."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection of the subscriber's open transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def keep_version(
        self, record: Record, arrival: ArrivalKey | None, entity: _Entry, *, counts: bool
    ) -> None:
        """Keep one version's row, unless its record arrived and was judged already.

        Args:
            record: The version's record.
            arrival: The record's arrival key, or None while it waits.
            entity: The individual or characteristic that it versions.
            counts: The judgement of its arrival.
        """
        kept = self._connection.execute(
            "SELECT arrived_stamp FROM catalogue_version WHERE id = ?", (str(record.identifier),)
        ).fetchone()
        if kept is not None and kept[0] is not None:
            # An arrival is judged once, against what arrived before it; a second handing
            # meets later arrivals and must not judge it again (C52 of D-1079).
            return
        superseded = record.superseded_record
        self._connection.execute(
            _KEEP_VERSION,
            (
                str(record.identifier),
                str(entity),
                int(str(record.body["version"])),
                None if superseded is None else str(superseded),
                _json(record.body),
                None if arrival is None else to_column(arrival.stamp),
                int(counts),
            ),
        )

    def forget_version(self, record: RecordId) -> None:
        """Delete the row of a version whose record does not count.

        Args:
            record: The version's record.
        """
        self._connection.execute("DELETE FROM catalogue_version WHERE id = ?", (str(record),))

    def chain(self, entity: _Entry) -> list[tuple[CatalogueVersion, dict[str, object]]]:
        """Give the versions of an entry that count, oldest first, each with its body.

        Args:
            entity: The individual or characteristic.

        Returns:
            The chain of ``versions.chain_of`` with each version's body.
        """
        rows = self._connection.execute(
            "SELECT id, number, supersedes, arrived_stamp, counts, body FROM catalogue_version"
            " WHERE entity = ?",
            (str(entity),),
        ).fetchall()
        bodies: dict[RecordId, dict[str, object]] = {}
        versions: list[CatalogueVersion] = []
        for record_text, number, supersedes, stamp, counts, body in rows:
            record = RecordId(uuid.UUID(str(record_text)))
            bodies[record] = json.loads(str(body))
            arrival = (
                None if stamp is None else ArrivalKey(dt.datetime.fromisoformat(str(stamp)), record)
            )
            versions.append(
                CatalogueVersion(
                    record,
                    int(number),
                    None if supersedes is None else RecordId(uuid.UUID(str(supersedes))),
                    arrival,
                    counts=bool(counts),
                )
            )
        return [(version, bodies[version.record]) for version in chain_of(versions)]

    def code_taken(self, individual: IndividualId, code: str) -> bool:
        """Tell whether another individual's creation with this code arrived and counts.

        Args:
            individual: The individual whose code is judged.
            code: Its code.

        Returns:
            True when the code belongs to another individual of the organisation, in any
            species (I-16).
        """
        found = self._connection.execute(_CODE_TAKEN, (str(individual), code)).fetchone()
        return found is not None

    def judge_waiting_creations(self, code: str) -> list[IndividualId]:
        """Hide each waiting creation of a code that another arrived creation took.

        Args:
            code: The code.

        Returns:
            Every individual, of any species, whose creation names this code.
        """
        rows = self._connection.execute(
            "SELECT entity, arrived_stamp FROM catalogue_version WHERE supersedes IS NULL"
            " AND json_extract(body, '$.code') = ?",
            (code,),
        ).fetchall()
        named = sorted({IndividualId(uuid.UUID(str(entity))) for entity, _ in rows}, key=str)
        for entity, stamp in rows:
            if stamp is None:
                individual = IndividualId(uuid.UUID(str(entity)))
                self._connection.execute(
                    "UPDATE catalogue_version SET counts = ? WHERE entity = ?"
                    " AND supersedes IS NULL",
                    (int(not self.code_taken(individual, code)), str(individual)),
                )
        return named

    def is_named(self, individual: IndividualId) -> bool:
        """Tell whether a sighting, or an answer that still counts, names the individual.

        Args:
            individual: The individual.

        Returns:
            True when a track, or a counting answer that arrived, names it (A79, A87, D-286).
        """
        row = self._connection.execute(_NAMED, (str(individual), str(individual))).fetchone()
        return bool(row[0])

    def show_individual(self, individual: IndividualId) -> None:
        """Rebuild the rows of one individual, its characteristics and its photos.

        Args:
            individual: The individual.
        """
        chain = self.chain(individual)
        key = str(individual)
        self._connection.execute(
            "DELETE FROM individual_characteristics WHERE individual = ?", (key,)
        )
        self._connection.execute("DELETE FROM reference_photo WHERE individual = ?", (key,))
        if not chain:
            self._connection.execute("DELETE FROM individual WHERE id = ?", (key,))
            return
        head, body = chain[-1]
        deleted_at = body["deleted_at"]
        state = IndividualState.CONFIRMED if deleted_at is None else IndividualState.DELETED
        self._connection.execute(
            _UPSERT_INDIVIDUAL,
            (
                key,
                body["code"],
                body["description"],
                None if deleted_at is None else str(deleted_at),
                state.value,
                _text(body, "species"),
                head.number,
                str(head.record),
            ),
        )
        characteristics = body["characteristics"]
        if not isinstance(characteristics, list):
            message = f"an individual's record lists its characteristics, not {characteristics!r}"
            raise TypeError(message)
        for characteristic in characteristics:
            self._connection.execute(
                "INSERT INTO individual_characteristics (individual, characteristic) VALUES (?, ?)",
                (key, str(characteristic)),
            )
        self._show_photos(individual, [version.record for version, _ in chain])

    def _show_photos(self, individual: IndividualId, acts: list[RecordId]) -> None:
        position = {str(act): index for index, act in enumerate(acts)}
        # One fixed statement for each act keeps the SQL free of text built at run time.
        changes = [
            (position[act], CHANGE_ORDER[PhotoChange(str(change))], str(record), photo, body)
            for act in position
            for record, photo, change, body in self._connection.execute(
                "SELECT id, photo, change, body FROM reference_photo_change WHERE act = ?", (act,)
            )
        ]
        shown: dict[str, dict[str, object]] = {}
        for _, order, record, photo, body in sorted(changes):
            kept = json.loads(str(body))
            if order == CHANGE_ORDER[PhotoChange.REMOVED]:
                shown.pop(str(photo), None)
            elif order == CHANGE_ORDER[PhotoChange.ADDED] or str(photo) in shown:
                shown[str(photo)] = {**kept, "record": record}
        for photo, kept in sorted(shown.items()):
            self._connection.execute(
                "INSERT INTO reference_photo (id, flank, best, added_at, medium, individual,"
                " record) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    photo,
                    _text(kept, "flank"),
                    int(bool(kept["best"])),
                    _text(kept, "added_at"),
                    _text(kept, "medium"),
                    str(individual),
                    _text(kept, "record"),
                ),
            )

    def show_characteristic(self, characteristic: CharacteristicId) -> None:
        """Rebuild the row of one characteristic from the version that counts.

        Args:
            characteristic: The characteristic.
        """
        chain = self.chain(characteristic)
        if not chain:
            self._connection.execute(
                "DELETE FROM characteristic WHERE id = ?", (str(characteristic),)
            )
            return
        head, body = chain[-1]
        self._connection.execute(
            "INSERT OR REPLACE INTO characteristic (id, wording, species, record)"
            " VALUES (?, ?, ?, ?)",
            (
                str(characteristic),
                to_column(wording_from_json(body["wording"])),
                _text(body, "species"),
                str(head.record),
            ),
        )

    def act_owner(self, act: RecordId) -> IndividualId | None:
        """Name the individual whose version an act made, once the file keeps that version.

        Args:
            act: The record of the individual's version.

        Returns:
            The individual, or None while the version's record has not been handled.
        """
        row = self._connection.execute(
            "SELECT entity FROM catalogue_version WHERE id = ?", (str(act),)
        ).fetchone()
        return None if row is None else IndividualId(uuid.UUID(str(row[0])))


class IndividualHandler:
    """Derives an individual's rows from the records of its versions (UC-49)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version, judge its arrival, and rebuild the individuals it touches.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        individual = IndividualId(_uuid(body, "individual"))
        # I-16 compares only the individuals that hold a code, and Individual.code may be empty.
        code = None if body["code"] is None else str(body["code"])
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            counts = True
            if arrival is not None and record.superseded_record is None:
                counts = code is None or not self._rows.code_taken(individual, code)
            elif arrival is not None and body["deleted_at"] is not None:
                counts = not self._rows.is_named(individual)
            self._rows.keep_version(record, arrival, individual, counts=counts)
        touched = {individual}
        if record.superseded_record is None and code is not None:
            touched.update(self._rows.judge_waiting_creations(code))
        for each in sorted(touched, key=str):
            self._rows.show_individual(each)


class ReferencePhotoHandler:
    """Keeps each change of a reference photo and rebuilds its individual's photos (UC-49)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the photo's change, then rebuild the photos of its individual.

        Args:
            record: The photo's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The version of its act decides whether the change counts.
        body = record.body
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM reference_photo_change WHERE id = ?", (str(record.identifier),)
            )
        else:
            change = PhotoChange.ADDED if record.superseded_record is None else PhotoChange.BEST
            self._connection.execute(
                "INSERT OR REPLACE INTO reference_photo_change (id, photo, act, change, body)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    str(record.identifier),
                    _text(body, "photo"),
                    _text(body, "act"),
                    change.value,
                    _json(body),
                ),
            )
        self._rows.show_individual(IndividualId(_uuid(body, "individual")))


def handle_photo_removal(connection: sqlite3.Connection, record: Record) -> None:
    """Keep or drop the removal of a reference photo, then rebuild its individual's photos.

    The removal handler of the module calls this function for a removal that names the act of
    an individual's version, which only a photo's removal does (RemovalRecord.act).

    Args:
        connection: The connection of the subscriber's open transaction.
        record: The removal's record.
    """
    act = RecordId(_uuid(record.body, "act"))
    removal = RemovalRecord(RecordId(_uuid(record.body, "removed")), act=act)
    if record.verdict is Verdict.NOT_COUNTED:
        connection.execute(
            "DELETE FROM reference_photo_change WHERE id = ?", (str(record.identifier),)
        )
    else:
        connection.execute(
            "INSERT OR REPLACE INTO reference_photo_change (id, photo, act, change, body)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                str(removal.removed),
                str(act),
                PhotoChange.REMOVED.value,
                _json(record.body),
            ),
        )
    rows = CatalogueRows(connection)
    owner = rows.act_owner(act)
    # A removal handled before its act's version waits for that version, whose handler
    # rebuilds the photos with every change of the act.
    if owner is not None:
        rows.show_individual(owner)


class CharacteristicHandler:
    """Derives a characteristic's row from the records of its versions (UC-49 V4)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version and rebuild the characteristic's row.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        characteristic = CharacteristicId(_uuid(record.body, "characteristic"))
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            self._rows.keep_version(record, arrival, characteristic, counts=True)
        self._rows.show_characteristic(characteristic)


CATALOGUE_TABLES: Final = (
    "catalogue_version",
    "reference_photo_change",
    "individual",
    "individual_characteristics",
    "reference_photo",
    "characteristic",
)
"""The tables whose rows the handlers of this file derive from records, every row of each."""
