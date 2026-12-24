"""What changed an annotator's batch since she took it, for the notice of her assignment.

A coordinator may free sequences of the batch (UC-02 E10) or restrict one of its fields (UC-02
E15) while she works. Her notice tells the later of the two, and a Complete assignment tells a
freeing only when that freeing completed it.
"""

import datetime as dt
import sqlite3
from dataclasses import dataclass
from typing import Final

from pacha.annotation.domain import BatchAssignment
from pacha.annotation.restricted_answers import lost_a_field_at
from pacha.shared_kernel.enumerations import AssignmentState, NoticeKind, Role
from pacha.shared_kernel.files import to_column

# The last freeing of the batch that arrived after one stamp and no later than another; either
# stamp may be missing, and then it bounds nothing.
_LAST_FREEING: Final = (
    "SELECT f.reason, f.arrived_stamp FROM batch_membership m JOIN freeing f ON f.id = m.freeing"
    " WHERE m.batch = ? AND (? IS NULL OR f.arrived_stamp > ?)"
    " AND (? IS NULL OR f.arrived_stamp <= ?)"
    " ORDER BY f.arrived_stamp DESC, f.id DESC LIMIT 1"
)


@dataclass(frozen=True, slots=True)
class AssignmentChange:
    """A change that a coordinator made to the batch of an assignment.

    Attributes:
        kind: Sequences freed or field restricted.
        reason: The reason of a freeing; a restriction has none.
    """

    kind: NoticeKind
    reason: str | None


def last_change(
    connection: sqlite3.Connection, assignment: BatchAssignment, roles: frozenset[Role]
) -> AssignmentChange | None:
    """Give the change of her batch that the notice of her assignment tells (UC-02 E10, E15).

    A change counts when it arrived after her assignment was issued. A freeing completes an
    assignment at its own arrival, or at the arrival of a take that lands after it. Such a take
    covered a freed sequence, so her computer had not read that freeing, which therefore counts
    even when it arrived before the issue.

    Args:
        connection: The connection to Annotation's own file.
        assignment: Her assignment.
        roles: The roles that she holds now.

    Returns:
        The later of the two changes, or None. A Complete assignment gets the freeing that
        completed it, or None.
    """
    done = None
    if assignment.state is AssignmentState.COMPLETE and assignment.completed_at is not None:
        done = assignment.completed_at
    take = None if assignment.arrival is None else assignment.arrival.stamp
    completed_by_take = done is not None and done == take
    since = None if completed_by_take else to_column(assignment.issued_at)
    until = None if done is None else to_column(done)
    row = connection.execute(
        _LAST_FREEING, (str(assignment.batch), since, since, until, until)
    ).fetchone()
    freed_at = None if row is None else dt.datetime.fromisoformat(str(row[1]))
    freeing = None if row is None else AssignmentChange(NoticeKind.SEQUENCES_FREED, str(row[0]))
    if done is not None:
        return freeing if completed_by_take or done == freed_at else None
    lost_at = lost_a_field_at(connection, assignment.batch, roles, assignment.issued_at)
    if lost_at is None or (freed_at is not None and freed_at >= lost_at):
        return freeing
    return AssignmentChange(NoticeKind.FIELD_RESTRICTED, None)
