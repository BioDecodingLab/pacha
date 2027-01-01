"""Completes an assignment that a record leaves with nothing for its holder to answer.

Other people's answers, a new version of the rule or a calibration may end every wait that a
review batch or an escalation holds. PACHA then completes the assignment at that record's arrival
stamp (UC-16 V14, UC-19 E7, D-343, D-690, D-731). The judge of the fields runs the step, since only
a judgement ends a wait. A holder's own answer or escalation never completes her review batch here,
because it ends only by her choice (UC-16 V6, D-448): her act takes the field from her before the
judge looks. The escalations that she holds are read before her act, since an answer, a give-back
or an escalation on may take the last field that still waits (UC-19 E7.1). The step reads arrived
records alone, so every computer completes the same assignments (C52 of D-1079). A replacement of
the person on an escalation hands on the fields that the same rule leaves open (UC-19 E10.1).

A field whose answers its holder showed as a coordinator is left to another expert, and it keeps
the assignment open only while she is the only active expert (UC-16 E9, D-782). The step reads the
experts at the arrival of the record that it follows, never those of now, so that every computer
reads the same ones (D-1091).
"""

import json
import sqlite3
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pacha.annotation import reviewing
from pacha.annotation.arrived_state import (
    ARRIVED_STATE,
    HELD_BY_ARRIVED_RECORDS,
    mark_completed,
)
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.escalation_records import gave_back_every_field, settle_escalation
from pacha.annotation.review_reads import ReviewReads
from pacha.shared_kernel.enumerations import AssignmentState, FieldState
from pacha.shared_kernel.field_reading import joined_no_other
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

_OPEN: Final = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)
# The review batches and the escalations still open that hold a field of one of these sequences.
_HOLDING: Final = (
    "SELECT a.id, a.holder"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " FROM assignment a JOIN batch_assignment b ON b.id = a.id"
    # Neither her escalation of a field nor the end that she gave her review batch takes anything
    # from the batch before its record arrives (D-370).
    f" JOIN held_field h ON h.review_batch = b.batch AND {HELD_BY_ARRIVED_RECORDS}"
    " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
    # A take that waits is on its author's computer alone, and ``held_rows`` gives it no row, so it
    # never counts as an assignment with work left and nothing completes it (D-370).
    f" WHERE {ARRIVED_STATE} IN (?1, ?2) AND f.sequence IN"
    "  (SELECT sequence FROM field_of_a_sequence WHERE id IN (SELECT value FROM json_each(?3)))"
    " UNION SELECT a.id, a.holder FROM assignment a JOIN escalation e ON e.id = a.id"
    " JOIN escalation_escalated_fields x ON x.escalation = e.id"
    " JOIN field_of_a_sequence f ON f.id = x.field_of_a_sequence"
    # An escalation that waits is on its author's computer alone, so nothing completes it there.
    " WHERE e.arrived = 1 AND a.state IN (?1, ?2) AND f.sequence IN"
    "  (SELECT sequence FROM field_of_a_sequence WHERE id IN (SELECT value FROM json_each(?3)))"
)
# The escalations still open that a person holds, once their own records arrived, as in _HOLDING.
_HELD_BY: Final = (
    "SELECT a.id, a.holder FROM assignment a JOIN escalation e ON e.id = a.id"
    " WHERE a.holder = ? AND e.arrived = 1 AND a.state IN (?, ?)"
)
# An escalation still awaits a field whose own record has not arrived.
_AWAITED: Final = (
    "SELECT 1 FROM escalation_escalated_fields x WHERE x.escalation = ? AND NOT EXISTS"
    " (SELECT 1 FROM field_of_a_sequence f WHERE f.id = x.field_of_a_sequence)"
)
# An escalation whose record arrives after others settled its fields was never waited for.
_ISSUED: Final = (
    "SELECT a.id, a.holder"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " FROM assignment a JOIN escalation e ON e.id = a.id"
    " WHERE a.id = ? AND a.state IN (?, ?) AND e.arrived = 1 AND NOT EXISTS"
    " (SELECT 1 FROM escalation_escalated_fields x"
    "  JOIN field_of_a_sequence f ON f.id = x.field_of_a_sequence"
    # A field with no answer has no judgement yet that could have ended its doubt.
    f"  WHERE x.escalation = e.id AND f.state <> ? AND {joined_no_other('f')}"
    "  AND NOT EXISTS"
    "   (SELECT 1 FROM observation o JOIN answer n ON n.id = o.id"
    "    WHERE o.field_of_a_sequence = f.id))"
)


@dataclass(frozen=True)
class Holding:
    """One open assignment and the person who holds it.

    Attributes:
        assignment: The review or escalation assignment.
        holder: Its holder.
    """

    assignment: AssignmentId
    holder: PersonId


