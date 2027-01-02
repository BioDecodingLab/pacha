"""The records of Media: how an object becomes a record and a record becomes a row.

Media is an active record behind a service layer (D-1050, D-1087): each object is one or two rows
of its own file. The object never writes its row. A command appends the object's record to the
outbox, and the module's subscriber applies the record to the rows, so the rows always follow
from the records, on the author's computer and on every other (D-1056).

A record of one of these types carries its object's rows as its body: one key per column, named
as the column, in the form that the column keeps (pacha.shared_kernel.files.to_column). A medium
is two rows, one of the table «media» and one of «card_medium» with the same identifier, so its
body holds the columns of both. A brought photo's record carries only its row of «media», since
Annotation's reference photo gives its row of «brought_photo» (pacha.media.reactions). A
BackupPlace body also names the command that wrote it, since four commands write that type and
the other modules react to one of them only. A record of removal carries only the identifier of
the object it ends (D-228). Version 1 is the only version of each
type so far, so each type has one reader (D-1093).
"""

# pylint: disable=duplicate-code  # Each module reads its columns and writes its records alike.
# pylint: disable=too-many-lines  # Each column is written and read back here, so the forms match.

import dataclasses
import datetime as dt
import json
import types
import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import PurePath, PurePosixPath
from typing import Final, cast

import peewee
from pydantic import JsonValue

