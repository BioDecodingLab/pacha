"""Unit tests of ShownField and of the step that makes it, FieldOfASequence.open_for (A91).

The class guards two rules that its constructor and its step must always hold: a shown field is
dated with a time zone, and a field gives one shown field to a coordinator, never a second.
"""

import datetime as dt
import uuid

import pytest

from pacha.annotation.domain import FieldOfASequence, ShownField
from pacha.shared_kernel.enumerations import FieldKind, FieldState
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)

_ROW = FieldOfASequenceId(uuid.UUID(int=1))
_SEQUENCE = SequenceId(uuid.UUID(int=2))
_COORDINATOR = PersonId(uuid.UUID(int=3))
_OTHER = PersonId(uuid.UUID(int=4))
_NOON = dt.datetime(2030, 3, 10, 12, tzinfo=dt.UTC)


def _field(*shown_by: PersonId) -> FieldOfASequence:
    return FieldOfASequence(
        answers_still_needed=1,
        disputed_blank=False,
        field=ObservationFieldId(uuid.UUID(int=5)),
        final_kind=None,
        final_number=None,
        final_under_waiver=False,
        id=_ROW,
        kind=FieldKind.LIST_OF_VALUES,
        lead=0.0,
        names_sensitive_species=False,
        needs_another_expert=False,
        people_values=frozenset(),
        sequence=_SEQUENCE,
        several_values=False,
        shown_by=frozenset(shown_by),
        state=FieldState.OPEN,
        track=None,
        values=frozenset(),
    )


def test_a_field_is_shown_by_the_people_of_its_set_and_by_no_one_else() -> None:
    a_field = _field(_COORDINATOR)

    assert a_field.was_shown_by(_COORDINATOR)
    assert not a_field.was_shown_by(_OTHER)


def test_opening_a_field_gives_a_shown_field_that_names_the_field_the_sequence_and_the_person() -> (
    None
):
    shown = _field().open_for(_COORDINATOR, _NOON, closes_answers=True)

    assert (shown.field_of_a_sequence, shown.sequence, shown.person) == (
        _ROW,
        _SEQUENCE,
        _COORDINATOR,
    )
    assert (shown.shown_at, shown.closes_answers) == (_NOON, True)
    assert shown.body() == {
        "field_of_a_sequence": str(_ROW),
        "sequence": str(_SEQUENCE),
        "shown_at": "2030-03-10T12:00:00.000000+00:00",
        "closes_answers": True,
    }


def test_opening_a_field_keeps_the_answers_open_unless_the_whole_sequence_is_shown() -> None:
    assert not _field().open_for(_COORDINATOR, _NOON).closes_answers


def test_a_field_that_she_showed_gives_her_no_second_shown_field() -> None:
    with pytest.raises(ValueError, match="already showed"):
        _field(_COORDINATOR).open_for(_COORDINATOR, _NOON)


def test_a_field_that_another_coordinator_showed_still_opens_for_her() -> None:
    assert _field(_OTHER).open_for(_COORDINATOR, _NOON).person == _COORDINATOR


def test_a_shown_field_refuses_a_time_without_a_zone() -> None:
    naive = dt.datetime(2030, 3, 10, 12)  # noqa: DTZ001  # The test needs a time with no zone.

    with pytest.raises(ValueError, match="no time zone"):
        ShownField(RecordId(uuid.uuid4()), _ROW, _SEQUENCE, _COORDINATOR, naive)
