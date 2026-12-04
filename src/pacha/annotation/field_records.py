"""The handlers that derive the observation fields and their values from records (UC-43, D-1056).

A field, a value and a number field's setting are each their own record, and each change is a
new record that supersedes the version it replaces, so the history keeps every earlier version
(D-265, D-580). The handlers keep every version in ``field_version`` and derive the rows that the
module shows from what they keep:

- Of two versions that replace the same version, the one whose record arrived first counts, and
  the other stays in the history marked not counted (D-370, UC-43 E10). A field that PACHA gave
  the organisation has no record of its own and an identifier that no record can name, so its
  first change names no version that it replaces, and its body says version 2.
- A creation counts only when no other field that arrived and counts holds its name first,
  whatever the capitals and in any language (UC-43 E1.1, I-72), and, for the individual field,
  only when no other individual field arrived first (I-50). The judgement happens once, when the
  record arrives, from the records that arrived before it, so every computer that replays the
  records in arrival order judges alike.
- A record of one act reaches a handler in any order, since the records of one file share a
  stamp. No handler therefore waits for another record of its act: each rebuilds the field's
  rows from every version the file keeps.

Each handler then rebuilds the rows of the field from the versions that count. The rebuilt rows
depend only on what the file keeps, so a second handing leaves the same rows (C52 of D-1079).
"""

# pylint: disable=duplicate-code  # The catalogue and the fields keep their versions in tables of one shape.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.annotation.domain import (
    FieldValue,
    NumberFieldSetting,
    ObservationField,
    wording_from_json,
)
from pacha.annotation.field_rules import holds_name, names_of
from pacha.annotation.versions import CatalogueVersion, chain_of
from pacha.shared_kernel.enumerations import FieldKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval, MultilingualText

_GIVEN_VERSION: Final = 5
OBSERVATION_FIELD: Final = ObservationField.record_type
FIELD_VALUE: Final = FieldValue.record_type
NUMBER_FIELD_SETTING: Final = NumberFieldSetting.record_type