from pacha.media import domain, file_changes, store_marks
from pacha.media.backups import BackupMedium, is_chosen
from pacha.media.ports import Outbox
from pacha.media.rules import Firing
from pacha.media.tables import (
    BackupPasswordRow,
    BackupPlaceRow,
    BackupRunRow,
    CardFailureRow,
    CardMediumRow,
    CardRow,
    DiscardedImportRow,
    FolderMappingRow,
    FolderNamePatternRow,
    GoneMediumRow,
    HeldSequenceRow,
    MediaRow,
    PhotoTransferRow,
    RowRecordRow,
    SequenceRow,
    SetupSequenceRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.dtos import BackupRequest
from pacha.shared_kernel.enumerations import (
    AnalysisUse,
    BackupPlaceKind,
    CaptureMethod,
    FileState,
    MediaKind,
)
from pacha.shared_kernel.file_standing import FileStanding, NamedAct
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    MediaId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
    VisitId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record, places_medium
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import ArrivalKey, Fingerprint, Interval

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes."""

type Body = dict[str, JsonValue]
"""The body of a record: one key per column, or the fields of a record without rows."""

type Entity = (
    domain.Card
    | domain.CardFailure
    | domain.CardMedium
    | domain.BroughtPhoto
    | domain.Sequence
    | domain.FolderMapping
    | domain.FolderNamePattern
    | domain.BackupPlace
    | domain.VerifiedCopy
    | domain.BackupRun
    | domain.BackupPassword
    | domain.PhotoTransfer
    | domain.SequenceRemoval
)
"""An object of the module that a record of its own carries, a removal included."""

# Each record type is the name of its class, and its tables are those of its rows. A new type is
# one line here (C13 of D-1066).
TABLES_OF: Final[Mapping[str, tuple[type[peewee.Model], ...]]] = types.MappingProxyType(
    {
        "Card": (CardRow,),
        "CardFailure": (CardFailureRow,),
        "CardMedium": (MediaRow, CardMediumRow),
        "BroughtPhoto": (MediaRow,),
        "Sequence": (SequenceRow,),
        "FolderMapping": (FolderMappingRow,),
        "FolderNamePattern": (FolderNamePatternRow,),
        "BackupPlace": (BackupPlaceRow,),
        "VerifiedCopy": (VerifiedCopyRow,),
        "BackupRun": (BackupRunRow,),
        "BackupPassword": (BackupPasswordRow,),
        "PhotoTransfer": (PhotoTransferRow,),
    }
)

# Where several commands write one record type, the body names its command under «act», and the
# shell and the Field register react only to record_backup_place_lost, by that key and by
# «backup_place» (docs/design/desktop-shell.md). The rows keep neither key.
ACT_KEYS: Final[Mapping[str, frozenset[str]]] = types.MappingProxyType(
    {"BackupPlace": frozenset({"act", "backup_place"})}
)

# The two commands that send a medium to repair name themselves in the record of the medium, so
# the Desktop shell tells the coordinators once for each sequence (D-301, D-1059;
# docs/design/desktop-shell.md).
# A coordinator who decides on a file that is gone as on a lost one names her act alike, so that
# Annotation brings the sequence back (GF7 in docs/design/media.md). Her restore from «Papelera»
# names itself too, since no other record may bring such a file back (GF9).
# The other records of a CardMedium leave the three keys out, and the rows keep none.
REPAIR_KEYS: Final = frozenset({"act", "media", "since"})
"""The keys that a CardMedium of an act that names itself carries beyond its rows (NamedAct)."""

COORDINATOR_RECORD_TYPES: Final = frozenset({"BackupPassword"})
"""The record types that only coordinators may read (D-354, D-861).

rclone turns the protected form of the backup password back into the password, which opens the
coordinators' part of every backup. The core's folder table, pacha.local_api.core.FOLDER_TABLE,
therefore lists these types for the coordinators' folder.
"""

# Each record of removal is the name of its class, and it deletes the row of its table with the
# body's identifier (D-228). A new kind of removal is one line here (C13 of D-1066).
REMOVED_FROM: Final[Mapping[str, type[peewee.Model]]] = types.MappingProxyType(
    {"SequenceRemoval": SequenceRow}
)

DISCARDED_CARD: Final = "DiscardedCard"
"""The record type by which a computer withdraws the records of a card import it cancelled."""

_STATES_OF_ACTS: Final = frozenset({FileState.IN_THE_RECYCLE_BIN.value, FileState.LOST.value})
"""The states that only a coordinator's act gives a file, so a record with one brings no file.

An erasure gives a state of its own too, and it keeps the medium's row (UC-10 V7.2, MI18).
"""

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
    if isinstance(entity, domain.SequenceRemoval):
        return {"id": str(entity.id)}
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


def repair_body(
    medium: CardMediumRow, row: MediaRow, act: NamedAct, since: dt.datetime
) -> dict[str, JsonValue]:
    """Give the body of a medium that a command sent to repair: unreadable since an instant.

    The body is the medium's rows with the new state, and the three keys of REPAIR_KEYS: the
    command, the medium and the instant that each medium of one command shares, which the shell's
    notice reads (D-301, D-371).

    Args:
        medium: The medium's row of the table «card_medium».
        row: The medium's row of the table «media».
        act: The command that sends it to repair.
        since: When the medium became unreadable, the trusted time of the command (D-371).

    Returns:
        One key per column of the medium's two tables, and the keys of REPAIR_KEYS.
    """
    unreadable: Body = {
        "file_state": FileState.UNREADABLE.value,
        "file_state_since": str(to_column(since)),
    }
    return {**gone_body(medium, row, act, since), **unreadable}


def gone_body(
    medium: CardMediumRow, row: MediaRow, act: NamedAct, since: dt.datetime
) -> dict[str, JsonValue]:
    """Give the body by which an act names a medium whose file keeps its state.

    The file is in «Papelera» or erased, so neither a repair nor a decision on its sequence
    changes it (Q3 of the two repair acts, Q5 of mark_medium_lost).

    Args:
        medium: The medium's row of the table «card_medium».
        row: The medium's row of the table «media».
        act: The act that names the medium.
        since: The trusted time of the act (D-371).

    Returns:
        One key per column of the medium's two tables, and the keys of REPAIR_KEYS.
    """
    return medium_body(medium, row, act_keys(medium, act, since))


def act_keys(medium: CardMediumRow, act: NamedAct, since: dt.datetime) -> Body:
    """Give the three keys by which an act names itself in a medium's record (REPAIR_KEYS).

    Args:
        medium: The medium's row of the table «card_medium».
        act: The act that names itself.
        since: The trusted time of the act (D-371).

    Returns:
        The act, the medium and the time, as the body writes them.
    """
    return {"act": act.value, "media": str(medium.id), "since": str(to_column(since))}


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

    def append(
        self,
        author: PersonId,
        *entities: Entity,
        act: str | None = None,
        superseded: Mapping[MediaId, RecordId] = types.MappingProxyType({}),
    ) -> list[Record]:
        """Append the records of one act, in the order of its objects.

        An object's links point only to objects earlier in the order or already recorded, so a
        computer that applies the records in that order never meets a link to a missing row.

        Args:
            author: The person who made the act.
            *entities: The objects that the act creates.
            act: The command's name, which the body of a type of ACT_KEYS carries.
            superseded: For each medium that the act changes, the record that its new record
                supersedes, from latest_medium_records (D-580). Such a record only places its
                medium (MC9 in docs/design/media.md).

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
                superseded_record=(
                    superseded.get(entity.id) if isinstance(entity, domain.CardMedium) else None
                ),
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
    handing of the record leaves the same rows (C52 of D-1079). A row keeps the body of the
    latest record behind it, so a record made before the one that gave the row changes no column
    (D-694, MC10). A record that the arrival check refuses changes nothing. A medium also lowers
    the capture time of its sequence when the medium is older than the sequence's first, since
    that time derives from the media (D-235).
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
        places = record.type == "CardMedium" and places_medium(record)
        # Once a discarded card withdrew every recording of a medium, the medium is gone, also when
        # a record that leaves the row to an import arrives later, and the next import copies the
        # file (UC-14 V15.2, MI18).
        keeps_row = not _leaves_row_to_import(record)
        # Such a record has no row to write when it arrives before every recording of its medium,
        # so its first handing keeps its body for the recording that gives the row (MC10).
        waits = not keeps_row and not _kept(row)
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        RowRecordRow.insert(
            record=str(record.identifier),
            record_type=record.type,
            row=row,
            discarded=False,
            keeps_row=keeps_row,
            # Only a placement gives a sequence. An act on a computer that lacks the grouping names
            # the sequence that the photo would open, which no row may hold (MI19).
            sequence=str(record.body["sequence"]) if places else None,
            recorded_at=to_column(record.time),
            body=json.dumps(record.body) if waits else None,
            computer=str(record.key),
        ).on_conflict_ignore().execute()
        if record.type == "CardMedium":
            # A change may arrive before the recording that gives the medium its rows.
            file_changes.keep(record, counts=arrival is not None)
        if waits:
            return
        if record.type == "CardMedium":
            self._write_medium(record, models, row)
            return
        body = _body_to_write(record, models)
        if body is not None:
            if record.type == "BroughtPhoto":
                # The check marks a brought photo as it marks a card's medium, so the record
                # that gave the photo, handed again, must not clear the mark (UC-10 E20.2).
                store_marks.keep_over_record(body)
            _write_rows(body, models)
        refresh_backed_up(record.type, row)
        refresh_incomplete(record.type, row)

    def _write_medium(self, record: Record, models: Sequence[type[peewee.Model]], row: str) -> None:
        """Write the columns that a medium's record gives its rows, then derive what they change.

        The medium's rows are read once before the write. Card.backedUp and Sequence.incomplete
        are derived again only when the record changed a column that they read (MC10).
        """
        before = _MediumColumns.of(row)
        medium = MediaId(uuid.UUID(row))
        standing = file_changes.standing_of(medium)
        file_changes.note_gone(medium, standing)
        body = _body_to_write(record, models)
        if body is None:
            shown = self._show_standing(row, before, standing)
            _refresh_after_medium(before, self._follow_placement(row, shown))
            return
        body.update(file_changes.columns_of(standing))
        body["sequence"] = _placed_sequence(row) or body["sequence"]
        # Only the Field register's record sets a reference distance (D-1088), and a medium's
        # record made on a computer that had not received it carries none, so the row keeps the
        # distance it holds.
        if before is not None:
            body["reference_distance_metres"] = before.reference_distance_metres
        # The check of the cloud store marks a medium on this computer alone, and a record that
        # still carries the state before the mark must not clear it (UC-10 E20.2).
        store_marks.keep_over_record(body)
        _write_rows(body, models)
        self._lower_capture_time(body)
        _refresh_after_medium(before, _MediumColumns.of_body(body, left_out=standing.left_out))

    @staticmethod
    def _show_standing(
        row: str, medium: "_MediumColumns | None", standing: FileStanding
    ) -> "_MediumColumns | None":
        """Show the state of a file whose other columns a later record gave.

        An erasure that arrives after a later move changes no column of the move, and its state
        still shows, since it is final (D-956).

        Returns:
            The medium's columns with the state that shows, or as they were when it stays.
        """
        if medium is None:
            return None
        columns: Body = {"id": row, **file_changes.columns_of(standing)}
        store_marks.keep_over_record(columns)
        del columns["id"]
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
        MediaRow.update(columns).where(MediaRow.id == row).execute()
        return dataclasses.replace(
            medium, file_state=str(columns["file_state"]), left_out=standing.left_out
        )

    def _follow_placement(
        self, row: str, medium: "_MediumColumns | None"
    ) -> "_MediumColumns | None":
        """Move a medium whose columns a later record gave into the latest placement's sequence.

        A later record keeps the medium's columns, while the sequence follows the latest placement
        by identifier (MI19), which a record made earlier may still be.

        Returns:
            The medium's columns after the move, or as they were when it stays.
        """
        placed = _placed_sequence(row)
        if placed is None or medium is None or medium.sequence == placed:
            return medium
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
        CardMediumRow.update(sequence=placed).where(CardMediumRow.id == row).execute()
        self._lower_capture_time({"timestamp": medium.timestamp, "sequence": placed})
        return dataclasses.replace(medium, sequence=placed)

    @staticmethod
    def _lower_capture_time(body: Mapping[str, JsonValue]) -> None:
        # ISO texts of one form, in UTC with microseconds, order like the instants they write.
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
        SequenceRow.update(captured_at=body["timestamp"]).where(
            (SequenceRow.id == body["sequence"]) & (SequenceRow.captured_at > body["timestamp"])
        ).execute()


def _write_rows(body: Body, models: Sequence[type[peewee.Model]]) -> None:
    """Write each table's columns of a body as the row with the body's identifier."""
    for model in models:
        values = {name: body[name] for name in _columns(model)}
        model.insert(**values).on_conflict_replace().execute()


@dataclasses.dataclass(frozen=True, slots=True)
class _MediumColumns:
    """The columns of a medium that the record handler reads before it writes the medium again.

    Attributes:
        card: The medium's card.
        sequence: The sequence that holds the medium.
        file_state: The state of its file, a value of FileState.
        timestamp: Its corrected time, which lowers its sequence's capture time.
        reference_distance_metres: The distance that the Field register recorded, if any.
        left_out: Whether its sequence is answered without the file, which is gone (D-302).
    """

    card: str
    sequence: str
    file_state: str
    timestamp: str
    reference_distance_metres: float | None
    left_out: bool = False

    @classmethod
    def of(cls, row: str) -> "_MediumColumns | None":
        """Read a medium's columns, or None for a medium without rows."""
        found = (
            CardMediumRow.select(
                CardMediumRow.card,
                CardMediumRow.sequence,
                MediaRow.file_state,
                CardMediumRow.timestamp,
                CardMediumRow.reference_distance_metres,
            )
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .where(CardMediumRow.id == row)
            .tuples()
            .first()
        )
        if found is None:
            return None
        return dataclasses.replace(
            cls(*found), left_out=file_changes.is_left_out(MediaId(uuid.UUID(row)))
        )

    @classmethod
    def of_body(cls, body: Body, *, left_out: bool) -> "_MediumColumns":
        """Give the columns that a medium's body writes, beside a decision on its sequence."""
        distance = body["reference_distance_metres"]
        return cls(
            card=str(body["card"]),
            sequence=str(body["sequence"]),
            file_state=str(body["file_state"]),
            timestamp=str(body["timestamp"]),
            reference_distance_metres=None if distance is None else float(cast("float", distance)),
            left_out=left_out,
        )

    @property
    def erased(self) -> bool:
        """Whether the file was erased, which leaves the medium out of its card's backup (D-956)."""
        return self.file_state == FileState.ERASED.value

    @property
    def missed(self) -> bool:
        """Whether the sequence is answered without the file, so it is incomplete (D-302)."""
        return self.left_out or self.file_state == FileState.LOST.value


def _refresh_after_medium(before: "_MediumColumns | None", after: "_MediumColumns | None") -> None:
    """Derive Card.backedUp and Sequence.incomplete again where a medium's record changed them.

    A card's backedUp reads which of its media were erased and which have a counting copy, and
    a sequence's incomplete reads which of its media it is answered without. A medium's record
    therefore changes the first only when the medium joins or leaves a card or its file turns
    erased or back, and the second only when the sequence went without the medium before the
    record or does so after it. A medium that leaves a card or a sequence changes the old one too.
    The grouping of a card writes half its records to move media whose files are whole, so it
    derives neither (UC-15 E2.2; D-863, D-302).

    Args:
        before: The medium's columns before the record, or None for a medium it creates.
        after: The medium's columns after the record, or None when the medium has no rows.
    """
    if after is None:
        return
    if before is None or (before.card, before.erased) != (after.card, after.erased):
        cards = {after.card} if before is None else {before.card, after.card}
        _derive_backed_up(CardRow.id.in_(sorted(cards)))
    if (before is not None and before.missed) or after.missed:
        sequences = {after.sequence} if before is None else {before.sequence, after.sequence}
        _derive_incomplete(SequenceRow.id.in_(sorted(sequences)))


def refresh_backed_up(record_type: str, identifier: str) -> None:
    """Derive Card.backedUp again for the cards that a record may change (UC-15 E2.2; D-863).

    A card counts as backed up while each of its media that was not erased has a copy that
    counts as verified, on a place not recorded lost (D-913, D-956). The cards to derive follow
    from the record: a copy names its medium's card, a place every card with a copy there, and a
    card or a medium its own card. Each query takes its cards as a subquery, never as a list of
    identifiers, since a place can hold a season and SQLite binds at most 32,766 values. The
    record handler derives after a medium's record through _refresh_after_medium, which reads
    what the record changed.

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
    _derive_backed_up(cards)


def _derive_backed_up(cards: peewee.Expression) -> None:
    """Derive Card.backedUp of the cards that the expression selects, from their media's copies."""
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

    A sequence is incomplete while its annotators answer from the media that remain (not_set of
    mark_medium_lost). That holds while the sequence stays in annotation and a medium of it is
    lost, or is gone and a coordinator decided on it as on a lost one (UC-14 E13.2, UC-16 E10.2).
    A medium's record names its sequence, and a sequence's record is its own.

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
    _derive_incomplete(sequences)


def _derive_incomplete(sequences: peewee.Expression) -> None:
    """Derive Sequence.incomplete of the sequences that the expression selects, from their media."""
    missed = (
        CardMediumRow.select(CardMediumRow.id)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(
            (CardMediumRow.sequence == SequenceRow.id)
            & (
                (MediaRow.file_state == FileState.LOST.value)
                | MediaRow.id.in_(
                    GoneMediumRow.select(GoneMediumRow.media).where(GoneMediumRow.left_out)
                )
            )
        )
    )
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    SequenceRow.update(incomplete=peewee.fn.EXISTS(missed) & ~SequenceRow.withdrawn).where(
        sequences
    ).execute()


class RemovalHandler:
    """Applies a record of removal: the row that it names leaves the module's file (D-228).

    A second handing finds no row and deletes nothing (C52 of D-1079). A record of the row made
    after the removal keeps the row, whatever the order of arrival (D-694, MC10). A removal that
    the arrival check refuses removes nothing, and a replay of the arrived records gives the row
    back.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Delete the row that the removal names.

        Args:
            record: The removal; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        del arrival  # A removal ends its row wherever it arrived.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        if record.version != RECORD_VERSION or set(record.body) != {"id"}:
            message = f"{record.type} record {record.identifier} does not fit version 1"
            raise ValueError(message)
        row = str(record.body["id"])
        # The removal joins the records behind its row, so a record of the row made before the
        # removal and arriving after it gives no row back (MC10, D-694).
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        RowRecordRow.insert(
            record=str(record.identifier),
            record_type=record.type,
            row=row,
            discarded=False,
            keeps_row=False,
            recorded_at=to_column(record.time),
            computer=str(record.key),
        ).on_conflict_ignore().execute()
        if _latest_after(row, record) is not None:
            return
        model = REMOVED_FROM[record.type]
        identifier = getattr(model, "id")  # noqa: B009  # Peewee's Model declares no id.
        peewee.ModelDelete(model).where(identifier == row).execute()


def _leaves_row_to_import(record: Record) -> bool:
    """Tell whether a record leaves its medium's row to the import of the file (MI18).

    A placement brings no file, and neither does an act on one: a repair and a restore from
    «Papelera», which name themselves, the way to «Papelera» and a lost mark. A coordinator may act
    while an import that she then cancels still runs, and the next import must then copy the photo
    (UC-14 V15.2). ``places_medium`` alone takes an act on the first photo of a sequence for a
    recording. An erasure keeps the row itself, whichever sequence it names: PACHA keeps the
    medium's record, marked «borrado», so no later import copies the file again (UC-10 V7.2, D-956).
    """
    if record.type != "CardMedium" or file_changes.erases(record):
        return False
    acted = "act" in record.body or record.body["file_state"] in _STATES_OF_ACTS
    return acted or places_medium(record)


def _kept(row: str) -> bool:
    """Tell whether a counted record that keeps a row still gives it."""
    return bool(
        RowRecordRow.select()
        .where((RowRecordRow.row == row) & RowRecordRow.keeps_row & ~RowRecordRow.discarded)
        .exists()
    )


def _placed_sequence(row: str) -> str | None:
    """Give the sequence in which the latest counted placement puts a medium.

    A medium's first record names the sequence that the medium would open, and the grouping
    after the card's last file places the medium in the sequence it joins. Two computers may both
    record one file, so the other computer's first record can arrive after the grouping, and the
    records of one record file arrive in the order of their identifiers. The medium therefore
    stays where the latest grouping, move, regrouping or correction placed it, whatever the order
    of arrival, and a replay gives the same rows (UC-14 E16.1; MI19 and MC9 in
    docs/design/media.md; D-694).

    An erasure gives a sequence too when the grouping came before it, although it keeps the row
    (MI18).

    Args:
        row: The medium's identifier.

    Returns:
        The sequence, or None while no counted record places the medium.
    """
    latest = (
        RowRecordRow.select(RowRecordRow.sequence)
        .where(
            (RowRecordRow.row == row) & ~RowRecordRow.discarded & ~RowRecordRow.sequence.is_null()
        )
        .order_by(RowRecordRow.record.desc())
        .first()
    )
    return None if latest is None else str(latest.sequence)


def _latest_after(row: str, record: Record) -> RowRecordRow | None:
    """Give the latest counted record behind a row that was made after the given record."""
    return cast(
        "RowRecordRow | None",
        RowRecordRow.select()
        .where(
            (RowRecordRow.row == row)
            & ~RowRecordRow.discarded
            # ISO texts of one form, in UTC with microseconds, order like the instants they write.
            & (RowRecordRow.recorded_at > to_column(record.time))
        )
        .order_by(RowRecordRow.recorded_at.desc(), RowRecordRow.record.desc())
        .first(),
    )


def _body_to_write(record: Record, models: Sequence[type[peewee.Model]]) -> Body | None:
    """Give the columns that a record gives its row, or None when the row keeps its own.

    A row takes the body of the latest counted record behind it, so each computer ends with the
    same row in whatever order the records arrive (D-694). A record made earlier than one that
    already gave the row, or than the row's removal, therefore leaves it as it is. Within one
    instant, the record handled last gives the row, as at the record's author. A placement that
    waited for its medium's recording gives its body once the recording gives the row (MC10).

    Args:
        record: The record being applied.
        models: The tables of the record's type.

    Returns:
        The body to write, or None.
    """
    row = str(record.body["id"])
    later = _latest_after(row, record)
    if later is None:
        return dict(record.body)
    if later.record_type in REMOVED_FROM:
        return None
    identifier = getattr(models[0], "id")  # noqa: B009  # Peewee's Model declares no id.
    if models[0].select().where(identifier == row).exists():
        return None
    if later.body is not None:
        return cast("Body", json.loads(later.body))
    return dict(record.body)


def _check_columns(record: Record, models: Iterable[type[peewee.Model]]) -> None:
    """Refuse a body whose keys or values do not fit the record type's tables."""
    fields: dict[str, peewee.Field] = {}
    for model in models:
        # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
        fields.update(model._meta.fields)  # noqa: SLF001  # Peewee keeps them there.
    extra = ACT_KEYS.get(record.type, frozenset())
    if record.type == "CardMedium" and "act" in record.body:
        extra = REPAIR_KEYS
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
    medium: CardMediumRow,
    row: MediaRow,
    sequence: SequenceId,
    kept: Mapping[str, JsonValue] | None = None,
) -> dict[str, JsonValue]:
    """Give the body of a medium's record again, from its rows, with the sequence it joins.

    The grouping of a card writes each medium that joins another medium's sequence, whichever
    computer recorded it first, so the body comes from the rows (UC-14 E16.1).

    Args:
        medium: The medium's row of the table «card_medium».
        row: The medium's row of the table «media».
        sequence: The sequence that the medium joins.
        kept: The state that the records gave the medium before the check of the cloud store
            marked it, or None when it carries no mark. The mark stays on this computer, so the
            record carries the state before it (UC-10 E20.2).

    Returns:
        One key per column of the medium's two tables, as ``body_of`` gives them.
    """
    return medium_body(medium, row, {**(kept or {}), "sequence": str(sequence)})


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


