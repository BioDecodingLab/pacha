"""What a person still holds by the records that arrived, which judges each later arrival.

A person's own computer shows her assignment Complete as soon as the record of its end is on its
disk (D-577). No other computer knows of that end before its record arrives. Another act may have
reached the store first, such as a coordinator's cancellation that her computer had not read yet.
That act must find the assignment still working on her computer too, or her computer would keep an
assignment that every other one closed and would count other takes (D-370, D-694). The same holds
for a field that she escalates from her review batch: her screens drop the field at once, and every
other computer leaves it in the batch until the record arrives (UC-19 main.2).

The handlers of arrivals therefore read ``ARRIVED_STATE`` and ``HELD_BY_ARRIVED_RECORDS``, while
her screens read the columns ``state`` and ``held`` (C52 of D-1079).
"""

import sqlite3
from typing import Final

from pacha.annotation.domain import COMPLETED_KEY, BatchAssignment
from pacha.shared_kernel.enumerations import AssignmentState

ARRIVED_STATE: Final = (
    f"CASE WHEN a.state = '{AssignmentState.COMPLETE.value}'"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " AND EXISTS (SELECT 1 FROM batch_assignment ended WHERE ended.id = a.id"
    f" AND json_type(ended.covered_sequences, '$.{COMPLETED_KEY}') IS NULL)"
    f" THEN '{AssignmentState.BEING_WORKED.value}' ELSE a.state END"
)
"""The SQL value of an assignment's state by the records that arrived; the alias a names its row.

A batch assignment whose end still waits reads as Being worked. An escalation completes only by
records that arrived, so its state reads as it is (UC-19 E8.2).
"""

HELD_BY_ARRIVED_RECORDS: Final = "(h.held = 1 OR json_extract(h.period, '$.waiting') = 1)"
"""The SQL condition for a review batch to hold a field by the records that arrived.

The alias h names the row of ``held_field``. ``HeldFieldHandler`` marks the period of a field as
waiting while the record of its holder's escalation waits.
"""


def mark_completed(connection: sqlite3.Connection, assignment: str) -> None:
    """Keep that the completion of an assignment arrived, beside the sequences it covers.

    ``ARRIVED_STATE`` reads the assignment as Complete from then on, and the places of a batch
    count its holder as finished (UC-07 V8, D-901).

    Args:
        connection: The connection to Annotation's own file.
        assignment: The assignment's identifier; one without a batch has no mark to keep.
    """
    row = connection.execute(
        "SELECT covered_sequences FROM batch_assignment WHERE id = ?", (assignment,)
    ).fetchone()
    if row is not None:
        connection.execute(
            "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
            (BatchAssignment.completed_column(str(row[0])), assignment),
        )
