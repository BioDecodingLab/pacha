"""The state of a field and of a whole sequence, each from the states of its rows (D-269).

Only a field of a sequence becomes Final. Annotation asks whether a sequence is complete, to free
it from its batch, and ``FieldOfASequenceView`` counts a deployment's sequences by state for the
Field register. ``FieldView`` gives the state of each field that an exchange changed, as
Annotation gives it (UC-10 main.2). They apply the rules from here, because the kernel imports no
module (C14 of D-1066).
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import FieldState, SequenceState
from pacha.shared_kernel.identifiers import ObservationFieldId


@dataclass(frozen=True)
class RowState:
    """What one row of a field tells of its sequence.

    Attributes:
        state: The state of the row.
        final_blank: Whether the row is Final as blank, which only «Tipo de observación» can be
            (D-277).
    """

    state: FieldState
    final_blank: bool


type StatesByField = Mapping[ObservationFieldId, Collection[RowState]]
"""The rows of each field on one sequence, one row per track for a field answered per animal."""


def rows_by_field(rows: Iterable[tuple[ObservationFieldId, RowState]]) -> StatesByField:
    """Gather the rows of one sequence under their fields, as ``is_complete`` reads them.

    Args:
        rows: Each row of the sequence, with its observation field.

    Returns:
        The rows of each field that has one.
    """
    gathered: defaultdict[ObservationFieldId, list[RowState]] = defaultdict(list)
    for field, row in rows:
        gathered[field].append(row)
    return dict(gathered)


def field_state(states: Collection[FieldState]) -> FieldState:
    """Give the state of a field over its rows, one per track for a field answered per animal.

    The field is Final only when every row is, and Open when one row is (D-269).

    Args:
        states: The state of each row.

    Returns:
        The field's state.
    """
    if states and all(state is FieldState.FINAL for state in states):
        return FieldState.FINAL
    if FieldState.OPEN in states:
        return FieldState.OPEN
    return FieldState.UNANNOTATED


def is_complete(asked: Collection[ObservationFieldId], states: StatesByField) -> bool:
    """Tell whether a sequence is complete, that is, whether every field its batch asks is Final.

    A field answered per animal has one row for each track, and it is Final only when every one
    is. A field with no row has no answer yet, so it is not Final (D-269). A sequence that is Final
    as blank has no animal to describe (D-277), so a row that no answer in force holds then asks
    nothing, as a missing row does. Such a row stays where its author replaced her animal with a
    blank, or where a coordinator discarded the answer.

    Args:
        asked: The fields that the batch asks.
        states: The rows of each field on the sequence.

    Returns:
        True when every asked field is Final, or when the sequence is Final as blank and each
        answered row of the asked fields is Final; True for no field.
    """
    answered = {
        field: [row for row in rows if row.state is not FieldState.UNANNOTATED]
        for field, rows in states.items()
    }
    if _is_final_as_blank(answered):
        return all(
            row.state is FieldState.FINAL for each in asked for row in answered.get(each, ())
        )
    return all(
        field_state([row.state for row in states.get(each, ())]) is FieldState.FINAL
        for each in asked
    )


def _is_final_as_blank(answered: StatesByField) -> bool:
    # Only «Tipo de observación» has a blank among its values, so a field whose every answered row
    # is Final as blank is that field. One track of another type may show an animal to describe.
    return any(rows and all(row.final_blank for row in rows) for rows in answered.values())


def sequence_state(asked: Collection[ObservationFieldId], states: StatesByField) -> SequenceState:
    """Give the state of a sequence, as a deployment counts its sequences (UC-13 Retrieve).

    A sequence that no batch asks about any more, such as one whose batch was cancelled, keeps
    its answers (D-347). The fields that hold a row then decide in place of the asked ones.

    Args:
        asked: The fields that its batches ask; empty when no batch asks one.
        states: The rows of each field on the sequence.

    Returns:
        Unannotated while no field has an answer, Complete once ``is_complete`` holds, and Open
        otherwise.
    """
    if all(row.state is FieldState.UNANNOTATED for rows in states.values() for row in rows):
        return SequenceState.UNANNOTATED
    return SequenceState.COMPLETE if is_complete(asked or states, states) else SequenceState.OPEN
