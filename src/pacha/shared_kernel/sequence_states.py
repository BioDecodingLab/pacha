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
        names_track: Whether the row is about one animal, whose track it names, and not about the
            whole sequence. A blank describes the whole sequence, so it answers a row that names
            no track.
    """

    state: FieldState
    final_blank: bool
    names_track: bool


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
    is. A field with no row has no answer yet, so it is not Final (D-269). A Final blank completes
    its sequence, whatever the other rows hold (``is_final_as_blank``, D-277).

    Args:
        asked: The fields that the batch asks.
        states: The rows of each field on the sequence.

    Returns:
        True when every asked field is Final, or when the sequence is Final as blank; True for no
        field.
    """
    return is_final_as_blank(states) or all(
        field_state([row.state for row in states.get(each, ())]) is FieldState.FINAL
        for each in asked
    )


def is_final_as_blank(states: StatesByField) -> bool:
    """Tell whether a sequence is Final as blank, so that no row of it asks anybody (D-277).

    For example, one person marks an animal, four others answer blank, and an expert confirms the
    blank. The row of the whole sequence is then Final as blank. The rows of the animal stay Open
    and ask nobody, because no record closes them. They ask again when an expert's different answer
    takes the blank out of Final (D-247). A sequence on which the type of one animal is Final as
    something else than a blank shows that animal, so it is no blank.

    Args:
        states: The rows of every field on the sequence, also of a field that its batch does not
            ask, since the observation type decides whoever asked it.

    Returns:
        True when the row of the whole sequence is Final as blank and no animal's own type is
        Final as another value.
    """
    # Only «Tipo de observación» has a blank among its values, so a field with a row that is Final
    # as blank is that field.
    return any(
        any(row.final_blank and not row.names_track for row in rows)
        and not any(_confirms_an_animal(row) for row in rows)
        for rows in states.values()
    )


def _confirms_an_animal(of_the_type: RowState) -> bool:
    return (
        of_the_type.names_track
        and of_the_type.state is FieldState.FINAL
        and not of_the_type.final_blank
    )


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
