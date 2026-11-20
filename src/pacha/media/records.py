"""The records of Media: how an object becomes a record and a record becomes a row.

Media is an active record behind a service layer (D-1050, D-1087): each object is one or two rows
of its own file. The object never writes its row. A command appends the object's record to the
outbox, and the module's subscriber applies the record to the rows, so the rows always follow
from the records, on the author's computer and on every other (D-1056).

A record of one of these types carries its object's rows as its body: one key per column, named
as the column, in the form that the column keeps (pacha.shared_kernel.files.to_column). A medium
is two rows, one of the table «media» and one of «card_medium» with the same identifier, so its
body holds the columns of both. Version 1 is the only version of each type so far, so each type
has one reader (D-1093).
"""

# pylint: disable=duplicate-code  # Each module reads its columns and writes its records alike.

import dataclasses
import datetime as dt
import json
import types
import uuid
from collections.abc import Iterable, Mapping, Sequence
from pathlib import PurePath
from typing import Final

import peewee
from pydantic import JsonValue

from pacha.media import domain
from pacha.media.ports import Outbox
from pacha.media.rules import Firing
from pacha.media.tables import (
    CardMediumRow,
    CardRow,
    FolderMappingRow,
    MediaRow,
    RowRecordRow,
    SequenceRow,
)
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    DeploymentId,
    PersonId,
    RecordId,
    SequenceId,
    VisitId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record, sequence_opened_by
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import ArrivalKey, Fingerprint, Interval

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes."""

type Body = dict[str, JsonValue]
"""The body of a record: one key per column, or the fields of a record without rows."""

type Entity = domain.Card | domain.CardMedium | domain.Sequence | domain.FolderMapping
"""An object of the module that a record of its own carries."""

# Each record type is the name of its class, and its tables are those of its rows. A new type is
# one line here (C13 of D-1066).
TABLES_OF: Final[Mapping[str, tuple[type[peewee.Model], ...]]] = types.MappingProxyType(
    {
        "Card": (CardRow,),
        "CardMedium": (MediaRow, CardMediumRow),
        "Sequence": (SequenceRow,),
        "FolderMapping": (FolderMappingRow,),
    }
)

DISCARDED_CARD: Final = "DiscardedCard"
"""The record type by which a computer withdraws the records of a card import it cancelled."""

_CHUNK: Final = 500
"""How many fingerprints one query names, well under SQLite's limit on variables."""

_COLUMN_TYPES: Final[Mapping[type[peewee.Field], tuple[type, ...]]] = types.MappingProxyType(
    {
        peewee.TextField: (str,),
        peewee.IntegerField: (int,),
        peewee.FloatField: (float, int),
        peewee.BooleanField: (int,),
    }
)


def type_of(entity: Entity) -> str:
    """Give the record type of an object, which is the name of its class.

    Args:
        entity: The object.

    Returns:
        The type, such as «CardMedium».
    """
    return type(entity).__name__


def _columns(model: type[peewee.Model]) -> list[str]:
    # pylint: disable-next=protected-access  # Peewee keeps a model's columns in _meta.
    return list(model._meta.sorted_field_names)  # noqa: SLF001  # Peewee keeps them there.


def body_of(entity: Entity) -> dict[str, JsonValue]:
    """Give the body of an object's record: its rows, column by column.

    Args:
        entity: The object.

    Returns:
        One key per column of the object's tables.

    Raises:
        ValueError: When a medium has no sequence yet, since its row cannot hold no link.
        TypeError: When a column would keep bytes, which no record body holds.
    """
    if isinstance(entity, domain.CardMedium) and entity.sequence is None:
        message = f"the medium {entity.id} joins a sequence before its record is written"
        raise ValueError(message)
    body: dict[str, JsonValue] = {}
    for model in TABLES_OF[type_of(entity)]:
        for name in _columns(model):
            value = getattr(entity, name)
            # A path is no column value of its own: the row keeps its text with «/» between
            # folders on every system, so a record reads alike on each (TC-11).
            written = value.as_posix() if isinstance(value, PurePath) else to_column(value)
            if isinstance(written, bytes):
                message = f"the column {name} of {type_of(entity)} would keep bytes"
                raise TypeError(message)
            body[name] = written
    return body


