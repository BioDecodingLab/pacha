"""The fields of an annotation batch as a discard will leave them, read before it is recorded.

A coordinator who replaces a person may discard that person's answers in the same act, and the
person named answers the batch that the discard leaves (UC-07 V1.1, V1.2). The consensus rule
therefore judges each field that loses an answer again, without the discarded answers, and writes
nothing. For example, a species that three people named alike is Final, and without one of the three
answers it needs one more person. When a fourth person's flag kept it open, it is Final without the
flag.

A review batch holds doubts on single animals, and ``DoubtRows.held_by`` reads those as a discard
leaves them (pacha.annotation.doubt_reads).

The reading leaves out what the count of the places leaves out, so the command refuses a person for
the same fields that give the batch no place for her (pacha.annotation.consensus.limits). The rows
that a Final blank spares are the one exception: the count leaves them out, and this reading still
counts them as open, which the planner may change (D-277, D-1114).
"""

import sqlite3
import uuid
from dataclasses import dataclass
from itertools import groupby
from operator import itemgetter
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.limits import SEQUENCE_OPENS
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FieldState,
    MembershipEnd,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
)
from pacha.shared_kernel.views import FIELD_IN_FORCE, identifier_list

# Each field that loses an answer, once for each of its animals, or once with no row when no animal
# is left. A sequence that the batch freed as complete is read too, since the batch holds it again
# once a field of it is open (UC-43 Update step 4). A field whose creation has not arrived has no
# rule to judge it, so it stays as the batch shows it (D-904).
_FIELDS_LOSING_AN_ANSWER: Final = (
    "SELECT DISTINCT given.sequence, given.field,"  # noqa: S608  # nosec B608  # Joins constants only.
    " v.readers, f.id FROM observation o"
    " JOIN field_of_a_sequence given ON given.id = o.field_of_a_sequence"
    " JOIN observation_field v ON v.id = given.field"
    " LEFT JOIN field_of_a_sequence f"
    f" ON f.sequence = given.sequence AND f.field = given.field AND {FIELD_IN_FORCE}"
    " WHERE o.id IN (SELECT value FROM json_each(:discarded))"
    " AND EXISTS (SELECT 1 FROM batch_membership m"
    "  WHERE m.batch = :batch AND m.sequence = given.sequence"
    "  AND (m.held = 1 OR m.freed_because = :complete))"
    f" AND {SEQUENCE_OPENS.format(sequence='given.sequence')}"
    " ORDER BY given.sequence, given.field, f.id"
)


@dataclass(frozen=True, slots=True)
class FieldAfterDiscard:
    """One field of one sequence as the discard leaves it.

    Attributes:
        sequence: The sequence.
        field: The observation field.
        readers: Who may read and answer the field (D-955).
        is_open: Whether the field still asks the people of the batch for an answer.
    """

    sequence: SequenceId
    field: ObservationFieldId
    readers: FieldReaders
    is_open: bool


def fields_after_discard(
    connection: sqlite3.Connection,
    experts: ExpertsInForce | None,
    batch: BatchId,
    discarded: frozenset[ObservationId],
) -> list[FieldAfterDiscard]:
    """Judge again each field of a batch that a discard takes an answer from.

    Args:
        connection: The connection to Annotation's own file.
        experts: Reads the experts on hand when each answer arrived, or None to waive nothing.
        batch: The annotation batch whose answers are discarded.
        discarded: The answers that the act discards.

    Returns:
        The fields, in the order of their sequences. A field that loses no answer is left out, and
        so is one that nobody answers in the batch now, because it left the batch or its sequence
        is in repair or withdrawn.
    """
    rows = connection.execute(
        _FIELDS_LOSING_AN_ANSWER,
        {
            "batch": str(batch),
            "discarded": identifier_list(discarded),
            "complete": MembershipEnd.COMPLETE.value,
        },
    ).fetchall()
    states = FieldStates(connection, experts)

    def is_open(row: object) -> bool:
        # A field with no animal left is one that nobody answered (D-269).
        if row is None:
            return True
        reading = states.reading(FieldOfASequenceId(uuid.UUID(str(row))), discarded)
        return reading is None or _asks_annotators(reading.judgement)

    return [
        FieldAfterDiscard(
            SequenceId(uuid.UUID(str(sequence))),
            ObservationFieldId(uuid.UUID(str(field))),
            FieldReaders(str(readers)),
            any(is_open(row) for *_, row in animals),
        )
        for (sequence, field, readers), animals in groupby(rows, key=itemgetter(0, 1, 2))
    ]


def _asks_annotators(judged: FieldJudgement) -> bool:
    # Two fields ask no more annotators although they are Open: a sensitive species that enough
    # annotators named (D-944), and a field that an expert's answer took out of Final (D-943).
    # Both went to the experts.
    sent = judged.history.sensitive
    at_the_experts = judged.history.reopened_by_expert or (sent is not None and sent.holds)
    return judged.state is not FieldState.FINAL and not at_the_experts
