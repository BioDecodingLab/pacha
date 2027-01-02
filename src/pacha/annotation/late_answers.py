"""The answers that a coordinator counts after they arrived too late, or after a discard (CE-7).

A coordinator decides on a group of late acts in one signed ``LateActsDecision`` (D-370). Two
kinds of answer count by it:

- An answer that the arrival check refused. Synchronisation and membership hands it to Annotation
  once more, at the arrival of the decision and marked ``Record.counted_by_decision``
  (``pacha.synchronisation.late_counts``).
- An answer that Annotation itself does not count, because its assignment had closed, her answers
  on the sequence had closed or a coordinator discarded it. ``LateActsDecisionHandler`` counts it.

Both votes count from the arrival of the decision, so ``answer.counted_later_at`` keeps that
instant and the consensus rule orders the vote by it. ``late_answer_decision`` keeps each decision
beside the answers that it names, because a decision may arrive before one of them. After a change
of a field's readers, a computer may hold the copy of a counted answer without the decision. The
history then hands the answer at the arrival of the decision with the same mark (UC-10 V7).

Four kinds of answer stay out whatever a decision names:

- An answer that the arrival check refused for its key or its signature (UC-10 E18).
- An answer that its author gave in another person's assignment (UC-10 E23).
- An answer whose author never held a role that its work needs, such as an annotator's in a review
  or an annotator's correction (UC-10 E23).
- An answer that names an individual of another species (UC-48 E2).

``decision_may_count`` holds the second and the third rule. The rows of the assignment, or those of
its take, tell whose work an answer belongs to. An answer that comes before its take shows neither,
so a decision may count it, and ``leave_out_of_take`` judges it again once the take arrives.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.annotation.arrival_roles import RolesHeld
from pacha.annotation.escalation_records import settle_escalation_of_answer
from pacha.annotation.sequence_fields import let_answer_bring_refused_field
from pacha.shared_kernel.enumerations import AssignmentKind, LateActsChoice, NotCountedReason
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

LATE_ACTS_DECISION: Final = "LateActsDecision"
"""The type of the record that Synchronisation and membership writes, by the text it carries."""

_NEVER_COUNTS: Final = NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value
_KEEP_DECISION: Final = "INSERT OR IGNORE INTO late_answer_decision (record, answer) VALUES (?, ?)"
_IS_DECIDED: Final = "SELECT 1 FROM late_answer_decision WHERE answer = ? LIMIT 1"
# Two kinds of uncounted answer count by no decision here. One that the arrival check refused counts
# only once the history hands it as counted, and never when a revoked key signed it (UC-10 E18). One
# without a reason is an answer that ``decision_may_count`` leaves out. An answer that counts at its
# arrival keeps that instant when a decision counted it, so no restriction of its field takes the
# count away (``restricted_answers``).
_COUNT: Final = (
    "UPDATE answer SET counted = 1, not_counted_reason = NULL, counted_later_at = ?1"
    " WHERE id = ?2 AND CASE counted"
    " WHEN 0 THEN refused_on_arrival IS NOT 1"
    "  AND not_counted_reason IS NOT NULL AND not_counted_reason != ?3"
    " ELSE ?1 = (SELECT arrived_at FROM observation o WHERE o.id = answer.id) END"
)
_COUNT_FOR_NOW: Final = (
    "UPDATE answer SET counted = 1, not_counted_reason = NULL, counted_later_at = ?"
    " WHERE id = ? AND counted = 0"
)
# The mark of the species goes with the count, or the answer would count again once the species of
# its animal is Final (UC-48 E9).
_LEAVE_OUT_OF_TAKE: Final = (
    "UPDATE answer SET counted = 0, not_counted_reason = NULL, counted_later_at = NULL,"
    " stopped_by_species = NULL"
    " WHERE assignment = ?1 AND EXISTS (SELECT 1 FROM arrived_take t WHERE t.id = ?1"
    "  AND (t.holder != answer.classified_by OR t.qualified = 0))"
)
_GIVEN_BY: Final = (
    "SELECT a.classified_by, a.assignment, o.field_of_a_sequence FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE a.id = ?"
)
# At the arrival of the decision, the history hands once more an answer that the arrival check
# refused. An answer that Annotation refused keeps its own arrival. The two differ on a drawn field,
# since only an expert's answer that arrives after the draw ends its wait (D-731). An answer that
# still waits on this computer was refused by nobody, and no decision makes it arrive.
_ARRIVE_FOR_NOW: Final = (
    "UPDATE observation SET arrived_at = ?"
    " WHERE id = (SELECT id FROM answer WHERE id = ? AND refused_on_arrival = 1)"
)
# Every reader leaves out the answers that a discard still holds, so a counted one leaves it.
_TAKE_BACK_FROM_DISCARDS: Final = "DELETE FROM discard_discarded_answers WHERE answer = ?"
# A take whose holder had held no role for the work leaves her answers out, and they then keep no
# reason. An answer that the arrival check refused has none either, and the take never brings it in:
# a revoked key may have signed it, so no decision counts it (UC-10 E18). An answer that a decision
# counted and a coordinator discarded keeps its reason, and the take changes nothing about it. One
# that waits for its animal's species has no reason either, and the species alone stops it
# (UC-48 E9).
_LEFT_OUT_OF_TAKES: Final = (
    "SELECT o.id, o.arrived_at FROM answer a JOIN observation o ON o.id = a.id"
    " WHERE o.arrived_at IS NOT NULL AND a.counted = 0 AND a.not_counted_reason IS NULL"
    " AND a.refused_on_arrival IS NOT 1 AND a.stopped_by_species IS NOT 1"
    " AND a.id IN (SELECT answer FROM late_answer_decision)"
    " AND a.assignment IN (SELECT value FROM json_each(?))"
)
_TAKES: Final = (
    "SELECT id, holder, kind FROM arrived_take WHERE id IN (SELECT value FROM json_each(?))"
)
_PLACE: Final = (
    "SELECT o.field_of_a_sequence, a.assignment FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.id = ?"
)
# The species alone decides on an answer that it stops, because the answer waits or names an
# individual of another species, so that answer is no late act either (UC-48 E2, E9).
_UNCOUNTABLE: Final = (
    "SELECT 1 FROM answer a"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " JOIN observation o ON o.id = a.id WHERE o.arrived_at IS NOT NULL"
    f" AND ({COUNTS_ONCE_FINAL.format(answer='a')} OR a.not_counted_reason ="
    f" '{NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value}')"
    " AND a.id IN (SELECT value FROM json_each(?)) LIMIT 1"
)


class _DecisionBody(BaseModel):
    """What Annotation reads of a decision; the folder that carries it concerns no answer."""

    model_config = ConfigDict(strict=True, frozen=True)

    records: tuple[RecordId, ...]
    choice: LateActsChoice


class LateActsDecisionHandler:
    """Counts the answers that a coordinator's decision names, from the decision's arrival.

    A decision to leave the acts changes nothing here, since the answers do not count already.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the decision, then count each named answer that arrived before it.

        Args:
            record: The decision's record.
            arrival: The record's arrival key, or None while it waits and counts nothing.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        for answer in _named(record):
            self._connection.execute(_KEEP_DECISION, (str(record.identifier), str(answer)))
            if not _count(self._connection, answer, arrival.stamp):
                continue
            field, assignment = self._connection.execute(_PLACE, (str(answer),)).fetchone()
            place = FieldOfASequenceId(uuid.UUID(str(field)))
            let_answer_bring_refused_field(self._connection, place)
            settle_escalation_of_answer(self._connection, str(assignment))


