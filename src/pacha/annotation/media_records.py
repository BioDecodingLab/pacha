"""Annotation's reactions to Media's records: sequences in repair and withdrawn sequences.

Nobody answers from damaged media (D-301). Media writes two record types that change what a
batch offers, and Annotation reacts to each (D-1056):

- A ``CardMedium`` record gives one medium's file state. A medium whose file is unreadable puts
  its sequence in repair, and so does a repair that names a medium in «Papelera» or erased. The
  sequence stays in its batches, but nobody's work counts it while it waits for such a medium; its
  return time then lets the next sequence shown place it at the end of an open batch.
  ``restore_from_backup`` and ``change_file_state`` bring a file back. ``mark_medium_lost`` marks
  a damaged file lost, or decides on a gone file as on a lost one, so the sequence is answered
  from the media that remain (UC-16 E10, UC-48 E8; D-302).
- A ``Sequence`` record whose flag ``withdrawn`` is 1 withdraws its sequence from annotation,
  after a lost medium or once every medium of it is in «Papelera» or erased
  (``remove_sequence_from_batch``). The sequence leaves every batch that holds it, and a batch
  that a late record gives it never holds it (D-302, D-537).

Each of these acts counts once its record arrives (D-370), so a reaction runs at the record's
first handing with an arrival that counts. A waiting record or a refused one changes nothing,
and no reaction is ever undone. A reaction keeps the facts it needs in Annotation's own file,
since it never reads Media's file (D-1057). A sequence's repair derives from its media's records
in time order, so it does not depend on the order in which they arrive (D-371). A replay
rebuilds the same rows, and a second handing finds its facts kept and changes nothing (C52 of
D-1079, D-1091).
"""

