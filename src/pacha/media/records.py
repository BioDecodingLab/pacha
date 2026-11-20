"""The records of Media: how an object becomes a record and a record becomes a row.

Media is an active record behind a service layer (D-1050, D-1087): each object is one or two rows
of its own file. The object never writes its row. A command appends the object's record to the
outbox, and the module's subscriber applies the record to the rows, so the rows always follow
from the records, on the author's computer and on every other (D-1056).

A record of one of these types carries its object's rows as its body: one key per column, named
as the column, in the form that the column keeps (pacha.shared_kernel.files.to_column). A medium
is two rows, one of the table «media» and one of «card_medium» with the same identifier, so its
body holds the columns of both. A BackupPlace body also names the command that wrote it, since
four commands write that type and the other modules react to one of them only. Version 1 is the
only version of each type so far, so each type has one reader (D-1093).
"""

# pylint: disable=duplicate-code  # Each module reads its columns and writes its records alike.

import dataclasses
import datetime as dt
import json
import types
import uuid
from collections.abc import Iterable, Mapping, Sequence
from pathlib import PurePath
from typing import Final, cast

import peewee
from pydantic import JsonValue

from pacha.media import domain
from pacha.media.backups import BackupMedium, is_chosen
from pacha.media.ports import Outbox
from pacha.media.rules import Firing
from pacha.media.tables import (
    BackupPasswordRow,
    BackupPlaceRow,
    BackupRunRow,
    CardMediumRow,
    CardRow,
    FolderMappingRow,
    MediaRow,
    RowRecordRow,
    SequenceRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.dtos import BackupRequest
from pacha.shared_kernel.enumerations import BackupPlaceKind, FileState
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    MediaId,
    OrganisationId,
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

type Entity = (
    domain.Card
    | domain.CardMedium
    | domain.Sequence
    | domain.FolderMapping
    | domain.BackupPlace
    | domain.VerifiedCopy
    | domain.BackupRun
    | domain.BackupPassword
)
"""An object of the module that a record of its own carries."""

# Each record type is the name of its class, and its tables are those of its rows. A new type is
# one line here (C13 of D-1066).
TABLES_OF: Final[Mapping[str, tuple[type[peewee.Model], ...]]] = types.MappingProxyType(
    {
        "Card": (CardRow,),
        "CardMedium": (MediaRow, CardMediumRow),
        "Sequence": (SequenceRow,),
        "FolderMapping": (FolderMappingRow,),
        "BackupPlace": (BackupPlaceRow,),
        "VerifiedCopy": (VerifiedCopyRow,),
        "BackupRun": (BackupRunRow,),
        "BackupPassword": (BackupPasswordRow,),
    }
)

# Where several commands write one record type, the body names its command under «act», and the
# shell and the Field register react only to record_backup_place_lost, by that key and by
# «backup_place» (docs/design/desktop-shell.md). The rows keep neither key.
ACT_KEYS: Final[Mapping[str, frozenset[str]]] = types.MappingProxyType(
    {"BackupPlace": frozenset({"act", "backup_place"})}
)

COORDINATOR_RECORD_TYPES: Final = frozenset({"BackupPassword"})
"""The record types that only coordinators may read (D-354, D-861).

rclone turns the protected form of the backup password back into the password, which opens the
coordinators' part of every backup. The outbox therefore files these types through
pacha.shared_kernel.services.CoordinatorsFolderRule, which sends them to the coordinators' folder.
"""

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


def body_of(entity: Entity, act: str | None = None) -> dict[str, JsonValue]:
    """Give the body of an object's record: its rows, column by column.

    Args:
        entity: The object.
        act: The command that writes the record, which a type of ACT_KEYS needs.

    Returns:
        One key per column of the object's tables, and the keys of ACT_KEYS for its type.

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
    if type_of(entity) in ACT_KEYS:
        if act is None:
            message = f"a {type_of(entity)} record names the command that writes it"
            raise ValueError(message)
        body["act"] = act
        body["backup_place"] = body["id"]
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

    def append(self, author: PersonId, *entities: Entity, act: str | None = None) -> list[Record]:
        """Append the records of one act, in the order of its objects.

        An object's links point only to objects earlier in the order or already recorded, so a
        computer that applies the records in that order never meets a link to a missing row.

        Args:
            author: The person who made the act.
            *entities: The objects that the act creates.
            act: The command's name, which the body of a type of ACT_KEYS carries.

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
                body=body_of(entity, act),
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
            recorded_at=to_column(record.time),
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
        refresh_backed_up(record.type, str(record.body["id"]))
        refresh_incomplete(record.type, str(record.body["id"]))

    @staticmethod
    def _lower_capture_time(body: Mapping[str, JsonValue]) -> None:
        # ISO texts of one form, in UTC with microseconds, order like the instants they write.
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
        SequenceRow.update(captured_at=body["timestamp"]).where(
            (SequenceRow.id == body["sequence"]) & (SequenceRow.captured_at > body["timestamp"])
        ).execute()


def refresh_backed_up(record_type: str, identifier: str) -> None:
    """Derive Card.backedUp again for the cards that a record may change (UC-15 E2.2; D-863).

    A card counts as backed up while each of its media that was not erased has a copy that
    counts as verified, on a place not recorded lost (D-913, D-956). The cards to derive follow
    from the record: a copy names its medium's card, a place every card with a copy there, and a
    card or a medium its own card. Each query takes its cards as a subquery, never as a list of
    identifiers, since a place can hold a season and SQLite binds at most 32,766 values.

    Args:
        record_type: The type of the record just applied.
        identifier: The identifier in the record's body.
    """
    cards: peewee.Expression
    if record_type == "VerifiedCopy":
        media = VerifiedCopyRow.select(VerifiedCopyRow.media).where(
            VerifiedCopyRow.id == identifier
        )
        cards = CardRow.id.in_(
            CardMediumRow.select(CardMediumRow.card).where(CardMediumRow.id.in_(media))
        )
    elif record_type == "BackupPlace":
        media = VerifiedCopyRow.select(VerifiedCopyRow.media).where(
            VerifiedCopyRow.backup_place == identifier
        )
        cards = CardRow.id.in_(
            CardMediumRow.select(CardMediumRow.card).where(CardMediumRow.id.in_(media))
        )
    elif record_type == "CardMedium":
        cards = CardRow.id.in_(
            CardMediumRow.select(CardMediumRow.card).where(CardMediumRow.id == identifier)
        )
    elif record_type == "Card":
        cards = CardRow.id == identifier
    else:
        return
    counting = (
        VerifiedCopyRow.select(VerifiedCopyRow.media)
        .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
        .where(VerifiedCopyRow.counts_as_verified & ~BackupPlaceRow.lost)
    )
    lacking = (
        CardMediumRow.select(CardMediumRow.id)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            (CardMediumRow.card == CardRow.id)
            & (MediaRow.file_state != FileState.ERASED.value)
            & CardMediumRow.id.not_in(counting)
        )
    )
    # A card with no medium holds nothing to lose, so it stays as its record says.
    held = CardMediumRow.select(CardMediumRow.id).where(CardMediumRow.card == CardRow.id)
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    CardRow.update(backed_up=~peewee.fn.EXISTS(lacking)).where(
        cards & peewee.fn.EXISTS(held)
    ).execute()


