"""Media's reactions to Annotation's records: the holds on sequences, and the takes of batches.

A sequence that carries an answer, or that an open batch holds, is never split: a move takes it
whole, and neither a regrouping nor a clock correction cuts it again (D-681, UC-14 V12, E12).
Annotation owns answers and batches, so Media reads them from Annotation's records and notes
each hold in its own file, one row per record (D-1056, D-1057). The following records hold a
sequence:

- An answer, which records the sequence it answers (record_answer, record_sequence_answers).
- A batch membership, which puts a sequence into an annotation batch (accept_partition).
- A held field, which puts a field of a sequence into a review batch (accept_partition).

A batch stays open until it is complete, cancelled or deleted (D-494). The contracts of
cancel_batch, delete_batch and free_unanswered_sequences write a Batch record, and escalate_fields
a HeldField record, but none of these operations is built yet and no contract gives Media a row
for them. Until the tasks that build them add their reaction here, a hold ends only when its
record fails the arrival check.

A take issues an assignment, whose media arrive on the holder's computer and leave it when the
assignment ends (UC-01 main.4). Media notes each take with the computer that signed it.
"""

import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

import peewee
from pydantic import JsonValue

from pacha.media.domain import SequenceHold
from pacha.media.tables import HeldSequenceRow, TakenBatchRow
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

type _HoldOf = Callable[[Mapping[str, JsonValue]], tuple[SequenceHold, JsonValue]]

# What each of Annotation's record types holds, and the key of its body that names the batch.
# A new kind of hold is one line here: subscriber.HANDLERS gives every key of this table its
# handler, so nothing else changes (C13 of D-1066).
HOLDS: Final[Mapping[str, _HoldOf]] = MappingProxyType(
    {
        "Answer": lambda _: (SequenceHold.ANSWERED, None),
        "BatchMembership": lambda body: (SequenceHold.IN_OPEN_BATCH, body.get("batch")),
        "HeldField": lambda body: (SequenceHold.IN_OPEN_BATCH, body.get("review_batch")),
    }
)


def _identifier(value: JsonValue) -> str | None:
    """Read an identifier of a body in its canonical form, or None when it holds none."""
    try:
        return str(uuid.UUID(str(value))) if isinstance(value, str) else None
    except ValueError:
        return None


class SequenceHoldHandler:
    """Notes the hold that one of Annotation's records puts on a sequence.

    Each record gives one row with the record's identifier, so a second handing writes nothing
    (C52 of D-1079). A body that names no sequence gives no row: the arrival check of
    Synchronisation and membership judges the record, and a handler that raised on it would hold
    back every later record of the subscriber.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the hold, or forget it when its record does not count.

        Args:
            record: Annotation's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # A hold counts from its record's first handing, wherever it arrives.
        if record.verdict is Verdict.NOT_COUNTED:
            peewee.ModelDelete(HeldSequenceRow).where(
                HeldSequenceRow.id == str(record.identifier)
            ).execute()
            return
        sequence = _identifier(record.body.get("sequence"))
        if sequence is None:
            return
        hold, batch = HOLDS[record.type](record.body)
        HeldSequenceRow.insert(
            id=str(record.identifier),
            sequence=sequence,
            hold=hold.value,
            batch=_identifier(batch),
        ).on_conflict_ignore().execute()


TAKE: Final = "BatchAssignment"
"""Annotation's record of a take, which issues an assignment of a batch (UC-01 main.3)."""


class TakeHandler:
    """Notes each take with the computer that signed it, so the holder's computer prepares media.

    Annotation decides whether a take counts and when its assignment ends, but its file keeps no
    computer (UC-01 main.4). Media therefore keeps the take's batch, its holder and the key that
    signed it, and asks Annotation at each preparation whether the assignment is still open. A
    second handing writes nothing (C52 of D-1079), and a take that the arrival check marks not
    counted leaves its row.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the take, or forget it when its record does not count.

        Args:
            record: Annotation's record of the take; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # Annotation judges the take's place in the batch; Media only notes it.
        if record.verdict is Verdict.NOT_COUNTED:
            peewee.ModelDelete(TakenBatchRow).where(
                TakenBatchRow.id == str(record.identifier)
            ).execute()
            return
        batch = _identifier(record.body.get("batch"))
        holder = _identifier(record.body.get("holder"))
        if batch is None or holder is None:
            # The arrival check judges a malformed body; a handler that raised on it would hold
            # back every later record of the subscriber.
            return
        TakenBatchRow.insert(
            id=str(record.identifier), batch=batch, holder=holder, computer=str(record.key)
        ).on_conflict_ignore().execute()