import contextlib
import datetime as dt
import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from typing import Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.arrived_state import HELD_BY_ARRIVED_RECORDS
from pacha.annotation.batch_records import complete_batch_without_sequences
from pacha.shared_kernel.enumerations import FileState, MembershipEnd
from pacha.shared_kernel.file_standing import (
    REPAIRS,
    FileChange,
    FileStanding,
    NamedAct,
    change_in,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import BatchId, CardId, MediaId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Fingerprint

CARD_MEDIUM: Final = "CardMedium"
"""The record type by which Media writes one medium of a card, its file state included."""

SEQUENCE: Final = "Sequence"
"""The record type by which Media writes one sequence, its withdrawal included."""

MEDIA_TABLES: Final = ("medium_file_state", "sequence_repair", "sequence_withdrawal")
"""The tables that only these handlers write, which a replay clears and rebuilds.

A query of a batch's work leaves out each sequence whose row of ``sequence_repair`` has
``in_repair`` set, so a sequence in repair never holds a batch open (UC-02 E1.2, V12).
"""

# A membership or a held field that a withdrawal frees ends at the later of its own start and
# the withdrawal, since a batch cut after the withdrawal never held the sequence (D-537). Both
# instants are UTC text in the one form of to_column, so their text order is the order of the
# trusted times (D-371).
_CLOSE_MEMBERSHIPS: Final = (
    "UPDATE batch_membership SET held = 0, freed_because = :why,"
    " period = json_set(period, '$.end', max(json_extract(period, '$.start'), :at))"
    " WHERE sequence = :sequence AND held = 1"
)
_BATCHES_OF: Final = "SELECT DISTINCT batch FROM batch_membership WHERE sequence = ? ORDER BY batch"
# A field that its holder escalated ends here too while that record waits, since the review batch
# still holds the field on every other computer (D-370).
_CLOSE_HELD_FIELDS: Final = (
    "UPDATE held_field AS h SET held = 0,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " period = json_remove("
    "json_set(period, '$.end', max(json_extract(period, '$.start'), :at)), '$.waiting')"
    f" WHERE {HELD_BY_ARRIVED_RECORDS} AND field_of_a_sequence IN"
    " (SELECT id FROM field_of_a_sequence WHERE sequence = :sequence)"
)

# Every record of every medium that a sequence ever held, by time and then by identifier, the
# order in which D-371 and D-1091 place two acts. Within one instant the recording of a file comes
# before any act on it, as in Media's walk (GF9 in docs/design/media.md). The text of to_column
# orders like the instants.
_MEDIA_RECORDS_OF: Final = (
    "SELECT medium, sequence, file_state, recorded_at, changed_at, act, is_import"
    " FROM medium_file_state"
    " WHERE medium IN (SELECT medium FROM medium_file_state WHERE sequence = ?)"
    " ORDER BY recorded_at, is_import DESC, record"
)


class _Body(BaseModel):
    """The keys of a record's body that a reaction reads; the writer owns the other keys."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _MediumBody(_Body):
    """The keys of a CardMedium body, as Media writes the columns of its medium."""

    id: MediaId
    sequence: SequenceId
    card: CardId
    fingerprint: Fingerprint
    file_state: FileState
    file_state_since: AwareDatetime | None = None
    act: NamedAct | None = None
    since: AwareDatetime | None = None


class _SequenceBody(_Body):
    """The keys of a Sequence body, as Media writes the columns of its sequence."""

    id: SequenceId
    withdrawn: Literal[0, 1]


def _read[B: _Body](reading: type[B], record: Record, arrival: ArrivalKey | None) -> B | None:
    """Read the keys that a reaction needs, from a record that arrived and counts.

    Args:
        reading: The model of the keys that the reaction needs.
        record: The record.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        The keys, or None when the record waits, was refused or lacks the keys. A body without
        the keys changes nothing and holds back no record behind it (D-370).
    """
    counted = arrival is not None and record.verdict is Verdict.COUNTS
    # Pydantic in strict mode checks every body at this boundary (D-1047, C3 of D-1063), and its
    # JSON reading takes an identifier from the text that the body wrote.
    with contextlib.suppress(ValidationError):
        return reading.model_validate_json(json.dumps(record.body)) if counted else None
    return None


@dataclass(frozen=True, slots=True)
class RepairState:
    """Whether a sequence is in repair now, and when its last repair ended (D-301).

    Attributes:
        in_repair: Whether the sequence waits now for a medium that is unreadable or gone.
        returned_at: The time of the record that ended its last repair, or None when it never
            left repair.
    """

    in_repair: bool = False
    returned_at: dt.datetime | None = None

    def after(self, *, in_repair: bool, at: dt.datetime) -> "RepairState":
        """Give the state that follows a record made at a given time.

        A sequence returns from repair when the last medium that it waits for opens again, is
        marked lost, is decided on as a lost one or leaves it, and the record that does so gives
        the time of the return.

        Args:
            in_repair: Whether the sequence waits for a medium after the record.
            at: The record's trusted time (D-371).

        Returns:
            The new state, equal to this one when the record changes nothing.
        """
        if self.in_repair and not in_repair:
            return RepairState(in_repair=False, returned_at=at)
        return RepairState(in_repair=in_repair, returned_at=self.returned_at)


def _repair_of(connection: sqlite3.Connection, sequence: SequenceId) -> RepairState:
    row = connection.execute(
        "SELECT in_repair, returned_at FROM sequence_repair WHERE sequence = ?", (str(sequence),)
    ).fetchone()
    if row is None:
        return RepairState()
    returned = None if row[1] is None else dt.datetime.fromisoformat(str(row[1]))
    return RepairState(in_repair=bool(row[0]), returned_at=returned)


@dataclass(frozen=True, slots=True)
class _WaitingMedium:
    """A medium's file and whether its sequence waits for it, after some of its records.

    Attributes:
        standing: The state of its file, by the rule that Media follows too.
        waits: Whether nobody can answer the sequence until the coordinator acts on the file.
    """

    standing: FileStanding = field(default_factory=FileStanding)
    waits: bool = False

    def after(self, change: FileChange) -> "_WaitingMedium":
        """Give the medium that follows one more record.

        A sequence waits for an unreadable file. It waits for a file that is gone only once a
        repair named the file, since until then nobody met its mark, and it stops waiting when
        the coordinator decides on the file as on a lost one (UC-16 E10.2, UC-48 E8.3; D-302).

        Args:
            change: What the record says of the file.

        Returns:
            The medium after the record.
        """
        standing = self.standing.after(change)
        if standing.is_gone:
            named = self.waits or change.act in REPAIRS
            return _WaitingMedium(standing, waits=named and not standing.left_out)
        return _WaitingMedium(standing, waits=standing.state is FileState.UNREADABLE)


def _derived_repair(connection: sqlite3.Connection, sequence: SequenceId) -> RepairState:
    """Walk the records of every medium that the sequence ever held, in time order.

    Each record gives its medium a sequence from its time until the medium's next record, and may
    change its file. A record that only repeats a state has no time of a change, so it moves
    the medium and leaves its file as it was. The sequence is in repair while it waits for a
    medium that it holds, and the record after which it waits for none gives the time of its
    return.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.

    Returns:
        The sequence's repair after the last record.
    """
    state, awaited = RepairState(), set[str]()
    media: dict[str, _WaitingMedium] = {}
    for medium, held_by, file_state, recorded_at, changed_at, act, is_import in connection.execute(
        _MEDIA_RECORDS_OF, (str(sequence),)
    ):
        media.setdefault(medium, _WaitingMedium())
        if changed_at is not None:
            change = FileChange(
                state=FileState(file_state),
                reason=None,
                # Annotation shows no time of a file's state, so its table keeps none.
                since=None,
                at=dt.datetime.fromisoformat(str(changed_at)),
                act=None if act is None else NamedAct(act),
                is_import=bool(is_import),
            )
            media[medium] = media[medium].after(change)
        if held_by == str(sequence) and media[medium].waits:
            awaited.add(medium)
        else:
            awaited.discard(medium)
        at = dt.datetime.fromisoformat(str(recorded_at))
        state = state.after(in_repair=bool(awaited), at=at)
    return state


def _refresh_repair(connection: sqlite3.Connection, sequence: SequenceId) -> None:
    """Derive again whether a sequence is in repair, and keep the result when it changed.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.
    """
    # A sequence that was never in repair keeps no row. An unreadable record holds its medium
    # until the medium's next record by time (D-371), so a later record never erases a repair
    # from the history, and a row once written is never deleted.
    after = _derived_repair(connection, sequence)
    if after == _repair_of(connection, sequence):
        return
    connection.execute(
        "INSERT OR REPLACE INTO sequence_repair (sequence, in_repair, returned_at)"
        " VALUES (?, ?, ?)",
        (str(sequence), int(after.in_repair), to_column(after.returned_at)),
    )


class MediumRepairHandler:
    """Keeps each record of a medium's file state, and derives its sequences' repair from them.

    A record made later may arrive first, since each computer sends its record files on its
    own, and a record made during an outage waits on its computer (D-370). The handler therefore
    keeps every record and derives a sequence's repair from their times, never from their
    arrival. Every computer then ends with the same rows, and Media's read model, which walks the
    changes of each file by the same rule, agrees with them (D-371, D-694).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record and derive again the repair of each sequence of its medium.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = _read(_MediumBody, record, arrival)
        if body is None:
            return
        # A record handed again finds its row kept, so the derivation below changes nothing. The
        # kernel tells a change of the file from a copy, so Media and this walk agree on it.
        try:
            change = change_in(record)
            changed_at = None if change is None else to_column(change.at)
        except (ValueError, OverflowError):
            # The body model checks no time of an import. It also takes texts that are no ISO time,
            # and an instant that leaves the calendar once it is put in UTC. Such a body changes
            # nothing and holds back no record behind it, as any body that the handler cannot read
            # (D-370).
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO medium_file_state"
            " (record, medium, sequence, file_state, recorded_at, changed_at, act, is_import)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                str(body.id),
                str(body.sequence),
                body.file_state.value,
                to_column(record.time),
                changed_at,
                None if body.act is None else body.act.value,
                int(change is not None and change.is_import),
            ),
        )
        # A record changes its medium's state until the medium's next record, so every sequence
        # that the medium ever joined may enter or leave repair. A medium that moved takes its
        # damage along, and the sequence it left may return (UC-14 V3).
        touched = self._connection.execute(
            "SELECT DISTINCT sequence FROM medium_file_state WHERE medium = ? ORDER BY sequence",
            (str(body.id),),
        ).fetchall()
        for (sequence,) in touched:
            _refresh_repair(self._connection, SequenceId(uuid.UUID(str(sequence))))