@dataclasses.dataclass(frozen=True)
class RecordWriter:
    """Turns the objects of one act into records and appends them to the outbox together.

    Attributes:
        outbox: The outbox of Synchronisation and membership.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint (D-580).
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId

    def append(self, author: PersonId, *entities: Entity) -> list[Record]:
        """Append the records of one act, in the order of its objects.

        An object's links point only to objects earlier in the order or already recorded, so a
        computer that applies the records in that order never meets a link to a missing row.

        Args:
            author: The person who made the act.
            *entities: The objects that the act creates.

        Returns:
            The records appended, in order, so a cancelled import can take them back.
        """
        records = [
            make_record(
                self.clock,
                record_type=type_of(entity),
                version=RECORD_VERSION,
                author=author,
                key=self.key,
                body=body_of(entity),
            )
            for entity in entities
        ]
        self.outbox.append(*records)
        return records

    def append_bodies(
        self, author: PersonId, *bodies: tuple[str, Mapping[str, JsonValue]]
    ) -> list[Record]:
        """Append the records of one act from their types and bodies, in order.

        The grouping of a card writes a medium again with its sequence, from the medium's rows,
        whichever computer recorded it first, and the discarded card has no row of its own.

        Args:
            author: The person who made the act.
            *bodies: The type and the body of each record.

        Returns:
            The records appended, in order.
        """
        records = [
            make_record(
                self.clock,
                record_type=kind,
                version=RECORD_VERSION,
                author=author,
                key=self.key,
                body=dict(body),
            )
            for kind, body in bodies
        ]
        self.outbox.append(*records)
        return records


class DiscardedCard(FrozenModel):
    """The body of a discarded card: the records of a cancelled import that had already left.

    A record file never changes once uploaded (TC-15), so the cancelled import names its records
    that a file carried, and every computer stops counting them (UC-14 V15.2, E16.1; D-570).

    Attributes:
        card: The card whose import was cancelled.
        records: The records that the import made and a record file carried.
    """

    card: CardId
    records: tuple[RecordId, ...]


class RowHandler:
    """Applies a record of one of the module's own types to its rows (D-1056, D-1057).

    The handler writes the record's body as the rows with the body's identifier, so a second
    handing of the record leaves the same rows (C52 of D-1079). A record that the arrival check
    refuses changes nothing. A medium also lowers the capture time of its sequence when the
    medium is older than the sequence's first, since that time derives from the media (D-235).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Apply one record to its rows.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        del arrival  # The rows follow from the body alone, so the position changes nothing.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        if record.version != RECORD_VERSION:
            message = f"Media reads version 1 of {record.type}, not {record.version}"
            raise ValueError(message)
        models = TABLES_OF[record.type]
        _check_columns(record, models)
        kept = RowRecordRow.get_or_none(RowRecordRow.record == str(record.identifier))
        # A discarded card named the record, so it no longer counts, even when its file arrives
        # after the discarded card's (UC-14 E16.1, D-597).
        if kept is not None and kept.discarded:
            return
        row = str(record.body["id"])
        # Only a recording of a file keeps its medium. The grouping's record of a medium places
        # the medium in a sequence, so a medium whose every recording a discarded card withdrew
        # stays gone, also when the grouping's record arrives again later (UC-14 V15.2).
        places = _places_medium(record)
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        RowRecordRow.insert(
            record=str(record.identifier),
            record_type=record.type,
            row=row,
            discarded=False,
            keeps_row=not places,
            sequence=str(record.body["sequence"]) if places else None,
        ).on_conflict_ignore().execute()
        if places and not _kept(row):
            return
        body = dict(record.body)
        if record.type == "CardMedium":
            body["sequence"] = _placed_sequence(row) or body["sequence"]
        for model in models:
            values = {name: body[name] for name in _columns(model)}
            model.insert(**values).on_conflict_replace().execute()
        if record.type == "CardMedium":
            self._lower_capture_time(body)

    @staticmethod
    def _lower_capture_time(body: Mapping[str, JsonValue]) -> None:
        # ISO texts of one form, in UTC with microseconds, order like the instants they write.
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
        SequenceRow.update(captured_at=body["timestamp"]).where(
            (SequenceRow.id == body["sequence"]) & (SequenceRow.captured_at > body["timestamp"])
        ).execute()


def _places_medium(record: Record) -> bool:
    """Tell whether a record of a medium is the grouping's, which names a sequence it joins."""
    if record.type != "CardMedium":
        return False
    card = CardId(uuid.UUID(str(record.body["card"])))
    opened = sequence_opened_by(card, Fingerprint(str(record.body["fingerprint"])))
    return record.body["sequence"] != str(opened)


def _kept(row: str) -> bool:
    """Tell whether a counted record that keeps a row still gives it."""
    return bool(
        RowRecordRow.select()
        .where((RowRecordRow.row == row) & RowRecordRow.keeps_row & ~RowRecordRow.discarded)
        .exists()
    )