class EmptiedAssignments:
    """Tells which assignments still have a field to answer, and completes the emptied ones."""

    def __init__(
        self, connection: sqlite3.Connection, experts: ExpertsInForce | None = None
    ) -> None:
        """Keep the connection to the module's own file, which the caller opened, and the experts.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads the active experts of an arrival; None where no reader is wired, and
                then nobody counts as the only expert.
        """
        self._connection = connection
        self._experts = experts

    def with_work_left(
        self, fields: Iterable[FieldOfASequenceId], arrival: ArrivalKey | None
    ) -> frozenset[Holding]:
        """Name the open assignments that hold a sequence of these fields and have work left.

        An assignment whose own record waits stays out, so no act of another person completes it.

        Args:
            fields: The fields about to be judged.
            arrival: The arrival of the record that makes PACHA judge them, which fixes the
                experts of the moment; None while the record waits.

        Returns:
            The assignments whose holder still has a field to answer.
        """
        named = json.dumps([str(field) for field in fields])
        found = self._connection.execute(_HOLDING, (*_OPEN, named))
        return frozenset(each for each in map(_holding, found) if self._left(each, arrival))

    def escalations_with_work(
        self, holder: PersonId, arrival: ArrivalKey | None
    ) -> frozenset[Holding]:
        """Name the open escalations of a person that have work left.

        The judge reads them before her record takes a field from her, so that her act on the last
        field that still waits completes the escalation, after another record ended the doubt of
        the rest (UC-19 E7.1, D-174).

        Args:
            holder: The author of the record about to be handled.
            arrival: The record's arrival, which fixes the experts of the moment; None while the
                record waits.

        Returns:
            Her escalations that still have a field to answer.
        """
        found = self._connection.execute(_HELD_BY, (str(holder), *_OPEN))
        return frozenset(each for each in map(_holding, found) if self._left(each, arrival))

    def waiting_fields(
        self, escalation: AssignmentId, holder: PersonId
    ) -> frozenset[FieldOfASequenceId]:
        """Give the fields of an open escalation that still wait for an answer of its holder.

        A field waits by the rule that keeps an assignment open (``reviewing.still_waiting``). A
        field with no waiting entry in the review queue stays out, also when it holds no answer,
        since a counted removal deletes the answers of a field that was judged (UC-02 V6.1). A
        replacement hands on these fields alone (UC-19 E7, E10.1). A field whose answers the
        holder showed as a coordinator stays out as well, even while she is the only active
        expert.

        Args:
            escalation: The escalation.
            holder: The person who holds it.

        Returns:
            The fields of a sequence that wait.
        """
        rows = ReviewReads(self._connection).held_rows(holder, escalation, arrived_only=True)
        return frozenset(row.field for row in reviewing.still_waiting(rows, is_only_expert=False))

    def complete(
        self,
        working: Iterable[Holding],
        record: Record,
        arrival: ArrivalKey,
        *,
        hers: Iterable[Holding],
    ) -> None:
        """Complete each assignment that had work before the record and has none after it.

        An escalation that the record issues completes too when nothing in it waits already, so
        the order of the two arrivals leaves no escalation open (UC-19 E7).

        Args:
            working: The assignments that still had work left once the record's own rows were
                written, before the judgement.
            record: The record judged.
            arrival: Its arrival, whose stamp the assignment keeps as its end.
            hers: The escalations of the record's author that had work left before the record. When
                one has nothing left and ``working`` lacks it, her own act took its last field.
        """
        issued = self._connection.execute(
            _ISSUED, (str(record.identifier), *_OPEN, FieldState.FINAL.value)
        )
        settled = {*working, *map(_holding, issued)}
        for each in {*settled, *hers}:
            if not (self._left(each, arrival) or self._awaits(each)):
                self._complete(each.assignment, arrival, record if each in settled else None)

    def _complete(
        self, assignment: AssignmentId, arrival: ArrivalKey, settled_by: Record | None
    ) -> None:
        if gave_back_every_field(self._connection, str(assignment)):
            # A match may leave one field of two, and she gave that one back already. Her escalation
            # then closes as it does when her return comes after the match (UC-19 E8.2, UC-37).
            settle_escalation(self._connection, str(assignment))
            return
        completed = self._connection.execute(
            # The record's own handler may have closed it just now, as a give-back of every field
            # does, and that state and its stamp stay (UC-19 E8.2).
            "UPDATE assignment AS a"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " SET state = ?, completed_at = ?"
            f" WHERE a.id = ? AND {ARRIVED_STATE} IN (?, ?)",
            (AssignmentState.COMPLETE.value, to_column(arrival.stamp), str(assignment), *_OPEN),
        )
        if completed.rowcount:
            mark_completed(self._connection, str(assignment))
        # The Desktop shell tells the holder and the escalating expert that no answer is needed,
        # so the escalation names the record that settled it (UC-19 E7.1). The holder's own answer,
        # give-back or escalation on settles nothing for her, but a discard or a version of the
        # rule that she signs as a coordinator does. A review batch has no row here, since its
        # holder is told of nothing.
        if completed.rowcount and settled_by is not None:
            self._connection.execute(
                "UPDATE escalation SET settled_by = ? WHERE id = ?",
                (str(settled_by.identifier), str(assignment)),
            )

    def _awaits(self, holding: Holding) -> bool:
        # Records arrive in any order (C52 of D-1079), so a field that no row describes yet may
        # still wait for the holder. A review batch names no escalated field, so it awaits none.
        awaited = self._connection.execute(_AWAITED, (str(holding.assignment),))
        return awaited.fetchone() is not None

    def _left(self, holding: Holding, arrival: ArrivalKey | None) -> bool:
        rows = ReviewReads(self._connection).held_rows(
            holding.holder, holding.assignment, arrived_only=True
        )
        if reviewing.anything_left(rows, is_only_expert=False):
            return True
        # The step runs for each record, so the file of the people is read only when a field that
        # she showed is all that could keep the assignment open.
        return reviewing.anything_left(rows, is_only_expert=True) and self._is_only_expert(
            holding.holder, arrival
        )

    def _is_only_expert(self, holder: PersonId, arrival: ArrivalKey | None) -> bool:
        if self._experts is None or arrival is None:
            return False
        organisation = self._experts.organisation_of(holder)
        if organisation is None:
            return False
        active = self._experts.active_experts_at(organisation, arrival)
        return reviewing.is_only_expert_among(holder, active.experts)


def _holding(row: tuple[object, object]) -> Holding:
    assignment, holder = row
    return Holding(AssignmentId(uuid.UUID(str(assignment))), PersonId(uuid.UUID(str(holder))))