_KEEP_VERSION: Final = (
    "INSERT OR REPLACE INTO field_version"
    " (id, entity, record_type, number, supersedes, body, arrived_stamp, counts)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
# The field row keeps the columns that other modules and tasks own (fixed, model_on, the Camtrap
# DP column and the models) as they are, so a new version of the field never touches them.
_UPSERT_FIELD: Final = (
    "INSERT INTO observation_field (id, name, description, kind, several_values,"
    " answer_granularity, level_of_measurement, fixed, retired, readers, model_on, camtrap_column,"
    " has_standard_column, models, organisation)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, NULL, 0, '[]', ?)"
    " ON CONFLICT (id) DO UPDATE SET name = excluded.name, description = excluded.description,"
    " retired = excluded.retired, readers = excluded.readers"
)
_UPSERT_VALUE: Final = (
    "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term, added_at, retired,"
    " field, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
    " ON CONFLICT (id) DO UPDATE SET name = excluded.name, definition = excluded.definition,"
    " shown_first = excluded.shown_first, camtrap_term = excluded.camtrap_term,"
    " retired = excluded.retired, position = excluded.position"
)
_VERSIONS_OF: Final = (
    "SELECT id, number, supersedes, arrived_stamp, counts, body FROM field_version WHERE entity = ?"
)
_ARRIVED_CREATIONS: Final = (
    "SELECT DISTINCT entity FROM field_version WHERE record_type = ? AND number = 1"
    " AND supersedes IS NULL AND arrived_stamp IS NOT NULL AND counts = 1 AND entity != ?"
)
_VERSIONS_OF_FIELD: Final = (
    "SELECT entity, id, number, supersedes, arrived_stamp, counts, body FROM field_version"
    " WHERE record_type = ? AND json_extract(body, '$.field') = ?"
)


def is_given(entity: uuid.UUID) -> bool:
    """Tell whether PACHA gave the field or value to its organisation, which no record created.

    PACHA derives the identifier of each default field and value from the founding record, as a
    UUID of version 5, and every record's identifier is a UUID of version 7 (D-580). The first
    change of a given entity therefore names no record that it replaces, and its body's version
    is 2.

    Args:
        entity: The field, value or setting.

    Returns:
        True for a default field or value.
    """
    return entity.version == _GIVEN_VERSION


def _is_creation(record: Record) -> bool:
    # A creation is the first version of an entity that a record made: it replaces nothing and
    # its body says version 1. The first change of a given entity replaces nothing either, but
    # its body says version 2.
    return record.superseded_record is None and int(str(record.body.get("version", 1))) == 1


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    # A record's body writes each identifier as text; the handler converts it once, here.
    return uuid.UUID(str(body[name]))


def _json(value: object) -> str:
    # The column keeps a value in the form that to_column writes: sorted keys, no spaces.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _optional_wording(body: Mapping[str, object], name: str) -> str | None:
    written = body[name]
    return None if written is None else str(to_column(wording_from_json(written)))


def _number(body: Mapping[str, object], name: str) -> float:
    written = body[name]
    if not isinstance(written, int | float):
        message = f"a record body holds a number for {name}, not {written!r}"
        raise TypeError(message)
    return float(written)


def _chain_of_rows(
    rows: Sequence[Sequence[object]], *, arrived_only: bool
) -> list[tuple[CatalogueVersion, dict[str, object]]]:
    # Each row holds id, number, supersedes, arrived_stamp, counts and body, as _VERSIONS_OF reads.
    bodies: dict[RecordId, dict[str, object]] = {}
    versions: list[CatalogueVersion] = []
    for record_text, number, supersedes, stamp, counts, body in rows:
        if arrived_only and stamp is None:
            continue
        record = RecordId(uuid.UUID(str(record_text)))
        bodies[record] = json.loads(str(body))
        arrival = (
            None if stamp is None else ArrivalKey(dt.datetime.fromisoformat(str(stamp)), record)
        )
        versions.append(
            CatalogueVersion(
                record,
                int(str(number)),
                None if supersedes is None else RecordId(uuid.UUID(str(supersedes))),
                arrival,
                counts=bool(counts),
            )
        )
    return [(version, bodies[version.record]) for version in chain_of(versions)]


@dataclass(frozen=True, slots=True)
class _OtherField:
    """A field that an arriving creation is judged against, as every computer knows it."""

    name: MultilingualText
    kind: FieldKind


def _other_from(body: Mapping[str, object]) -> _OtherField:
    return _OtherField(wording_from_json(body["name"]), FieldKind(str(body["kind"])))


class FieldRows:
    """Keeps the versions of the fields, values and settings, and rebuilds the rows they show."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection of the subscriber's open transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def keep_version(
        self, record: Record, arrival: ArrivalKey | None, entity: uuid.UUID, *, counts: bool
    ) -> None:
        """Keep one version's row, unless its record arrived and was judged already.

        Args:
            record: The version's record.
            arrival: The record's arrival key, or None while it waits.
            entity: The field, value or setting that it versions.
            counts: The judgement of its arrival.
        """
        kept = self._connection.execute(
            "SELECT arrived_stamp FROM field_version WHERE id = ?", (str(record.identifier),)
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
                record.type,
                int(str(record.body.get("version", 1))),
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
        self._connection.execute("DELETE FROM field_version WHERE id = ?", (str(record),))

    def chain(
        self, entity: uuid.UUID, *, arrived_only: bool = False
    ) -> list[tuple[CatalogueVersion, dict[str, object]]]:
        """Give the versions of a field, value or setting that count, oldest first, with bodies.

        A field or value that PACHA gave the organisation has no creation, so a version that
        replaces its identifier starts the chain.

        Args:
            entity: The field, value or setting.
            arrived_only: Keep only the versions whose record arrived, which is what every
                computer holds alike; a version that still waits is on its author's computer
                alone.

        Returns:
            The chain of ``versions.chain_of`` with each version's body.
        """
        rows = self._connection.execute(_VERSIONS_OF, (str(entity),)).fetchall()
        return _chain_of_rows(rows, arrived_only=arrived_only)

    def heads(
        self, record_type: str, field: uuid.UUID
    ) -> dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None]:
        """Give the version in force of every value or setting of a field, in one read.

        Args:
            record_type: The type of the entities: values or settings.
            field: The field that holds them.

        Returns:
            The version in force and its body, by entity; None for an entity whose versions do
            not count.
        """
        grouped: dict[uuid.UUID, list[sqlite3.Row | tuple[object, ...]]] = {}
        for entity, *columns in self._connection.execute(
            _VERSIONS_OF_FIELD, (record_type, str(field))
        ):
            grouped.setdefault(uuid.UUID(str(entity)), []).append(tuple(columns))
        heads: dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None] = {}
        for entity, rows in sorted(grouped.items(), key=lambda item: str(item[0])):
            chain = _chain_of_rows(rows, arrived_only=False)
            heads[entity] = chain[-1] if chain else None
        return heads

    def _others(self, field: uuid.UUID) -> list[_OtherField]:
        # What every computer holds alike: the fields that PACHA gave, as their arrived versions
        # leave them, and the fields whose creation arrived and counts. A field that only waits,
        # or whose own rename waits, is on one computer.
        others: list[_OtherField] = []
        for other, name, kind in self._connection.execute(
            "SELECT id, name, kind FROM observation_field WHERE id != ?", (str(field),)
        ).fetchall():
            entity = uuid.UUID(str(other))
            if not is_given(entity):
                continue
            chain = self.chain(entity, arrived_only=True)
            if chain:
                others.append(_other_from(chain[-1][1]))
            else:
                others.append(
                    _OtherField(wording_from_json(json.loads(str(name))), FieldKind(str(kind)))
                )
        for (created,) in self._connection.execute(
            _ARRIVED_CREATIONS, (OBSERVATION_FIELD, str(field))
        ):
            chain = self.chain(uuid.UUID(str(created)), arrived_only=True)
            if chain:
                others.append(_other_from(chain[-1][1]))
        return others

    def is_taken(self, field: uuid.UUID, wording: MultilingualText, kind: FieldKind) -> bool:
        """Tell whether a field that arrived and counts holds the name or the individual place.

        Args:
            field: The field whose creation is judged.
            wording: Its name with its translations.
            kind: Its kind.

        Returns:
            True when another field holds one of its names in any language, retired ones
            included (I-72), or when the field is an individual field and another one exists
            (I-50).
        """
        names = names_of(wording)
        return any(
            holds_name(other.name, names)
            or (kind is FieldKind.INDIVIDUAL and other.kind is FieldKind.INDIVIDUAL)
            for other in self._others(field)
        )

    def judge_waiting_creations(self) -> list[uuid.UUID]:
        """Hide each waiting creation that an arrived creation took the name or place of.

        Returns:
            Every field whose creation still waits, for the handler to show again.
        """
        waiting = self._connection.execute(
            "SELECT entity, body FROM field_version WHERE record_type = ?"
            " AND number = 1 AND supersedes IS NULL AND arrived_stamp IS NULL",
            (OBSERVATION_FIELD,),
        ).fetchall()
        fields: list[uuid.UUID] = []
        for entity, body in waiting:
            field = uuid.UUID(str(entity))
            written = json.loads(str(body))
            taken = self.is_taken(
                field, wording_from_json(written["name"]), FieldKind(str(written["kind"]))
            )
            self._connection.execute(
                "UPDATE field_version SET counts = ? WHERE entity = ? AND number = 1"
                " AND supersedes IS NULL",
                (int(not taken), str(field)),
            )
            fields.append(field)
        return sorted(fields, key=str)

    def show_field(self, field: uuid.UUID) -> None:
        """Rebuild the rows of one field: itself, its dependencies, its number, settings and values.

        A field without a version keeps the rows that PACHA gave it. A field whose creation lost
        has no rows, and neither have its values and settings.

        Args:
            field: The field.
        """
        chain = self.chain(field)
        if not chain:
            if not is_given(field):
                # A field that a record created lives only by its versions; none counts here.
                self._erase(field)
            elif self._shown(field):
                # A field that PACHA gave has no version of its own yet, and it may gain values.
                self._show_settings(field)
                self._show_values(field)
            return
        head, body = chain[-1]
        del head  # The body is the whole field, so the version's number adds nothing here.
        key = str(field)
        self._connection.execute(
            _UPSERT_FIELD,
            (
                key,
                _optional_wording(body, "name"),
                _optional_wording(body, "description"),
                _text(body, "kind"),
                int(bool(body["several_values"])),
                _text(body, "answer_granularity"),
                _text(body, "level_of_measurement"),
                int(bool(body["retired"])),
                _text(body, "readers"),
                _text(body, "organisation"),
            ),
        )
        self._connection.execute(
            "DELETE FROM observation_field_dependents WHERE dependents = ?", (key,)
        )
        depends_on = body["depends_on"]
        if not isinstance(depends_on, list):
            message = f"a field's record lists the fields it depends on, not {depends_on!r}"
            raise TypeError(message)
        self._connection.executemany(
            "INSERT OR IGNORE INTO observation_field_dependents (depends_on, dependents)"
            " VALUES (?, ?)",
            [(str(each), key) for each in depends_on],
        )
        if body["unit"] is not None:
            self._connection.execute(
                "INSERT OR REPLACE INTO number_field (id, unit) VALUES (?, ?)",
                (key, str(body["unit"])),
            )
        self._show_settings(field)
        self._show_values(field)

    def _shown(self, field: uuid.UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        return row is not None

    def _erase(self, field: uuid.UUID) -> None:
        # Only the rows that a record gave go: the rows of a field that PACHA gave never reach
        # this call, and the values that PACHA gave a created field cannot exist.
        key = str(field)
        self._forget_values(field, kept=set())
        self._connection.execute("DELETE FROM number_field_setting WHERE number_field = ?", (key,))
        self._connection.execute("DELETE FROM number_field WHERE id = ?", (key,))
        self._connection.execute(
            "DELETE FROM observation_field_dependents WHERE dependents = ?", (key,)
        )
        self._connection.execute("DELETE FROM observation_field WHERE id = ?", (key,))

    def _forget_values(self, field: uuid.UUID, *, kept: set[uuid.UUID]) -> None:
        # A value that a record created has no row once none of its versions counts, and a value
        # that PACHA gave keeps its row, since no version ever gave it.
        for (found,) in self._connection.execute(
            "SELECT id FROM field_value WHERE field = ?", (str(field),)
        ).fetchall():
            value = uuid.UUID(str(found))
            if value not in kept and not is_given(value):
                self._connection.execute("DELETE FROM field_value WHERE id = ?", (str(value),))

    def _show_settings(self, field: uuid.UUID) -> None:
        key = str(field)
        self._connection.execute("DELETE FROM number_field_setting WHERE number_field = ?", (key,))
        for entity, head in self.heads(NUMBER_FIELD_SETTING, field).items():
            if head is None:
                continue
            body = head[1]
            end = body["highest"]
            interval = Interval(
                _number(body, "lowest"), None if end is None else _number(body, "highest")
            )
            self._connection.execute(
                "INSERT OR REPLACE INTO number_field_setting"
                " (id, range, tolerance, consensus_rule, number_field) VALUES (?, ?, ?, ?, ?)",
                (
                    str(entity),
                    to_column(interval),
                    _number(body, "tolerance"),
                    _text(body, "rule"),
                    key,
                ),
            )

    def _show_values(self, field: uuid.UUID) -> None:
        key = str(field)
        heads = self.heads(FIELD_VALUE, field)
        self._forget_values(field, kept={entity for entity, head in heads.items() if head})
        for entity, head in heads.items():
            if head is None:
                continue
            body = head[1]
            self._connection.execute(
                _UPSERT_VALUE,
                (
                    str(entity),
                    _optional_wording(body, "name"),
                    _optional_wording(body, "definition"),
                    int(bool(body["shown_first"])),
                    None if body["camtrap_term"] is None else str(body["camtrap_term"]),
                    _text(body, "added_at"),
                    int(bool(body["retired"])),
                    key,
                    int(str(body["position"])),
                ),
            )


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


class ObservationFieldHandler:
    """Derives a field's rows from the records of its versions (UC-43 Create, E1.1)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = FieldRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version, judge its arrival, and rebuild the fields it touches.

        A creation that arrives counts unless another field took its name, or its place as the
        individual field, first. A creation that only waits counts, since its author sees her own
        act at once (D-577).

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        field = _uuid(body, "field")
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            counts = True
            if arrival is not None and _is_creation(record):
                counts = not self._rows.is_taken(
                    field, wording_from_json(body["name"]), FieldKind(str(body["kind"]))
                )
            self._rows.keep_version(record, arrival, field, counts=counts)
        touched = {field}
        if _is_creation(record):
            # The bus hands a creation that still waits again after each arrival, and a record
            # that waits is kept as counting, so every creation that waits is judged again against
            # what arrived (UC-43 E1.1).
            touched.update(self._rows.judge_waiting_creations())
        for each in sorted(touched, key=str):
            self._rows.show_field(each)


class FieldValueHandler:
    """Derives a value's row from the records of its versions (UC-43 Create, Update)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = FieldRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version and rebuild its field's rows, which show the value.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            self._rows.keep_version(record, arrival, _uuid(record.body, "value"), counts=True)
        self._rows.show_field(_uuid(record.body, "field"))


class NumberFieldSettingHandler:
    """Derives a number field's setting from its record (UC-43 Create)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = FieldRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the setting and rebuild its field's rows, which show the setting.

        The setting counts while its field's creation counts; the field's rows decide that.

        Args:
            record: The setting's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            self._rows.keep_version(record, arrival, record.identifier, counts=True)
        self._rows.show_field(_uuid(record.body, "field"))


FIELD_TABLES: Final = ("field_version", "number_field_setting")
"""The tables that only these handlers write, every row of each; the field and value tables that
the founding also writes keep their place in the subscriber's own list."""
