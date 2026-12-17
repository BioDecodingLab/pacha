"""The fields that an open batch asks and the sequences it frees follow from the fields' versions.

A retired or deleted field leaves the batch, a change of dependencies asks the new fields and
stops asking an old one that only the changed field led to, and a sequence whose asked fields are
all Final is complete (UC-43 Update step 4 and Delete step 2, UC-06, D-904, D-805). The rules read
no file, so each test gives the history of the fields that it needs.
"""

import uuid
from collections.abc import Mapping

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.batch_fields import FieldHistory, HistoryOf, asked_fields, is_complete
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import ObservationFieldId

SPECIES = ObservationFieldId(uuid.UUID(int=1))
TAIL = ObservationFieldId(uuid.UUID(int=2))
SEX = ObservationFieldId(uuid.UUID(int=3))
HEIGHT = ObservationFieldId(uuid.UUID(int=4))
HABITAT = ObservationFieldId(uuid.UUID(int=5))


def _history(
    *now: ObservationFieldId,
    first: tuple[ObservationFieldId, ...] | None = None,
    former: tuple[ObservationFieldId, ...] = (),
    ended: bool = False,
) -> FieldHistory:
    """Give a field that depends on ``now``, made as depending on ``first`` (``now`` by default)."""
    made = frozenset(now if first is None else first)
    return FieldHistory(
        ended=ended, first=made, now=frozenset(now), ever=made | frozenset(now) | frozenset(former)
    )


def _reading(histories: Mapping[ObservationFieldId, FieldHistory]) -> HistoryOf:
    # A field with no version that arrived depends on nothing and has not ended.
    return lambda field: histories.get(field, _history())


def test_a_retired_field_is_not_asked_and_the_fields_it_does_not_name_stay() -> None:
    histories = {TAIL: _history(SPECIES, ended=True)}

    asked = asked_fields(frozenset({SPECIES, TAIL}), _reading(histories))

    assert asked == {SPECIES}


def test_a_batch_that_asks_nothing_else_asks_nothing_once_its_field_ended() -> None:
    assert asked_fields(frozenset({TAIL}), _reading({TAIL: _history(ended=True)})) == frozenset()


def test_a_new_dependency_is_asked_and_one_that_only_the_changed_field_led_to_is_not() -> None:
    # The tail depended on the species and now depends on the height (UC-43 Update step 4).
    histories = {TAIL: _history(HEIGHT, first=(SPECIES,), former=(SPECIES,))}

    asked = asked_fields(frozenset({TAIL, SPECIES}), _reading(histories))

    assert asked == {TAIL, HEIGHT}


def test_a_dependency_that_the_batch_did_not_record_is_not_asked_when_it_is_no_change() -> None:
    # The species was Final everywhere when the batch was cut, so its record left it out, and
    # the tail still depends on it as it did when it was made.
    histories = {TAIL: _history(SPECIES)}

    assert asked_fields(frozenset({TAIL}), _reading(histories)) == {TAIL}


def test_an_old_dependency_stays_while_another_asked_field_leads_to_it() -> None:
    histories = {
        TAIL: _history(HEIGHT, first=(SPECIES,), former=(SPECIES,)),
        SEX: _history(SPECIES),
    }

    asked = asked_fields(frozenset({TAIL, SEX, SPECIES}), _reading(histories))

    assert asked == {TAIL, SEX, SPECIES, HEIGHT}


def test_an_old_dependency_stays_while_another_asked_field_leads_to_it_in_turn() -> None:
    # The sex depends on the habitat, which depends on the species.
    histories = {
        TAIL: _history(HEIGHT, first=(SPECIES,), former=(SPECIES,)),
        SEX: _history(HABITAT),
        HABITAT: _history(SPECIES),
    }

    asked = asked_fields(frozenset({TAIL, SEX, HABITAT, SPECIES}), _reading(histories))

    assert asked == {TAIL, SEX, HABITAT, SPECIES, HEIGHT}


def test_a_new_dependency_brings_the_fields_it_depends_on_in_turn() -> None:
    histories = {TAIL: _history(SEX, first=()), SEX: _history(SPECIES)}

    asked = asked_fields(frozenset({TAIL}), _reading(histories))

    assert asked == {TAIL, SEX, SPECIES}


def test_a_new_dependency_that_ended_is_not_asked() -> None:
    histories = {TAIL: _history(HEIGHT, first=()), HEIGHT: _history(ended=True)}

    assert asked_fields(frozenset({TAIL}), _reading(histories)) == {TAIL}