def _placed_sequence(row: str) -> str | None:
    """Give the sequence in which the latest counted grouping's record places a medium.

    A medium's first record names the sequence that the medium would open, and the grouping
    after the card's last file places the medium in the sequence it joins. Two computers may both
    record one file, so the other computer's first record can arrive after the grouping, and the
    records of one record file arrive in the order of their identifiers. The medium therefore
    stays where the latest grouping placed it, whatever the order of arrival, and a replay gives
    the same rows (UC-14 E16.1; MI19 in docs/design/media.md; D-694).

    Args:
        row: The medium's identifier.

    Returns:
        The sequence, or None while no counted grouping's record places the medium.
    """
    latest = (
        RowRecordRow.select(RowRecordRow.sequence)
        .where(
            (RowRecordRow.row == row)
            & ~RowRecordRow.keeps_row
            & ~RowRecordRow.discarded
            & ~RowRecordRow.sequence.is_null()
        )
        .order_by(RowRecordRow.record.desc())
        .first()
    )
    return None if latest is None else str(latest.sequence)


def _check_columns(record: Record, models: Iterable[type[peewee.Model]]) -> None:
    """Refuse a body whose keys or values do not fit the record type's tables."""
    fields: dict[str, peewee.Field] = {}
    for model in models:
        # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
        fields.update(model._meta.fields)  # noqa: SLF001  # Peewee keeps them there.
    if set(record.body) != set(fields):
        message = f"the body of {record.type} record {record.identifier} has other keys"
        raise ValueError(message)
    for name, value in record.body.items():
        if value is None and fields[name].null:
            continue
        if not isinstance(value, _COLUMN_TYPES[type(fields[name])]):
            message = f"{record.type} record {record.identifier} holds a wrong value for {name}"
            raise ValueError(message)  # noqa: TRY004  # The body is data, so the fault is a value.


def forget(records: Sequence[Record]) -> None:
    """Delete what records gave, for an import that a person cancelled before they left.

    The records left the outbox, so no replay brings them back. A row goes with them unless a
    record of another computer also keeps it, as when both computers recorded one file at once
    (UC-14 E16.1). Run it inside the module file's transaction.

    Args:
        records: The records that the import appended, which no longer wait in the outbox.
    """
    identifiers = [str(record.identifier) for record in records]
    rows = _rows_given_by(identifiers)
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    peewee.ModelDelete(RowRecordRow).where(RowRecordRow.record.in_(identifiers)).execute()
    _drop_rows_left_without_record(rows)


