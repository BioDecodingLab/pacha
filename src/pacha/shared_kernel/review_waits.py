"""Which rows of a field wait for an expert, and which sequences she still has to review (UC-16).

An expert or a specialist answers a doubtful field before PACHA names its value, because PACHA
learns her reliability from that answer (UC-16 main.2). Two modules need the same rules:

- Annotation reads them for her review screen, the review queue and the work of her batches.
- ``FieldView`` reads them for the report of an exchange, which shows her no Final value of a
  sequence that she still has to answer (UC-10 main.2, D-1018).

The kernel imports no module (C14 of D-1066), so the rules live here once, each as a condition of a
SQL statement over Annotation's file. A condition names its row of ``field_of_a_sequence`` ``s`` and
reads two parameters:

- ``:member`` is the person.
- ``:arrived_only`` is 1 for a read of what every computer derives alike, and 0 for a read of what
  her own computer shows, which counts her acts while their records wait (D-370).
"""

from collections.abc import Mapping
from typing import Final

from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    FieldState,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.field_reading import joined_no_other
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL, STILL_ANSWERS
from pacha.shared_kernel.identifiers import PersonId

# The answers o and a of a statement that end a wait for an expert: an expert's or a specialist's
# answer that arrived, counts, and was neither replaced by a newer one of hers nor discarded
# (D-241, D-370, D-521).
STANDING_EXPERT_ANSWER: Final = (
    "o.arrived_at IS NOT NULL AND a.counted = 1"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" AND a.state = '{AnswerState.CURRENT.value}'"
    f" AND a.author_role IN ('{Role.EXPERT.value}', '{Role.SPECIALIST.value}')"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)

# Whether the entry q of the review queue waits for an expert, for the reads of the experts' side.
# The mark of a sensitive species ends at the first expert's agreement, because annotators may
# answer again from then on (D-741, D-944). Her agreement alone makes no such species Final, so the
# entry still waits for a second expert while the row is not Final and an answer of an expert or a
# specialist stands on it (UC-07 V3, UC-16 post). Two kinds of read ask the mark alone:
# - The reads that decide what annotators may answer.
# - _ROWS_HELD_BY of Annotation's doubt_reads. A review batch keeps such a species that an expert
#   answered until it is Final, and BatchLimits.of_experts asks for each kept row that is not Final,
#   so the second expert has her place in the batch without this condition.
ENTRY_WAITS_FOR_AN_EXPERT: Final = (
    "(q.waiting = 1"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" OR (q.reason = '{ReviewReason.SENSITIVE_SPECIES.value}' AND EXISTS ("
    "SELECT 1 FROM field_of_a_sequence w JOIN observation o ON o.field_of_a_sequence = w.id"
    " JOIN answer a ON a.id = o.id WHERE w.id = q.field_of_a_sequence"
    f" AND w.state <> '{FieldState.FINAL.value}' AND {STANDING_EXPERT_ANSWER})))"
)

# She showed the answers of the row, so an answer of hers would no longer be blind (UC-16 E9). Her
# own computer keeps a field that she showed while its record waits, so a read of what arrived
# leaves that field out, as every other computer does (D-370).
SHOWN_TO_HER: Final = (
    "EXISTS (SELECT 1 FROM shown_field w WHERE w.field_of_a_sequence = s.id"
    " AND w.person = :member AND (:arrived_only = 0 OR w.arrived_at IS NOT NULL))"
)

# An answer x of hers that still answers the row (pacha.shared_kernel.given_answers). One that waits
# for the animal's species does too, since it counts again once that species is Final (UC-48 E9).
_ANSWER_OF_HERS: Final = (
    "SELECT 1 FROM answer x"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " JOIN observation xo ON xo.id = x.id"
    " WHERE xo.field_of_a_sequence = s.id AND x.classified_by = :member"
    f" AND (:arrived_only = 0 OR {COUNTS_ONCE_FINAL.format(answer='x')})"
    f" AND {STILL_ANSWERS.format(answer='x')}"
)

ANSWERED_BY_HER: Final = f"EXISTS ({_ANSWER_OF_HERS})"
"""She answered the row, and her answer still answers it."""

# The doubt of a queue entry that she raised, or an answer of hers that flags the field, makes it
# flagged (UC-16 E2). Her doubt of a model's label waits for no review batch, so it takes no work
# from her (UC-21 V16.2, D-943).
FLAGGED_BY_HER: Final = (
    f"(EXISTS ({_ANSWER_OF_HERS} AND x.flagged = 1)"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " OR EXISTS (SELECT 1 FROM review_queue_entry q"
    " WHERE q.field_of_a_sequence = s.id AND q.raised_by = :member AND q.model_label IS NULL))"
)