def refresh_incomplete(record_type: str, identifier: str) -> None:
    """Derive Sequence.incomplete again for the sequence that a record may change (D-302).

    A sequence is incomplete while a medium of it is lost and the sequence stays in annotation,
    so its annotators answer from the media that remain (not_set of mark_medium_lost; UC-14
    E13.2). A medium's record names its sequence, and a sequence's record is its own.

    Args:
        record_type: The type of the record just applied.
        identifier: The identifier in the record's body.
    """
    sequences: peewee.Expression
    if record_type == "CardMedium":
        sequences = SequenceRow.id.in_(
            CardMediumRow.select(CardMediumRow.sequence).where(CardMediumRow.id == identifier)
        )
    elif record_type == "Sequence":
        sequences = SequenceRow.id == identifier
    else:
        return
    lost = (
        CardMediumRow.select(CardMediumRow.id)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            (CardMediumRow.sequence == SequenceRow.id)
            & (MediaRow.file_state == FileState.LOST.value)
        )
    )
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    SequenceRow.update(incomplete=peewee.fn.EXISTS(lost) & ~SequenceRow.withdrawn).where(
        sequences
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
    extra = ACT_KEYS.get(record.type, frozenset())
    if extra and not isinstance(record.body.get("act"), str):
        message = f"the body of {record.type} record {record.identifier} names no act"
        raise ValueError(message)
    if set(record.body) - extra != set(fields) or not extra <= set(record.body):
        message = f"the body of {record.type} record {record.identifier} has other keys"
        raise ValueError(message)
    for name, value in record.body.items():
        if name in extra:
            continue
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
    return medium_body(medium, row, {"sequence": str(sequence)})


def medium_body(
    medium: CardMediumRow, row: MediaRow, changes: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Give the body of a medium's record again, from its rows, with some columns changed.

    A command that changes a medium which another computer may have recorded writes the
    medium's record from the rows that every computer shares (UC-14 E16.1).

    Args:
        medium: The medium's row of the table «card_medium».
        row: The medium's row of the table «media».
        changes: The columns that change, in the form that ``body_of`` gives them.

    Returns:
        One key per column of the medium's two tables.
    """
    return _rows_body(((MediaRow, row), (CardMediumRow, medium)), changes)


def sequence_body(sequence: SequenceRow, changes: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
    """Give the body of a sequence's record again, from its row, with some columns changed.

    Args:
        sequence: The sequence's row.
        changes: The columns that change, in the form that ``body_of`` gives them.

    Returns:
        One key per column of the table «sequence».
    """
    return _rows_body(((SequenceRow, sequence),), changes)


def _rows_body(
    rows: Iterable[tuple[type[peewee.Model], peewee.Model]], changes: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    body: dict[str, JsonValue] = {}
    for model, found in rows:
        for name in _columns(model):
            value = getattr(found, name)
            # A flag reads back as a bool, and a record body keeps it as 1 or 0 (to_column).
            body[name] = int(value) if isinstance(value, bool) else value
    body.update(changes)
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


def find_places() -> list[domain.BackupPlace]:
    """Load every backup place of the organisation, lost ones included, by name.

    Read it inside ``own.bound()``.

    Returns:
        The places.
    """
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return [_place_of(row) for row in BackupPlaceRow.select().order_by(BackupPlaceRow.name)]


def find_place(place: str) -> domain.BackupPlace | None:
    """Load one backup place.

    Read it inside ``own.bound()``.

    Args:
        place: The place's identifier, as its row keeps it.

    Returns:
        The place, or None when no record made it.
    """
    row = BackupPlaceRow.get_or_none(BackupPlaceRow.id == place)
    return None if row is None else _place_of(row)


def _place_of(row: BackupPlaceRow) -> domain.BackupPlace:
    return domain.BackupPlace(
        id=BackupPlaceId(uuid.UUID(row.id)),
        name=row.name,
        kind=BackupPlaceKind(row.kind),
        lost=bool(row.lost),
        last_run_at=_instant(row.last_run_at),
        keeper=PersonId(uuid.UUID(row.keeper)),
        organisation=OrganisationId(uuid.UUID(row.organisation)),
    )


def find_backup_password() -> domain.BackupPassword | None:
    """Load the password that locks the next backup: the one given last (UC-15 V8.4).

    Read it inside ``own.bound()``.

    Returns:
        The password, or None before the organisation's first.
    """
    passwords = find_backup_passwords()
    return passwords[0] if passwords else None


def find_backup_passwords() -> list[domain.BackupPassword]:
    """Load every coordinators' backup password, the one given last first (UC-15 V8.4).

    Read it inside ``own.bound()``. Two passwords given at the same instant order by their
    identifiers, so every computer picks the same one to lock the next backup.

    Returns:
        The passwords, newest first; empty before the organisation's first.
    """
    rows = BackupPasswordRow.select().order_by(
        BackupPasswordRow.given_on.desc(), BackupPasswordRow.id.desc()
    )
    return [
        domain.BackupPassword(
            id=domain.BackupPasswordId(uuid.UUID(row.id)),
            organisation=OrganisationId(uuid.UUID(row.organisation)),
            protected_password=domain.ProtectedPassword(json.loads(row.protected_password)["text"]),
            given_on=dt.datetime.fromisoformat(row.given_on),
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows
    ]


def find_backup_media(
    place: domain.BackupPlace,
    request: BackupRequest,
    *,
    run_cards: "peewee.ModelSelect[CardMediumRow] | None" = None,
) -> list[tuple[BackupMedium, bool]]:
    """Load the media that a run may touch, each with whether the request names it.

    Read it inside ``own.bound()``. The run may touch the media that the request names and the
    erased media that have a copy on the place, counting or not (backups.step_for). The media
    come in the order of their cards and file names, so a run that stops leaves whole cards
    behind it (UC-15 E3.2).

    Args:
        place: The run's place.
        request: The coordinator's request.
        run_cards: For a request of every card not backed up, the cards that its run backed up,
            which the request names too (MB18). The run itself passes none.

    Returns:
        Each medium with its copy on the place, and whether the request names it.
    """
    copies = VerifiedCopyRow.alias()
    named: peewee.Expression
    extra: list[peewee.Node] = []
    if request.every_card_not_backed_up:
        named = ~CardRow.backed_up
        if run_cards is not None:
            of_run = CardRow.id.in_(run_cards)
            named |= of_run
            extra.append(of_run.alias("of_run"))
    else:
        cards = sorted(str(card) for card in request.cards)
        deployments = sorted(str(deployment) for deployment in request.deployments)
        named = CardMediumRow.card.in_(cards) | CardMediumRow.deployment.in_(deployments)
    held_erased = (MediaRow.file_state == FileState.ERASED.value) & copies.id.is_null(is_null=False)
    rows = (
        CardMediumRow.select(
            CardMediumRow.id,
            CardMediumRow.carries_gps,
            CardMediumRow.shared_copy_fingerprint,
            CardMediumRow.file_name,
            CardMediumRow.card,
            CardMediumRow.deployment,
            MediaRow.fingerprint,
            MediaRow.size_bytes,
            MediaRow.file_state,
            CardRow.backed_up,
            copies.id.alias("copy_id"),
            copies.verified_at,
            copies.counts_as_verified,
            *extra,
        )
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .switch(CardMediumRow)
        .join(CardRow, on=CardRow.id == CardMediumRow.card)
        .switch(CardMediumRow)
        .join(
            copies,
            peewee.JOIN.LEFT_OUTER,
            on=(copies.media == CardMediumRow.id) & (copies.backup_place == str(place.id)),
        )
        .where(named | held_erased)
        .order_by(CardRow.label, CardMediumRow.file_name, CardMediumRow.id)
        .dicts()
    )
    # Peewee's stubs type a query of dictionaries as a query of rows, so the cast says what
    # .dicts() gives.
    found = cast("Iterable[Mapping[str, object]]", rows)
    return [_backup_medium(row, place, request) for row in found]


def _backup_medium(
    row: Mapping[str, object], place: domain.BackupPlace, request: BackupRequest
) -> tuple[BackupMedium, bool]:
    medium = MediaId(uuid.UUID(str(row["id"])))
    copy = None
    if row["copy_id"] is not None:
        copy = domain.VerifiedCopy(
            id=domain.VerifiedCopy.id_of(medium, place.id),
            verified_at=dt.datetime.fromisoformat(str(row["verified_at"])),
            counts_as_verified=bool(row["counts_as_verified"]),
            media=medium,
            backup_place=place.id,
        )
    value = BackupMedium(
        id=medium,
        fingerprint=Fingerprint(str(row["fingerprint"])),
        size_bytes=int(str(row["size_bytes"])),
        erased=row["file_state"] == FileState.ERASED.value,
        carries_gps=bool(row["carries_gps"]),
        shared_copy_fingerprint=_fingerprint_or_none(row["shared_copy_fingerprint"]),
        file_name=str(row["file_name"]),
        card=CardId(uuid.UUID(str(row["card"]))),
        deployment=DeploymentId(uuid.UUID(str(row["deployment"]))),
        copy=copy,
    )
    chosen = is_chosen(value, request, card_backed_up=bool(row["backed_up"]))
    return value, chosen or bool(row.get("of_run"))


def _fingerprint_or_none(value: object) -> Fingerprint | None:
    return None if value is None else Fingerprint(str(value))
