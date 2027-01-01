"""Notes the state of each field before and after the exchange that changed it (UC-10 main.2).

The report of an exchange lists each field of a sequence whose state differs before and after it.
The judge of the fields notes the states here while the records of the exchange pass, and
``FieldView`` reads the notes for the report (D-1038, D-1114).

A field answered per animal has one row for each track, and a note keeps its state over the rows
that count (D-269). One row alone would tell the wrong change: when two tracks prove to be one
animal, the answers of one row move to the other (UC-37), and a removal ends the row of its track.

A computer may receive a file whose stamps are earlier than those of a file it already applied. The
subscriber then replays every record in stamp order (C52 of D-1079), and the states of that pass
differ from those that the person saw. The notes therefore follow the order in which this computer
received the files:

- A record of a later exchange starts a new note, whose state before is the last state noted. A
  field without a note was Unannotated, since every record arrives in an exchange and each one
  that changes a state leaves a note.
- A record that arrived before the last one noted changes nothing, since a replay hands it on again.
- Any other record moves the state after.

For example, Iker's answer reaches a computer on Monday and leaves the species Open. Nadia's answer
has earlier stamps and arrives on Tuesday, and the replay makes the species Final at Iker's answer.
Tuesday's note still reads Open before and Final after.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.ports import ExchangesOfRecords
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.sequence_states import field_state
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FIELD_IN_A_REPORT, ExchangeLog, identifier_list

_STATES_NOW: Final = (
    "SELECT f.sequence, f.field,"  # noqa: S608  # nosec B608  # Joins a constant only.
    f" CASE WHEN {FIELD_IN_A_REPORT} THEN f.state END"
    " FROM field_of_a_sequence f WHERE (f.sequence, f.field) IN"
    "  (SELECT t.sequence, t.field FROM field_of_a_sequence t"
    "  WHERE t.id IN (SELECT value FROM json_each(:rows)))"
)
_LAST_NOTE: Final = (
    "SELECT started_at, state_after, arrived_at, record FROM field_state_change"
    " WHERE sequence = ? AND field = ? ORDER BY started_at DESC LIMIT 1"
)
_START_NOTE: Final = (
    "INSERT INTO field_state_change (sequence, field, exchange, started_at, state_before,"
    " state_after, arrived_at, record) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
_MOVE_NOTE: Final = (
    "UPDATE field_state_change SET state_after = ?, arrived_at = ?, record = ?"
    " WHERE sequence = ? AND field = ? AND started_at = ?"
)
# A field that several exchanges leave Open would keep one row for each, which no report lists.
_DROP_UNCHANGED: Final = (
    "DELETE FROM field_state_change"
    " WHERE sequence = ? AND field = ? AND started_at < ? AND state_before = state_after"
)


@dataclass(frozen=True, slots=True)
class _SequenceField:
    """One observation field of one sequence, over every animal of the sequence.

    Attributes:
        sequence: The sequence.
        field: The observation field.
    """

    sequence: SequenceId
    field: ObservationFieldId

    @property
    def columns(self) -> tuple[str, str]:
        """The two identifiers as a row of the notes keeps them."""
        return str(self.sequence), str(self.field)


@dataclass(frozen=True, slots=True)
class _LastNote:
    """The note of the latest exchange that brought a record of a field.

    Attributes:
        started_at: When that exchange began.
        state_after: The field's state after the last record noted.
        reached: The arrival of that record.
    """

    started_at: dt.datetime
    state_after: FieldState
    reached: ArrivalKey


class ExchangeNotes:
    """Notes, for each exchange, the state of every field that its records changed."""

    def __init__(
        self, connection: sqlite3.Connection, exchanges: ExchangesOfRecords | None
    ) -> None:
        """Keep the connection inside the subscriber's transaction, and the reader of the exchanges.

        Args:
            connection: The connection to Annotation's own file.
            exchanges: Tells which exchange brought a record, or None where no reader is wired,
                and then nothing is noted.
        """
        self._connection = connection
        self._exchanges = exchanges

    def note(
        self, judged: Collection[FieldOfASequenceId], record: Record, arrival: ArrivalKey
    ) -> None:
        """Note the state that each field has after a record, for the report of its exchange.

        A second handing of the record leaves the same notes (C52 of D-1079).

        Args:
            judged: The rows that the judge judged because of the record, whose states it wrote.
            record: The record.
            arrival: The arrival of the record.
        """
        if self._exchanges is None or not judged:
            return
        # The exchange that brought a late act changed nothing, since the arrival check refused the
        # act there. The act changes its field in the exchange since which a decision counts it.
        counts_since = (
            self._exchanges.that_counted
            if record.counted_by_decision
            else self._exchanges.that_brought
        )
        exchange = counts_since(record.identifier)
        # An exchange writes its row before it accepts a file, so every record of PACHA's own store
        # names one. A store that no exchange filled has no report to note a field for.
        if exchange is None:
            return
        for field, state in self._states_of(judged).items():
            self._note_state(field, state, exchange, arrival)

    def _states_of(
        self, judged: Collection[FieldOfASequenceId]
    ) -> Mapping[_SequenceField, FieldState]:
        """Give the state of each judged field over its rows that count."""
        states: dict[_SequenceField, list[FieldState]] = {}
        for sequence, field, state in self._connection.execute(
            _STATES_NOW, {"rows": identifier_list(judged)}
        ):
            named = _SequenceField(
                SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field)))
            )
            counted = states.setdefault(named, [])
            if state is not None:
                counted.append(FieldState(str(state)))
        return {field: field_state(counted) for field, counted in states.items()}

    def _note_state(
        self, field: _SequenceField, state: FieldState, exchange: ExchangeLog, arrival: ArrivalKey
    ) -> None:
        last = self._last_note(field)
        if last is None or exchange.started_at > last.started_at:
            before = FieldState.UNANNOTATED if last is None else last.state_after
            started = to_column(exchange.started_at)
            self._connection.execute(
                _START_NOTE,
                (
                    *field.columns,
                    str(exchange.identifier),
                    started,
                    before.value,
                    state.value,
                    to_column(arrival.stamp),
                    str(arrival.record),
                ),
            )
            self._connection.execute(_DROP_UNCHANGED, (*field.columns, started))
        elif arrival >= last.reached:
            self._connection.execute(
                _MOVE_NOTE,
                (
                    state.value,
                    to_column(arrival.stamp),
                    str(arrival.record),
                    *field.columns,
                    to_column(last.started_at),
                ),
            )

    def _last_note(self, field: _SequenceField) -> _LastNote | None:
        row = self._connection.execute(_LAST_NOTE, field.columns).fetchone()
        if row is None:
            return None
        started, state, stamp, record = (str(part) for part in row)
        return _LastNote(
            started_at=dt.datetime.fromisoformat(started),
            state_after=FieldState(state),
            reached=ArrivalKey(dt.datetime.fromisoformat(stamp), RecordId(uuid.UUID(record))),
        )
