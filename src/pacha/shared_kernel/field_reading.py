"""What a person may read of the fields of a sequence, by the rules that two modules share.

Annotation's service applies these rules to its own reads. ``FieldView`` applies them to the list
of the fields that an exchange changed, which Synchronisation and membership shows (UC-10 main.2).
The kernel imports no module (C14 of D-1066), so the rules live here once:

- ``may_answer`` tells whether her roles open a restricted field to her (D-955).
- ``sequences_left_to`` finds the sequences that she still has to answer. She reads no Final value
  there, so her own work stays independent (D-1018).
- ``asks_annotators`` tells whether a field of a sequence still has work for annotators. The work of
  a batch and ``sequences_left_to`` both read it, but only the second counts a field that an expert
  reopened.
- ``joined_no_other`` leaves out the rows that wait for nobody, since their track joined another,
  and ``track_goes_on`` leaves out the rows of a removed animal too.
- ``final_value_name`` gives the words that a Final field shows.
"""

import json
from collections.abc import Collection, Mapping
from collections.abc import Set as AbstractSet
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    FieldReaders,
    FieldState,
    FinalKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.identifiers import PersonId

# The roles that may answer a field of each kind of readers, or None when every member may. A
# field kept to the coordinators is answered by them alone, and the coordinators choose whether
# experts and specialists answer a restricted field too (D-955, D-1021).
_MAY_ANSWER: Final[Mapping[FieldReaders, frozenset[Role] | None]] = MappingProxyType(
    {
        FieldReaders.EVERY_MEMBER: None,
        FieldReaders.COORDINATORS_ONLY: frozenset({Role.COORDINATOR}),
        FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS: frozenset(
            {Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST}
        ),
    }
)


def joined_no_other(row: str) -> str:
    """Write the SQL condition that leaves out the fields of a track that joined another.

    No answer lies on such a field, so its row stays Unannotated for good. A read that counted
    the row would never show the field as Done (UC-37 main.1, D-1114). The condition keeps the
    row of a whole sequence, which has no track, and the rows of an animal that a person removed.

    Args:
        row: The name that the statement gives to its row of ``field_of_a_sequence``.

    Returns:
        The condition, which takes no parameter.
    """
    return (
        "NOT EXISTS"  # noqa: S608  # nosec B608  # The name of a row in a fixed statement.
        " (SELECT 1 FROM removal_record r"
        f" WHERE r.counts_on IS NOT NULL AND r.removed = {row}.track)"
    )


def track_goes_on(row: str) -> str:
    """Write the SQL condition that leaves out the fields of a track that ended.

    Nobody answers such a field: a person removed its animal (UC-02 V7.4), or the track joined
    another one (UC-37 main.1). A removal counts here from the moment her computer writes it, since
    she sees her own act at once (D-577). The condition keeps the row of a whole sequence, which
    has no track.

    Args:
        row: The name that the statement gives to its row of ``field_of_a_sequence``.

    Returns:
        The condition, which takes no parameter.
    """
    return (
        "NOT EXISTS"  # noqa: S608  # nosec B608  # The name of a row in a fixed statement.
        f" (SELECT 1 FROM removal_record r WHERE r.removed = {row}.track)"
    )


def asks_annotators(sequence: str, field: str, *, counts_reopened: bool) -> str:
    """Write the SQL condition that a field of a sequence still has work for annotators.

    The following rules decide it:

    - A sequence in repair asks nobody (D-301).
    - The rows of a track that ended count for nothing, as if the field had no row there
      (``track_goes_on``).
    - A field has work left when it has no row yet, or when one of its rows, one per animal for a
      field answered per animal, is not Final (D-269).
    - A row that an expert's answer took out of Final waits for the other experts, so a batch has no
      work there (D-943). Only ``counts_reopened`` makes it count.
    - A sequence that is Final as blank asks nobody, since it shows no animal to describe. The rows
      of an animal that somebody marked keep their state, and they give work again when the blank is
      no longer Final (D-277, D-247).
    - A species that went to the experts as «Especie sensible» needs no more annotators (D-944).

    Args:
        sequence: The column of the statement that names the sequence.
        field: The column that names the observation field.
        counts_reopened: Whether a row that an expert's answer took out of Final counts as work.
            A batch asks nobody new for it. A person who already holds the batch still finds the
            sequence on her canvas, so what she has left to answer counts it (D-1018).

    Returns:
        The condition, which takes no parameter.
    """
    left_out = "" if counts_reopened else " AND s.reopened_by_expert IS NOT 1"
    its_rows = f"s.sequence = {sequence} AND s.field = {field} AND {track_goes_on('s')}"
    return (
        "NOT EXISTS (SELECT 1 FROM sequence_repair r"  # noqa: S608  # nosec B608  # The names of two columns.
        f"  WHERE r.sequence = {sequence} AND r.in_repair = 1)"
        f" AND NOT {_is_final_as_blank(sequence)}"
        f" AND (NOT EXISTS (SELECT 1 FROM field_of_a_sequence s WHERE {its_rows})"
        f"  OR EXISTS (SELECT 1 FROM field_of_a_sequence s WHERE {its_rows}"
        f"   AND s.state <> '{FieldState.FINAL.value}'{left_out}))"
        " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence s"
        "  JOIN review_queue_entry q ON q.field_of_a_sequence = s.id"
        f"  WHERE {its_rows}"
        f"  AND q.waiting = 1 AND q.reason = '{ReviewReason.SENSITIVE_SPECIES.value}')"
    )