# The holder of the escalation ef, which is her assignment a, still holds its field. She escalates
# it on as the author of a later escalation that names it (UC-19 main.2), and she gives it back by a
# give-back that counted (UC-19 E8). The escalation by which a coordinator replaces a person takes
# no field from that coordinator (UC-19 E10.1, D-544).
STILL_WITH_ITS_HOLDER: Final = (
    "NOT EXISTS (SELECT 1 FROM escalation_escalated_fields nf"
    " JOIN assignment n ON n.id = nf.escalation JOIN escalation ne ON ne.id = n.id"
    " WHERE nf.field_of_a_sequence = ef.field_of_a_sequence AND n.assigned_by = a.holder"
    " AND n.issued_at > a.issued_at AND (:arrived_only = 0 OR ne.arrived = 1)"
    " AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = n.id))"
    " AND NOT EXISTS (SELECT 1 FROM give_back g"
    " WHERE g.escalation = ef.escalation AND g.field = ef.field_of_a_sequence)"
)

_HELD_NOW: Final = "h.held = 1"


def waits_for_her(held: str) -> str:
    """Write the condition that a row waits for an expert, or for her own answer to a check.

    The batch of an experts' check asks each of its fields without an entry of the review queue,
    and it asks them of one expert alone (UC-47 V6).

    Args:
        held: The condition that a row ``h`` of ``held_field`` is still held, which a read of what
            arrived writes in its own way.

    Returns:
        The condition.
    """
    return (
        "(EXISTS (SELECT 1 FROM review_queue_entry q"  # noqa: S608  # nosec B608  # The code's own text.
        f"  WHERE q.field_of_a_sequence = s.id AND {ENTRY_WAITS_FOR_AN_EXPERT})"
        " OR EXISTS (SELECT 1 FROM held_field h JOIN review_batch k ON k.id = h.review_batch"
        f"  WHERE h.field_of_a_sequence = s.id AND {held} AND k.checked_by = :member))"
    )


# The rows that her open review batches and the escalations to her hold, and then the sequences on
# which one of them waits for her. Annotation's ReviewReads.held_rows gives the same rows to her
# review screen, and its still_waiting keeps the same ones, so a change of one changes the other:
# - a take counts once its record has arrived (UC-01 main.4);
# - a batch holds a field for every animal of the sequence, those of a joined track aside (UC-37);
# - a sequence in repair counts, since it returns to her once its media open again (UC-16 E1.2).
# The only active expert also answers a field that she showed as a coordinator (UC-16 E9). Its value
# is no news to her, so the row leaves no sequence here.
_LEFT_TO_REVIEW: Final = (
    "WITH hers (id) AS ("  # noqa: S608  # nosec B608  # Joins the fixed text above only.
    "SELECT s.id FROM assignment a JOIN batch_assignment b ON b.id = a.id"
    f" JOIN held_field h ON h.review_batch = b.batch AND {_HELD_NOW}"
    " JOIN field_of_a_sequence held ON held.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence s ON s.sequence = held.sequence AND s.field = held.field"
    " WHERE a.holder = :member AND a.state IN (:issued, :worked)"
    " AND json_extract(b.covered_sequences, '$.arrival') IS NOT NULL"
    " UNION SELECT ef.field_of_a_sequence FROM escalation_escalated_fields ef"
    " JOIN assignment a ON a.id = ef.escalation"
    f" WHERE a.holder = :member AND a.state IN (:issued, :worked) AND {STILL_WITH_ITS_HOLDER})"
    " SELECT DISTINCT s.sequence FROM hers JOIN field_of_a_sequence s ON s.id = hers.id"
    f" WHERE {joined_no_other('s')} AND {waits_for_her(_HELD_NOW)}"
    f" AND NOT {SHOWN_TO_HER} AND NOT {ANSWERED_BY_HER} AND NOT {FLAGGED_BY_HER}"
)


def sequences_left_to_review(person: PersonId) -> tuple[str, Mapping[str, str | int]]:
    """Give the statement that lists the sequences a person still has to review, over Annotation.

    PACHA names no value of a doubtful field before she has answered it, so no screen shows her a
    Final value of the sequence before (UC-16 main.2, D-1018). ``sequences_left_to`` lists those of
    her annotation batches.

    Args:
        person: The expert or specialist who reads.

    Returns:
        The statement and its parameters. Each row holds the identifier of a sequence with a field
        that waits for her, in an open review batch of hers or in an escalation to her.
    """
    return _LEFT_TO_REVIEW, {
        "member": str(person),
        "arrived_only": 0,
        "issued": AssignmentState.ISSUED.value,
        "worked": AssignmentState.BEING_WORKED.value,
    }