def decision_may_count(
    connection: sqlite3.Connection,
    roles: RolesHeld,
    author: PersonId,
    assignment: AssignmentId | None,
    arrival: ArrivalKey,
) -> bool:
    """Tell whether a decision may count the answers that a person gave in an assignment.

    Nothing counts from an act that its author was not allowed to make (UC-10 E23), so the answer
    needs an author who holds the work and who had held a role for it. Without this rule, an
    annotator's answer in a review would weigh as an expert's once a coordinator counts it.

    Args:
        connection: The connection to Annotation's own file.
        roles: Tells who had held a role by an arrival.
        author: The author of the answers.
        assignment: The assignment that the answers name, whether or not its take counted; None for
            an expert's correction, which names none (I-19).
        arrival: The arrival from which the answers would count.

    Returns:
        True when the work is hers and she had held a role that it needs. It is True as well while
        no take of the assignment arrived, because nothing shows then whose work it is.
    """
    if assignment is None:
        return roles.ever_expert(author, arrival)
    work = (to_column(assignment),)
    standing = connection.execute(
        "SELECT holder, kind FROM assignment WHERE id = ?", work
    ).fetchone()
    if standing is not None:
        holder, kind = standing
        return str(holder) == str(author) and roles.ever_qualified(
            author, AssignmentKind(str(kind)), arrival
        )
    taken = connection.execute(
        "SELECT holder, qualified FROM arrived_take WHERE id = ?", work
    ).fetchone()
    return taken is None or (str(taken[0]) == str(author) and bool(taken[1]))


