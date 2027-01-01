"""The state of a field and of a whole sequence, each from the states of its rows (D-269).

Only a field of a sequence becomes Final. Annotation asks whether a sequence is complete, to free
it from its batch, and ``FieldOfASequenceView`` counts a deployment's sequences by state for the
Field register. ``FieldView`` gives the state of each field that an exchange changed, as
Annotation gives it (UC-10 main.2). They apply the rules from here, because the kernel imports no
module (C14 of D-1066).
"""

from collections.abc import Collection, Mapping

from pacha.shared_kernel.enumerations import FieldState, SequenceState
from pacha.shared_kernel.identifiers import ObservationFieldId

type StatesByField = Mapping[ObservationFieldId, Collection[FieldState]]
"""The states of each field's rows on one sequence, one row per track for a field per animal."""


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

    A field answered per animal has one state for each track, and it is Final only when every
    one is. A field with no state has no answer yet, so it is not Final (D-269).

    Args:
        asked: The fields that the batch asks.
        states: The states of each field's rows on the sequence.

    Returns:
        True when every asked field has a state and all of them are Final; True for no field.
    """
    return all(
        bool(states.get(field)) and all(state is FieldState.FINAL for state in states[field])
        for field in asked
    )


def sequence_state(asked: Collection[ObservationFieldId], states: StatesByField) -> SequenceState:
    """Give the state of a sequence, as a deployment counts its sequences (UC-13 Retrieve).

    A sequence that no batch asks about any more, such as one whose batch was cancelled, keeps
    its answers (D-347). The fields that hold a row then decide in place of the asked ones.

    Args:
        asked: The fields that its batches ask; empty when no batch asks one.
        states: The states of each field's rows on the sequence.

    Returns:
        Unannotated while no field has an answer, Complete once every asked field is Final, and
        Open otherwise.
    """
    if all(state is FieldState.UNANNOTATED for rows in states.values() for state in rows):
        return SequenceState.UNANNOTATED
    return SequenceState.COMPLETE if is_complete(asked or states, states) else SequenceState.OPEN