def test_a_dependency_that_a_later_version_names_again_is_not_taken_away() -> None:
    # The versions dropped the species and named it again, so the version in force depends on it.
    histories = {TAIL: _history(SPECIES, first=(SPECIES,), former=(HEIGHT,))}

    asked = asked_fields(frozenset({TAIL, SPECIES, HEIGHT}), _reading(histories))

    assert asked == {TAIL, SPECIES}


def test_a_retired_field_takes_back_nothing_of_its_own_changes() -> None:
    # The tail ended, so its change of dependencies asks nothing and takes nothing away.
    histories = {TAIL: _history(HEIGHT, first=(SPECIES,), former=(SPECIES,), ended=True)}

    assert asked_fields(frozenset({TAIL, SPECIES}), _reading(histories)) == {SPECIES}


def test_a_history_refuses_dependencies_that_it_never_named() -> None:
    with pytest.raises(ValueError, match="the dependencies that ever were"):
        FieldHistory(ended=False, first=frozenset(), now=frozenset({SPECIES}), ever=frozenset())


# The figures of UC-43 V5: an open batch of 100 sequences asks the species and a field that a
# coordinator restricts or retires, and the species of 30 sequences is Final.


def test_thirty_of_a_hundred_sequences_are_complete_once_the_field_leaves() -> None:
    species_final = [{SPECIES: [FieldState.FINAL]} if n < 30 else {} for n in range(100)]
    asked = asked_fields(frozenset({SPECIES, TAIL}), _reading({TAIL: _history(ended=True)}))

    complete = [is_complete(asked, states) for states in species_final]

    assert (asked, complete.count(True), complete.count(False)) == (frozenset({SPECIES}), 30, 70)


def test_a_sequence_is_not_complete_while_an_asked_field_has_no_answer() -> None:
    states = {SPECIES: [FieldState.FINAL]}

    assert [is_complete({SPECIES, TAIL}, states), is_complete({SPECIES}, states)] == [False, True]


@pytest.mark.parametrize(
    ("rows", "complete"),
    [
        ([FieldState.FINAL, FieldState.FINAL], True),
        ([FieldState.FINAL, FieldState.OPEN], False),
        ([FieldState.UNANNOTATED], False),
        ([], False),
    ],
    ids=["every track Final", "one track Open", "unannotated", "no row"],
)
def test_a_field_answered_per_animal_is_final_only_when_every_track_is(
    rows: list[FieldState], *, complete: bool
) -> None:
    assert is_complete({SPECIES}, {SPECIES: rows}) is complete


def test_a_batch_that_asks_no_field_has_only_complete_sequences() -> None:
    assert is_complete(frozenset(), {})


# Any dependencies, any end: no ended field is asked, and every asked field was recorded or is a
# dependency of an asked field that the rule did not take away.

_FIELDS = tuple(ObservationFieldId(uuid.UUID(int=100 + n)) for n in range(6))


@st.composite
def _worlds(
    draw: st.DrawFn,
) -> tuple[frozenset[ObservationFieldId], dict[ObservationFieldId, FieldHistory]]:
    # A field depends only on fields of a lower number, so no circle exists (UC-43 E9).
    histories: dict[ObservationFieldId, FieldHistory] = {}
    for position, field in enumerate(_FIELDS):
        lower = _FIELDS[:position]
        names = [
            draw(st.frozensets(st.sampled_from(lower))) if lower else frozenset() for _ in range(3)
        ]
        first, now, extra = names
        histories[field] = FieldHistory(
            ended=draw(st.booleans()), first=first, now=now, ever=first | now | extra
        )
    recorded = draw(st.frozensets(st.sampled_from(_FIELDS)))
    return recorded, histories


@given(_worlds())
def test_no_ended_field_is_asked_and_each_asked_field_has_a_reason(
    world: tuple[frozenset[ObservationFieldId], dict[ObservationFieldId, FieldHistory]],
) -> None:
    recorded, histories = world

    asked = asked_fields(recorded, _reading(histories))

    live = {field for field in recorded if not histories[field].ended}
    led_to = {field for each in asked for field in histories[each].now}
    assert not any(histories[field].ended for field in asked)
    assert asked <= live | led_to
    assert {field for field in live if field not in asked} <= {
        field for each in live for field in histories[each].former
    }