def withdraw_from_batches(connection: sqlite3.Connection, sequence: SequenceId) -> None:
    """Free a withdrawn sequence from every batch that still holds it (D-537).

    The membership and the held fields keep their rows, closed at the withdrawal, so the history
    shows where the sequence was (UC-06 V5). A sequence that was never withdrawn keeps its rows
    as they are. The handlers of memberships and held fields call this after each write, so a
    batch whose record arrives after the withdrawal never holds the sequence either.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.
    """
    row = connection.execute(
        "SELECT withdrawn_at FROM sequence_withdrawal WHERE sequence = ?", (str(sequence),)
    ).fetchone()
    if row is None:
        return
    values = {
        "why": MembershipEnd.WITHDRAWN_FROM_ANNOTATION.value,
        "at": str(row[0]),
        "sequence": str(sequence),
    }
    connection.execute(_CLOSE_MEMBERSHIPS, values)
    connection.execute(_CLOSE_HELD_FIELDS, values)


class SequenceWithdrawalHandler:
    """Takes a withdrawn sequence out of every batch, as for any withdrawn sequence (D-537)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the sequence's first withdrawal and free it from its batches.

        A Sequence record that does not withdraw its sequence changes nothing, and no later
        record brings a withdrawn sequence back, since Media gives no act that does (D-302).

        Args:
            record: A Sequence record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = _read(_SequenceBody, record, arrival)
        if body is None or arrival is None or body.withdrawn == 0:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO sequence_withdrawal (sequence, withdrawn_at, record)"
            " VALUES (?, ?, ?)",
            (str(body.id), to_column(record.time), str(record.identifier)),
        )
        withdraw_from_batches(self._connection, body.id)
        for (batch,) in self._connection.execute(_BATCHES_OF, (str(body.id),)).fetchall():
            # The sequence may have been the last one that a batch held, after the others were
            # completed in it (UC-02 V19.1, UC-06 V10.1).
            complete_batch_without_sequences(
                self._connection, BatchId(uuid.UUID(str(batch))), arrival
            )