def leave_out_of_take(connection: sqlite3.Connection, take: AssignmentId) -> None:
    """Take the count and the reason from each earlier answer in a take that may not count.

    An answer may arrive, and a decision may count it, before its take does. The row of the take
    then shows whose work the answer belongs to, and without a reason neither the list of late acts
    nor a decision reads the answer again (UC-10 E23).

    Args:
        connection: The connection to Annotation's own file, which holds the row of the take.
        take: The take.
    """
    connection.execute(_LEAVE_OUT_OF_TAKE, (str(take),))


def count_if_decided(connection: sqlite3.Connection, answer: Record, arrival: ArrivalKey) -> None:
    """Count an answer that a decision counts when it arrives, from the arrival handed with it.

    Args:
        connection: The connection to Annotation's own file.
        answer: The answer's record, whose rows hold its arrival and its verdict already.
        arrival: The arrival key with which the history hands the answer.
    """
    named = (str(answer.identifier),)
    if answer.counted_by_decision or connection.execute(_IS_DECIDED, named).fetchone() is not None:
        _count(connection, answer.identifier, arrival.stamp)


def decided_answers(connection: sqlite3.Connection, decision: RecordId) -> list[RecordId]:
    """Give the answers that a counted decision names, whether or not each one arrived.

    Args:
        connection: The connection to Annotation's own file.
        decision: The decision's record.

    Returns:
        The answers; none for a decision to leave the acts, or for one that does not count.
    """
    rows = connection.execute(
        "SELECT answer FROM late_answer_decision WHERE record = ? ORDER BY answer",
        (str(decision),),
    )
    return [RecordId(uuid.UUID(str(answer))) for (answer,) in rows]


def taken_answers(connection: sqlite3.Connection, take: RecordId) -> list[RecordId]:
    """Give the answers that a decision counted before their take arrived.

    An answer on an individual that waits for its animal's species is among them, since it votes in
    the role of the take once the species is Final (UC-48 E9). Any other answer that does not count
    yet takes its role when it counts, so it stays out.

    Args:
        connection: The connection to Annotation's own file.
        take: The take's record.

    Returns:
        The answers in the take that count now, or once the species is Final; none in the common
        case, where the take comes first.
    """
    rows = connection.execute(
        "SELECT a.id FROM answer a WHERE a.assignment = ?"  # noqa: S608  # nosec B608  # Fixed text, no value.
        f" AND {COUNTS_ONCE_FINAL.format(answer='a')} ORDER BY a.id",
        (str(take),),
    )
    return [RecordId(uuid.UUID(str(answer))) for (answer,) in rows]


def taken_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields of the answers that arrived before their take, for the rule to judge again.

    An answer that still waits gives no vote, so its field needs no judgement here.

    Args:
        connection: The connection to Annotation's own file.
        record: The take's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence of those answers; none while the record waits.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT DISTINCT o.field_of_a_sequence FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.assignment = ? AND o.arrived_at IS NOT NULL",
        (str(record.identifier),),
    )
    return [FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in rows]


def decided_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields of the answers that a decision names, for the rule to judge again.

    Args:
        connection: The connection to Annotation's own file.
        record: The decision's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence of the named answers; none while the record waits.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT DISTINCT o.field_of_a_sequence FROM late_answer_decision d"
        " JOIN observation o ON o.id = d.answer WHERE d.record = ?",
        (str(record.identifier),),
    ).fetchall()
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]


def holds_uncountable(connection: sqlite3.Connection, named: str) -> bool:
    """Tell whether a set of acts holds an answer that no decision can count.

    Args:
        connection: The connection to Annotation's own file.
        named: The acts, as a JSON list of their identifiers.

    Returns:
        True when one of the acts is an answer that counts already or that the species of its
        animal stops, which no decision changes (UC-48 E2, E9). An act that is no answer never
        makes it True.
    """
    return connection.execute(_UNCOUNTABLE, (named,)).fetchone() is not None


def with_left_out_answers(
    connection: sqlite3.Connection, acts: AbstractSet[RecordId]
) -> AbstractSet[RecordId]:
    """Add to some acts the answers of their takes that an earlier decision could not count.

    A take leaves out the answers of a holder who had held no role for its work. Once a decision
    counts the take after she gained the role, the earlier decision on her answers counts them too,
    although the later one does not name them (CE-7).

    Args:
        connection: The connection to Annotation's own file.
        acts: The acts that a decision would count.

    Returns:
        The acts and those answers.
    """
    return acts | _left_out_of_takes(connection, acts).keys()


