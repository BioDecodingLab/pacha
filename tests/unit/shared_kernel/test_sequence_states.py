"""The state of a whole sequence follows from the states of its fields (D-269, UC-13 Retrieve).

The rules read no file, so each test gives the states that it needs.
"""

import uuid
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FieldState, SequenceState
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.sequence_states import (
    StatesByField,
    field_state,
    is_complete,
    sequence_state,
)

SPECIES: Final = ObservationFieldId(uuid.UUID(int=1))
SEX: Final = ObservationFieldId(uuid.UUID(int=2))
FINAL: Final = FieldState.FINAL
OPEN: Final = FieldState.OPEN
UNANNOTATED: Final = FieldState.UNANNOTATED


def test_a_sequence_is_not_complete_while_an_asked_field_has_no_answer() -> None:
    states = {SPECIES: [FINAL]}

    assert [is_complete({SPECIES, SEX}, states), is_complete({SPECIES}, states)] == [False, True]


@pytest.mark.parametrize(
    ("rows", "complete"),
    [([FINAL, FINAL], True), ([FINAL, OPEN], False), ([UNANNOTATED], False), ([], False)],
    ids=["every track Final", "one track Open", "unannotated", "no row"],
)
def test_a_field_answered_per_animal_is_final_only_when_every_track_is(
    rows: list[FieldState], *, complete: bool
) -> None:
    assert is_complete({SPECIES}, {SPECIES: rows}) is complete


def test_a_batch_that_asks_no_field_has_only_complete_sequences() -> None:
    assert is_complete(frozenset(), {})


@pytest.mark.parametrize(
    ("asked", "states", "state"),
    [
        pytest.param({SPECIES}, {}, SequenceState.UNANNOTATED, id="no field has a row"),
        pytest.param(
            {SPECIES},
            {SPECIES: [UNANNOTATED], SEX: [UNANNOTATED]},
            SequenceState.UNANNOTATED,
            id="nobody answered any field",
        ),
        pytest.param({SPECIES}, {SPECIES: [OPEN]}, SequenceState.OPEN, id="an asked field is open"),
        pytest.param(
            {SEX},
            {SPECIES: [FINAL]},
            SequenceState.OPEN,
            id="a field that no batch asks any more holds the only answers",
        ),
        pytest.param(
            {SPECIES},
            {SPECIES: [FINAL], SEX: [OPEN]},
            SequenceState.COMPLETE,
            id="the open field is asked by no batch",
        ),
        pytest.param(
            set(),
            {SPECIES: [FINAL]},
            SequenceState.COMPLETE,
            id="no batch asks a field, and every row is Final",
        ),
        pytest.param(
            set(),
            {SPECIES: [FINAL], SEX: [OPEN]},
            SequenceState.OPEN,
            id="no batch asks a field, and one row is open",
        ),
    ],
)
def test_a_sequence_takes_its_state_from_its_answers_and_the_fields_asked(
    asked: set[ObservationFieldId], states: StatesByField, state: SequenceState
) -> None:
    assert sequence_state(asked, states) is state


def test_a_field_is_final_only_when_every_track_is() -> None:
    assert field_state([FieldState.FINAL, FieldState.OPEN]) is FieldState.OPEN
    assert field_state([FieldState.FINAL, FieldState.FINAL]) is FieldState.FINAL
    assert field_state([]) is FieldState.UNANNOTATED