def _is_final_as_blank(sequence: str) -> str:
    # The statement's form of ``is_final_as_blank`` of ``sequence_states``, so the two change
    # together: the observation type is Final as blank on the row of the whole sequence, and on no
    # track that goes on is it Final as another value.
    return (
        "EXISTS"  # noqa: S608  # nosec B608  # The names of rows and of a column.
        " (SELECT 1 FROM field_of_a_sequence b"
        f"  WHERE b.sequence = {sequence} AND b.final_blank = 1 AND b.track IS NULL"
        "  AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence o"
        "   WHERE o.sequence = b.sequence AND o.field = b.field AND o.final_blank = 0"
        f"   AND o.state = '{FieldState.FINAL.value}' AND o.track IS NOT NULL"
        f"   AND {track_goes_on('o')}))"
    )


# Her open assignments that count, joined with the fields that each annotation batch asks of the
# sequences it still holds; a review batch has no such field, and sequences_left_to_review of
# review_waits lists its sequences. A discarded answer counts as no answer, and a newer one replaces
# a superseded one (D-521, D-419), as Annotation's service reads them for the work of a batch.
_LEFT_TO_HER: Final = (
    "SELECT DISTINCT m.sequence FROM assignment a"  # noqa: S608  # nosec B608  # Joins a constant only.
    " JOIN batch_assignment b ON b.id = a.id"
    " JOIN batch_membership m ON m.batch = b.batch AND m.held = 1"
    " JOIN annotation_batch_asked_fields f ON f.annotation_batch = m.batch"
    " LEFT JOIN observation_field o ON o.id = f.observation_field"
    " WHERE a.holder = ? AND a.state IN (?, ?)"
    " AND json_extract(b.covered_sequences, '$.arrival') IS NOT NULL"
    " AND m.sequence IN (SELECT value FROM json_each(b.covered_sequences, '$.sequences'))"
    " AND COALESCE(o.readers, ?) IN (SELECT value FROM json_each(?))"
    f" AND {asks_annotators('m.sequence', 'f.observation_field', counts_reopened=True)}"
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence s"
    "  JOIN observation n ON n.field_of_a_sequence = s.id JOIN answer w ON w.id = n.id"
    "  WHERE s.sequence = m.sequence AND s.field = f.observation_field"
    "  AND w.classified_by = a.holder AND w.state = ?"
    "  AND w.id NOT IN (SELECT answer FROM discard_discarded_answers))"
)


def may_answer(readers: FieldReaders, roles: AbstractSet[Role]) -> bool:
    """Tell whether a person with these roles may read and answer a field kept to these readers.

    Args:
        readers: Who the coordinators allowed to read and answer the field (D-955).
        roles: The roles the person holds now.

    Returns:
        True when every member may answer, or when one of her roles is among the allowed ones.
    """
    allowed = _MAY_ANSWER[readers]
    return allowed is None or not allowed.isdisjoint(roles)


def sequences_left_to(person: PersonId, roles: AbstractSet[Role]) -> tuple[str, tuple[str, ...]]:
    """Give the statement that lists the sequences a person still has to answer, over Annotation.

    Her own work on a sequence stays independent until she has answered every field that the
    batch asks of her there, so no screen shows her a Final value of the sequence before (D-1018).

    Args:
        person: The person who reads.
        roles: The roles she holds now.

    Returns:
        The statement and its parameters. Each row holds the identifier of a sequence that an
        unfinished annotation assignment of hers covers and that has a field waiting for her.
    """
    open_to_her = sorted(readers.value for readers in FieldReaders if may_answer(readers, roles))
    return _LEFT_TO_HER, (
        str(person),
        AssignmentState.ISSUED.value,
        AssignmentState.BEING_WORKED.value,
        FieldReaders.EVERY_MEMBER.value,
        json.dumps(open_to_her),
        AnswerState.CURRENT.value,
    )


def final_value_name(
    kind: FinalKind | None, number: float | None, values: Collection[str]
) -> str | None:
    """Give the words that a Final field shows: its number, its values or how it closed (A84).

    Args:
        kind: How the field is Final, or None when the file keeps no kind.
        number: Its Final number, or None for a field that takes no number.
        values: The names of its Final values, in the order to show; empty when it has none.

    Returns:
        The words, or None for a species field that is Final at a genus that the list holds no
        value of, which has no name to show (D-293).
    """
    if number is not None:
        return f"{number:g}"
    if values:
        return ", ".join(values)
    return None if kind in {None, FinalKind.VALUE} else kind.value