class CardDiscarded:
    """Applies a discarded card: the records it names stop counting on every computer.

    Each row that only those records kept goes; a row that a record of another computer also
    gave stays through that record (UC-14 E16.1). The handler marks each named record, so a
    record that arrives after the discarded card gives no row, and a second handing changes
    nothing (C52 of D-1079).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Mark the named records discarded and drop the rows that only they kept.

        Args:
            record: A DiscardedCard record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The rows follow from the named records alone.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        discarded = DiscardedCard.model_validate_json(json.dumps(record.body))
        identifiers = [str(named) for named in discarded.records]
        rows = _rows_given_by(identifiers)
        for identifier in identifiers:
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            RowRecordRow.insert(record=identifier, discarded=True, keeps_row=False).on_conflict(
                conflict_target=[RowRecordRow.record], update={RowRecordRow.discarded: 1}
            ).execute()
        _drop_rows_left_without_record(rows)


def _rows_given_by(identifiers: Sequence[str]) -> dict[str, str]:
    """Read the row that each of some records gave, with the record type, by row."""
    found: dict[str, str] = {}
    for start in range(0, len(identifiers), _CHUNK):
        chunk = identifiers[start : start + _CHUNK]
        rows = RowRecordRow.select().where(
            RowRecordRow.record.in_(chunk) & ~RowRecordRow.row.is_null()
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found.update({str(row.row): str(row.record_type) for row in rows})
    return found


def _drop_rows_left_without_record(rows: Mapping[str, str]) -> None:
    """Delete each row that no counted record keeps any longer, in every table of its type."""
    for row, kind in rows.items():
        if _kept(row):
            continue
        for model in TABLES_OF[kind]:
            identifier = getattr(model, "id")  # noqa: B009  # Peewee's Model declares no id.
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            peewee.ModelDelete(model).where(identifier == row).execute()


def regrouped_body(
    medium: CardMediumRow, row: MediaRow, sequence: SequenceId
) -> dict[str, JsonValue]:
    """Give the body of a medium's record again, from its rows, with the sequence it joins.

    The grouping of a card writes each medium that joins another medium's sequence, whichever
    computer recorded it first, so the body comes from the rows (UC-14 E16.1).

    Args:
        medium: The medium's row of the table «card_medium».
        row: The medium's row of the table «media».
        sequence: The sequence that the medium joins.

    Returns:
        One key per column of the medium's two tables, as ``body_of`` gives them.
    """
    body: dict[str, JsonValue] = {}
    for model, found in ((MediaRow, row), (CardMediumRow, medium)):
        for name in _columns(model):
            value = getattr(found, name)
            # A flag reads back as a bool, and a record body keeps it as 1 or 0 (to_column).
            body[name] = int(value) if isinstance(value, bool) else value
    body["sequence"] = str(sequence)
    return body


def find_card(label: str) -> domain.Card | None:
    """Load the card that a folder name stands for, with the spans of its sequences.

    Read it inside ``own.bound()``.

    Args:
        label: The card's folder name.

    Returns:
        The card, or None when no import made it.
    """
    row = CardRow.get_or_none(CardRow.label == label)
    if row is None:
        return None
    stored = json.loads(row.period)
    period = Interval[dt.datetime](
        dt.datetime.fromisoformat(stored["start"]),
        None if stored["end"] is None else dt.datetime.fromisoformat(stored["end"]),
    )
    card = domain.Card(
        id=CardId(uuid.UUID(row.id)),
        label=row.label,
        grouping_interval=_duration(row.grouping_interval),
        imported_at=_instant(row.imported_at),
        period=period,
        times_confirmed=bool(row.times_confirmed),
        awaits_answer=bool(row.awaits_answer),
        backed_up=bool(row.backed_up),
        deployment=DeploymentId(uuid.UUID(row.deployment)),
        taken_out_at=None if row.taken_out_at is None else VisitId(uuid.UUID(row.taken_out_at)),
        memory_card=None,
        imported_by=None,
    )
    media = CardMediumRow.select(
        CardMediumRow.sequence, CardMediumRow.timestamp, CardMediumRow.duration
    ).where(CardMediumRow.card == row.id)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for medium in media:
        start = dt.datetime.fromisoformat(medium.timestamp)
        length = _duration(medium.duration) or dt.timedelta(0)
        card.spans.add(SequenceId(uuid.UUID(medium.sequence)), Firing(start, start + length))
    return card


def _instant(text: object) -> dt.datetime | None:
    return None if text is None else dt.datetime.fromisoformat(str(text))


def _duration(microseconds: object) -> dt.timedelta | None:
    return None if microseconds is None else dt.timedelta(microseconds=int(str(microseconds)))


def left_ungrouped(card: CardId) -> bool:
    """Tell whether a medium of the card names a sequence that no row holds yet.

    A medium's first record names the sequence that the medium would open, which exists only
    once the grouping after the card's last file writes it (MI19 in docs/design/media.md).

    Args:
        card: The card.

    Returns:
        True when the card waits for its grouping.
    """
    return bool(
        CardMediumRow.select()
        .join(SequenceRow, peewee.JOIN.LEFT_OUTER, on=CardMediumRow.sequence == SequenceRow.id)
        .where((CardMediumRow.card == str(card)) & SequenceRow.id.is_null())
        .exists()
    )


def held_sequences(card: CardId) -> set[str]:
    """Give the sequences of the card that a row holds, which keep their media at a grouping.

    Read it inside ``own.bound()``.

    Args:
        card: The card.

    Returns:
        The identifier of each sequence that a medium of the card names and a row holds.
    """
    rows = (
        CardMediumRow.select(CardMediumRow.sequence)
        .join(SequenceRow, on=CardMediumRow.sequence == SequenceRow.id)
        .where(CardMediumRow.card == str(card))
        .distinct()
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {str(row.sequence) for row in rows}


def recorded_fingerprints(fingerprints: Iterable[str]) -> set[str]:
    """Tell which fingerprints already belong to a recorded medium of any card.

    Read it inside ``own.bound()``.

    Args:
        fingerprints: The fingerprints of the files of a card.

    Returns:
        The ones that a medium already has, so the import never records a file twice (UC-14 V1).
    """
    wanted = list(fingerprints)
    found: set[str] = set()
    for start in range(0, len(wanted), _CHUNK):
        chunk = wanted[start : start + _CHUNK]
        rows = MediaRow.select(MediaRow.fingerprint).where(MediaRow.fingerprint.in_(chunk))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found.update(row.fingerprint for row in rows)
    return found