@contextmanager
def counted_for_now(
    connection: sqlite3.Connection, roles: RolesHeld, acts: AbstractSet[RecordId], now: ArrivalKey
) -> Iterator[None]:
    """Hold the file as a decision that arrived now would leave it, and take that back at the end.

    The preview of a decision then reads the same rows, by the same statements, as the consensus
    rule reads once the decision arrives. The savepoint is always rolled back, so the file keeps
    nothing of the preview.

    Args:
        connection: The connection to Annotation's own file, inside a transaction.
        roles: Tells who had held a role by an arrival, for the answers that no decision counts.
        acts: The acts that would count: the answers and the takes. Any other act changes nothing.
        now: The arrival from which they would count.

    Yields:
        Nothing; the connection holds the answers as counted until the block ends.
    """
    connection.execute("SAVEPOINT counted_for_now")
    try:
        _judge_takes_for_now(connection, roles, acts, now)
        decided_before = _left_out_of_takes(connection, acts)
        for answer in acts:
            given = connection.execute(_GIVEN_BY, (str(answer),)).fetchone()
            if given is None:
                continue
            author, assignment, field = given
            by = PersonId(uuid.UUID(str(author)))
            work = None if assignment is None else AssignmentId(uuid.UUID(str(assignment)))
            # The arrival check knows no assignment, so the list may show an answer that it refused
            # and that this module leaves out of the decision.
            if not decision_may_count(connection, roles, by, work, now):
                continue
            # The history handed an answer that the arrival check refused at the arrival of the
            # earlier decision that names it, and one that Annotation refused at its own arrival.
            # The answer counts from there, so it ends no wait of a later draw (D-731).
            since = decided_before.get(answer, to_column(now.stamp))
            # Counting an answer empties its reason, so its arrival moves first.
            connection.execute(_ARRIVE_FOR_NOW, (since, str(answer)))
            connection.execute(_COUNT_FOR_NOW, (since, str(answer)))
            connection.execute(_TAKE_BACK_FROM_DISCARDS, (str(answer),))
            let_answer_bring_refused_field(connection, FieldOfASequenceId(uuid.UUID(str(field))))
        yield
    finally:
        connection.execute("ROLLBACK TO counted_for_now")
        connection.execute("RELEASE counted_for_now")


def _left_out_of_takes(
    connection: sqlite3.Connection, acts: AbstractSet[RecordId]
) -> dict[RecordId, str]:
    """Give the answers that the takes among some acts left out although a decision names them.

    Returns:
        The arrival of each answer, as the file keeps it.
    """
    rows = connection.execute(_LEFT_OUT_OF_TAKES, (_as_list(acts),))
    return {RecordId(uuid.UUID(str(answer))): str(arrived_at) for answer, arrived_at in rows}


def _judge_takes_for_now(
    connection: sqlite3.Connection, roles: RolesHeld, acts: AbstractSet[RecordId], now: ArrivalKey
) -> None:
    """Judge each take among some acts again, since its holder may have gained a role by now."""
    for take, holder, kind in connection.execute(_TAKES, (_as_list(acts),)).fetchall():
        qualified = roles.ever_qualified(
            PersonId(uuid.UUID(str(holder))), AssignmentKind(str(kind)), now
        )
        connection.execute(
            "UPDATE arrived_take SET qualified = ? WHERE id = ?", (int(qualified), take)
        )


def _as_list(acts: AbstractSet[RecordId]) -> str:
    """Give the identifiers as the JSON list that a statement reads with ``json_each``."""
    return json.dumps(sorted(str(act) for act in acts))


def _named(record: Record) -> tuple[RecordId, ...]:
    # The arrival check refuses a body that it cannot read, so one that fails here names nothing.
    try:
        body = _DecisionBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return ()
    return body.records if body.choice is LateActsChoice.COUNT else ()


def _count(connection: sqlite3.Connection, answer: RecordId, since: dt.datetime) -> bool:
    """Count a named answer from an instant; False when it may not count or counts already."""
    counted = connection.execute(_COUNT, (to_column(since), str(answer), _NEVER_COUNTS))
    if not counted.rowcount:
        return False
    connection.execute(_TAKE_BACK_FROM_DISCARDS, (str(answer),))
    return True