def is_path_taken(path: PurePosixPath) -> bool:
    """Tell whether a medium of any card keeps its file at a path. Read it inside ``own.bound()``.

    The column compares without the case of the letters A to Z, because Windows, macOS and OneDrive
    take ``IMG_0042.JPG`` and ``img_0042.jpg`` for one file (MR9 in docs/design/media.md).

    Args:
        path: The path inside the local store, which the cloud store shares.

    Returns:
        True when a recorded medium has the path, also one whose file is lost or erased.
    """
    return bool(CardMediumRow.select().where(CardMediumRow.store_path == str(path)).exists())


def recorded_path(medium: MediaId) -> PurePosixPath | None:
    """Give the path of a medium's file, as its import recorded it. Read it inside ``own.bound()``.

    A freeing asks for the path of each of its files, so the query reads that column alone and not
    the whole row (QF7 in docs/design/media.md; D-1114).

    Args:
        medium: The medium.

    Returns:
        The path, or None for a medium of no card, such as a photo that an expert brought.
    """
    row = (
        CardMediumRow.select(CardMediumRow.store_path)
        .where(CardMediumRow.id == str(medium))
        .get_or_none()
    )
    return None if row is None else PurePosixPath(str(row.store_path))


def media_recorded_by(media: Iterable[MediaId], computer: ComputerKeyId) -> set[MediaId]:
    """Tell which media a computer recorded from a card. Read it inside ``own.bound()``.

    Only the import of the card writes a recording. The grouping's record and a move's only place
    the medium (MC9), and an erasure keeps the medium's row without bringing a file (MI38). A
    discarded card withdraws the recordings of its import, so they no longer count (UC-14 E16.1).

    Args:
        media: The media to ask about.
        computer: The computer's key, by its full fingerprint.

    Returns:
        The media among them whose recording that computer signed.
    """
    wanted = sorted(str(medium) for medium in media)
    recorded: set[MediaId] = set()
    for start in range(0, len(wanted), _CHUNK):
        rows = RowRecordRow.select(RowRecordRow.row).where(
            RowRecordRow.row.in_(wanted[start : start + _CHUNK])
            & (RowRecordRow.record_type == "CardMedium")
            & file_changes.brought_a_file()
            & (RowRecordRow.computer == str(computer))
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        recorded.update(MediaId(uuid.UUID(found.row)) for found in rows)
    return recorded


def latest_medium_records(media: Iterable[MediaId]) -> dict[MediaId, RecordId]:
    """Give, for each medium, the latest counted record behind its row, which an act supersedes.

    Read it inside ``own.bound()``. Each record identifier is a UUID version 7 that starts with
    its time (new_record_id), so the greatest identifier that no discarded card names is the
    latest. Only a medium's own records give a row with its identifier.

    Args:
        media: The media that an act changes.

    Returns:
        The latest record of each medium; a medium without a counted record is absent.
    """
    wanted = sorted(str(medium) for medium in media)
    latest: dict[MediaId, RecordId] = {}
    # The greatest identifier takes the column's own name, so each row reads it as its record.
    newest = peewee.fn.MAX(RowRecordRow.record).alias("record")
    for start in range(0, len(wanted), _CHUNK):
        rows = (
            RowRecordRow.select(RowRecordRow.row, newest)
            .where(RowRecordRow.row.in_(wanted[start : start + _CHUNK]) & ~RowRecordRow.discarded)
            .group_by(RowRecordRow.row)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for found in rows:
            latest[MediaId(uuid.UUID(found.row))] = RecordId(uuid.UUID(found.record))
    return latest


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


def folder_name_pattern() -> str | None:
    """Give the pattern of the organisation's folder names, read inside ``own.bound()``.

    Returns:
        The pattern, or None before a coordinator saved one (UC-14 V9.1).
    """
    row = FolderNamePatternRow.get_or_none()
    return None if row is None else str(row.pattern)


def folder_mappings() -> dict[str, StationId]:
    """Give the station of each folder name that a coordinator mapped, read inside ``own.bound()``.

    Returns:
        The station of each mapped name (UC-14 V9.2).
    """
    rows = FolderMappingRow.select(FolderMappingRow.folder_name, FolderMappingRow.station)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {str(row.folder_name): StationId(uuid.UUID(row.station)) for row in rows}


def imported_cards() -> tuple[set[str], set[VisitId]]:
    """Give the labels of the cards imported so far and the visits that hold them.

    Read it inside ``own.bound()``.

    Returns:
        The labels, and the visits that took those cards out (D-651).
    """
    rows = CardRow.select(CardRow.label, CardRow.taken_out_at)
    labels: set[str] = set()
    visits: set[VisitId] = set()
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for row in rows:
        labels.add(str(row.label))
        if row.taken_out_at is not None:
            visits.add(VisitId(uuid.UUID(row.taken_out_at)))
    return labels, visits


def _medium_of(
    media: MediaRow, card_medium: CardMediumRow, kept: Mapping[str, JsonValue] | None = None
) -> domain.CardMedium:
    """Read a medium back from its two rows, as body_of wrote them.

    Args:
        media: The medium's row of the table «media».
        card_medium: The medium's row of the table «card_medium».
        kept: The three columns of the state that the records gave the medium before the check
            of the cloud store marked it, or None when the row carries no mark.
    """
    # The mark lives in the row of this computer alone, and a record that this computer writes
    # from the medium must never carry it, so every reader of these rows sees the state that the
    # records gave (UC-10 E20.2; SC4 in docs/design/media.md).
    shown: Mapping[str, object] = (
        {
            "file_state": media.file_state,
            "file_state_reason": media.file_state_reason,
            "file_state_since": media.file_state_since,
        }
        if kept is None
        else kept
    )
    reason = shown["file_state_reason"]
    return domain.CardMedium(
        id=MediaId(uuid.UUID(media.id)),
        kind=MediaKind(media.kind),
        fingerprint=Fingerprint(media.fingerprint),
        size_bytes=int(media.size_bytes),
        imported_at=dt.datetime.fromisoformat(media.imported_at),
        file_state=FileState(str(shown["file_state"])),
        file_state_reason=None if reason is None else str(reason),
        file_state_since=_instant(shown["file_state_since"]),
        file_public=bool(media.file_public),
        imported_by=PersonId(uuid.UUID(media.imported_by)),
        file_name=card_medium.file_name,
        capture_method=CaptureMethod(card_medium.capture_method),
        camera_timestamp=dt.datetime.fromisoformat(card_medium.camera_timestamp),
        timestamp=dt.datetime.fromisoformat(card_medium.timestamp),
        time_confirmed=bool(card_medium.time_confirmed),
        time_unrecoverable=bool(card_medium.time_unrecoverable),
        carries_gps=bool(card_medium.carries_gps),
        shared_copy_fingerprint=(
            None
            if card_medium.shared_copy_fingerprint is None
            else Fingerprint(card_medium.shared_copy_fingerprint)
        ),
        marked_camera_setup=bool(card_medium.marked_camera_setup),
        camera_make=card_medium.camera_make,
        camera_model=card_medium.camera_model,
        camera_serial_number=card_medium.camera_serial_number,
        duration=_duration(card_medium.duration),
        reference_distance_metres=card_medium.reference_distance_metres,
        is_night=None if card_medium.is_night is None else bool(card_medium.is_night),
        analysis_use=AnalysisUse(card_medium.analysis_use),
        deployment=DeploymentId(uuid.UUID(card_medium.deployment)),
        sequence=SequenceId(uuid.UUID(card_medium.sequence)),
        card=CardId(uuid.UUID(card_medium.card)),
        store_path=PurePosixPath(card_medium.store_path),
        moved_from=(
            None
            if card_medium.moved_from is None
            else DeploymentId(uuid.UUID(card_medium.moved_from))
        ),
    )


def _media_where(condition: peewee.Expression) -> list[domain.CardMedium]:
    """Read the media whose card_medium row meets a condition, in the order of their paths.

    One query joins the medium's two rows, so it binds only the condition's values: a card of a
    season holds up to 390,000 files (QA-6), and SQLite binds at most 32,766 values at once. A
    medium that the check of the cloud store marked shows the state that the records gave it,
    since the objects of these loaders end in records and the mark never leaves this computer
    (UC-10 E20.2).
    """
    rows = (
        CardMediumRow.select(CardMediumRow, MediaRow)
        .join(MediaRow, on=CardMediumRow.id == MediaRow.id, attr="media_row")
        .where(condition)
        .order_by(CardMediumRow.store_path)
    )
    kept = store_marks.kept_by_medium()
    media: list[domain.CardMedium] = []
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    for row in rows:
        joined: MediaRow = getattr(row, "media_row")  # noqa: B009  # Peewee adds the joined row.
        media.append(_medium_of(joined, row, kept.get(joined.id)))
    return media


def card_media(card: CardId) -> list[domain.CardMedium]:
    """Load every medium of a card. Read it inside ``own.bound()``.

    Args:
        card: The card.

    Returns:
        The media, in the order of their paths in the store.
    """
    return _media_where(CardMediumRow.card == str(card))


def marked_setups(media: Iterable[domain.CardMedium]) -> frozenset[MediaId]:
    """Pick the media that show the setup of their camera. Call it inside ``own.bound()``.

    A coordinator marks a medium at its import, and its record keeps that mark. An annotator marks
    a whole sequence, whose mark holds while her answer does, so the medium's row and its later
    records never take it: the mark follows the sequence that holds the medium now (UC-14 E4.1,
    UC-02 V8.2, D-421).

    Args:
        media: The media.

    Returns:
        The identifiers of the media that carry either mark.
    """
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    marked = {row.sequence for row in SetupSequenceRow.select()}
    return frozenset(
        medium.id
        for medium in media
        if medium.marked_camera_setup or str(medium.sequence) in marked
    )


def media_named(media: Iterable[MediaId]) -> list[domain.CardMedium]:
    """Load the media that a selection names. Read it inside ``own.bound()``.

    Args:
        media: The media's identifiers; one that names no medium gives nothing.

    Returns:
        The media found, in the order of their paths in the store.
    """
    wanted = sorted(str(medium) for medium in media)
    found: list[domain.CardMedium] = []
    for start in range(0, len(wanted), _CHUNK):
        found.extend(_media_where(CardMediumRow.id.in_(wanted[start : start + _CHUNK])))
    return sorted(found, key=lambda medium: str(medium.store_path))


def sequence_media(sequences: Iterable[SequenceId]) -> dict[SequenceId, list[domain.CardMedium]]:
    """Load every medium of some sequences, by sequence. Read it inside ``own.bound()``.

    Args:
        sequences: The sequences.

    Returns:
        The media of each sequence; a sequence without media is absent.
    """
    wanted = sorted(str(sequence) for sequence in sequences)
    held: defaultdict[SequenceId, list[str]] = defaultdict(list)
    for start in range(0, len(wanted), _CHUNK):
        rows = CardMediumRow.select(CardMediumRow.id, CardMediumRow.sequence).where(
            CardMediumRow.sequence.in_(wanted[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows:
            held[SequenceId(uuid.UUID(row.sequence))].append(row.id)
    media = {
        str(m.id): m
        for m in media_named(MediaId(uuid.UUID(i)) for ids in held.values() for i in ids)
    }
    return {sequence: [media[i] for i in ids] for sequence, ids in held.items()}


def find_sequences(sequences: Iterable[SequenceId]) -> dict[SequenceId, domain.Sequence]:
    """Load some sequences by their identifiers. Read it inside ``own.bound()``.

    Args:
        sequences: The sequences.

    Returns:
        Each sequence that the file holds, by its identifier.
    """
    wanted = sorted(str(sequence) for sequence in sequences)
    found: dict[SequenceId, domain.Sequence] = {}
    for start in range(0, len(wanted), _CHUNK):
        rows = SequenceRow.select().where(SequenceRow.id.in_(wanted[start : start + _CHUNK]))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows:
            sequence = domain.Sequence(
                id=SequenceId(uuid.UUID(row.id)),
                captured_at=dt.datetime.fromisoformat(row.captured_at),
                withdrawn=bool(row.withdrawn),
                incomplete=bool(row.incomplete),
                in_repair=bool(row.in_repair),
                complete=bool(row.complete),
                confidence=row.confidence,
                is_night=bool(row.is_night),
                disagrees_with_comparison_model=bool(row.disagrees_with_comparison_model),
            )
            found[sequence.id] = sequence
    return found


def sequences_annotation_holds(sequences: Iterable[SequenceId]) -> set[SequenceId]:
    """Tell which sequences an answer or an open batch holds. Read it inside ``own.bound()``.

    Args:
        sequences: The sequences to ask about.

    Returns:
        The ones that a hold names.
    """
    wanted = sorted(str(sequence) for sequence in sequences)
    held: set[SequenceId] = set()
    for start in range(0, len(wanted), _CHUNK):
        rows = HeldSequenceRow.select(HeldSequenceRow.sequence).where(
            HeldSequenceRow.sequence.in_(wanted[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        held.update(SequenceId(uuid.UUID(row.sequence)) for row in rows)
    return held


def file_states(fingerprints: Iterable[str]) -> dict[str, FileState]:
    """Give the file state of each medium that holds one of some fingerprints.

    Read it inside ``own.bound()``.

    Args:
        fingerprints: The SHA-256 of each file of a card folder (D-584).

    Returns:
        The state of each fingerprint that a medium holds.
    """
    wanted = sorted(set(fingerprints))
    found: dict[str, FileState] = {}
    for start in range(0, len(wanted), _CHUNK):
        rows = MediaRow.select(MediaRow.fingerprint, MediaRow.file_state).where(
            MediaRow.fingerprint.in_(wanted[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found.update({str(row.fingerprint): FileState(row.file_state) for row in rows})
    return found


def deployment_media(deployment: DeploymentId) -> list[domain.CardMedium]:
    """Load every medium that a deployment holds. Read it inside ``own.bound()``.

    Args:
        deployment: The deployment.

    Returns:
        The media, in the order of their paths in the store.
    """
    return _media_where(CardMediumRow.deployment == str(deployment))


def sequence_holds(
    sequences: Iterable[SequenceId],
) -> tuple[set[SequenceId], dict[SequenceId, BatchId]]:
    """Read which sequences an answer holds and which open batch holds each other one.

    Read it inside ``own.bound()``. Media notes both holds from Annotation's records (D-681).

    Args:
        sequences: The sequences.

    Returns:
        The answered sequences, then the batch that holds each sequence an open batch holds.
    """
    wanted = sorted(str(sequence) for sequence in sequences)
    answered: set[SequenceId] = set()
    batches: dict[SequenceId, BatchId] = {}
    for start in range(0, len(wanted), _CHUNK):
        rows = (
            HeldSequenceRow.select()
            .where(HeldSequenceRow.sequence.in_(wanted[start : start + _CHUNK]))
            .order_by(HeldSequenceRow.id)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows:
            sequence = SequenceId(uuid.UUID(row.sequence))
            if row.hold == domain.SequenceHold.ANSWERED.value:
                answered.add(sequence)
            elif row.batch is not None:
                batches.setdefault(sequence, BatchId(uuid.UUID(row.batch)))
    return answered, batches


@dataclasses.dataclass(frozen=True)
class DiscardedImport:
    """What this computer noted of a card that a cancel discarded whole (UC-14 V10.2; MQ12).

    Attributes:
        discarded_at: When the cancel discarded it.
        removed_files: The copies of the card's files that the cancel removed.
    """

    discarded_at: dt.datetime
    removed_files: int


def note_discarded_import(card: CardId, discarded_at: dt.datetime, removed_files: int) -> None:
    """Note that a cancel discarded a card whole. Write it inside ``own.transaction()``.

    Nothing of the card may reach the cloud store (D-574), so the note stays on this computer,
    and a second cancel of the card replaces the first one's note. A cancel of a later import
    keeps the card that an earlier import made, so the read leaves such a card out (MI32).

    Args:
        card: The card of the cancelled import.
        discarded_at: When the cancel discarded it.
        removed_files: The copies of the card's files that the cancel removed.
    """
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    DiscardedImportRow.insert(
        card=str(card), discarded_at=to_column(discarded_at), removed_files=removed_files
    ).on_conflict_replace().execute()


def discarded_imports(cards: Iterable[CardId]) -> dict[CardId, DiscardedImport]:
    """Give the cards that a cancel on this computer discarded and that no import made again.

    Read it inside ``own.bound()``.

    Args:
        cards: The cards to look for.

    Returns:
        What the cancel noted of each such card.
    """
    wanted = sorted(str(card) for card in cards)
    found: dict[CardId, DiscardedImport] = {}
    for start in range(0, len(wanted), _CHUNK):
        chunk = wanted[start : start + _CHUNK]
        rows = DiscardedImportRow.select().where(DiscardedImportRow.card.in_(chunk))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows:
            # A card that a later import made again is no longer discarded (UC-14 V10.2).
            if CardRow.get_or_none(CardRow.id == row.card) is not None:
                continue
            moment = dt.datetime.fromisoformat(str(row.discarded_at))
            found[CardId(uuid.UUID(row.card))] = DiscardedImport(moment, int(row.removed_files))
    return found
