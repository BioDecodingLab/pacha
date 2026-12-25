"""The rules of the review screen: who is left a field, in which order, and what her answer locks.

Hypothesis generates the rows and the order in which she set fields aside, and each test states a
rule that holds for every one of them (UC-16 main.1, V5, V11, V12, E2, E4, E9; Robust Python,
Ch. 23).
"""

import datetime as dt
import itertools
import random
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.demand import Mix
from pacha.annotation.consensus.field_states import FieldReading
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.rule import OptionVote, Points
from pacha.annotation.reviewing import (
    COUNT_OF_ZERO,
    AnswerRow,
    HeldRow,
    answer_lock,
    answer_mixes,
    answer_view,
    anything_left,
    broken_rules,
    deadline_of,
    in_batch_order,
    is_only_expert_among,
    left_for_her,
    neighbour,
    next_in_order,
    position_of,
    rule_standing,
    waits_for,
)
from pacha.shared_kernel.dtos import Answer, AnswerMix
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    Direction,
    FieldState,
    Role,
    Severity,
    WaitsFor,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
)

_JUDGEMENT: Final = FieldJudgement(
    state=FieldState.OPEN,
    final_kind=None,
    final_number=None,
    lead=Points(0),
    answers_still_needed=1,
    superseded=frozenset(),
)
_ASSIGNMENT: Final = AssignmentId(uuid.UUID(int=1))
_OBSERVATION: Final = ObservationFieldId(uuid.UUID(int=2))
_BEGIN: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_MINUTE: Final = dt.timedelta(minutes=1)
_HER, _OTHER = (PersonId(uuid.UUID(int=number)) for number in (3, 4))


def _row(number: int, **changes: Any) -> HeldRow:  # noqa: ANN401  # A test names the fields it changes.
    base = HeldRow(
        field=FieldOfASequenceId(uuid.UUID(int=1_000 + number)),
        sequence=SequenceId(uuid.UUID(int=2_000 + number)),
        assignment=_ASSIGNMENT,
        batch=None,
        lead=1.0,
        escalated=False,
        waiting=True,
        answered=False,
        flagged=False,
        shown=False,
    )
    return replace(base, **changes)


rows = st.lists(
    st.builds(
        _row,
        st.integers(min_value=0, max_value=60),
        lead=st.floats(min_value=0.0, max_value=10.0),
        escalated=st.booleans(),
    ),
    unique_by=lambda row: row.field,
    min_size=1,
    max_size=12,
)


def _ordered(
    held: list[HeldRow],
    *,
    set_aside: Sequence[FieldOfASequenceId] = (),
    left_open: Mapping[FieldOfASequenceId, dt.datetime] | None = None,
) -> list[HeldRow]:
    return next_in_order(held, set_aside=set_aside, left_open=left_open or {})


def _taken(held: list[HeldRow]) -> dict[SequenceId, dt.datetime]:
    return {
        row.sequence: _BEGIN + dt.timedelta(minutes=int(row.sequence.int % 1_000)) for row in held
    }


# Which rows are left for her.


def test_a_row_that_waits_and_that_she_did_nothing_with_is_left_for_her() -> None:
    assert left_for_her([_row(1)], holds_here=None, is_only_expert=False) == [_row(1)]


def test_a_row_that_no_queue_entry_waits_for_is_not_left_for_her() -> None:
    assert left_for_her([_row(1, waiting=False)], holds_here=None, is_only_expert=False) == []


def test_a_row_she_answered_is_left_for_another_expert() -> None:
    assert left_for_her([_row(1, answered=True)], holds_here=None, is_only_expert=False) == []


def test_a_row_she_flagged_is_left_for_another_expert() -> None:
    assert left_for_her([_row(1, flagged=True)], holds_here=None, is_only_expert=False) == []


def test_a_row_whose_sequence_is_in_repair_is_not_left_for_her() -> None:
    assert left_for_her(
        [_row(1, in_repair=True), _row(2)], holds_here=None, is_only_expert=False
    ) == [_row(2)]


@pytest.mark.parametrize(
    ("experts", "alone"),
    [([], False), ([_HER], True), ([_HER, _HER], True), ([_HER, _OTHER], False), ([_OTHER], False)],
    ids=[
        "no expert",
        "one expert",
        "one expert named twice",
        "two experts",
        "the only expert is somebody else",
    ],
)
def test_a_person_is_the_only_expert_while_the_organisation_has_her_and_no_other(
    experts: list[PersonId], *, alone: bool
) -> None:
    assert is_only_expert_among(_HER, experts) is alone


def test_the_only_active_expert_keeps_a_row_whose_answers_she_showed_until_she_deals_with_it() -> (
    None
):
    rows = [
        _row(1, shown=True),
        _row(2, shown=True, answered=True),
        _row(3, shown=True, flagged=True),
        _row(4, shown=True, waiting=False),
    ]

    assert left_for_her(rows, holds_here=None, is_only_expert=True) == [_row(1, shown=True)]


def test_a_row_whose_answers_she_showed_as_a_coordinator_is_no_longer_left_for_her() -> None:
    assert left_for_her([_row(1, shown=True)], holds_here=None, is_only_expert=False) == []


def test_without_the_cloud_store_only_the_rows_whose_media_are_here_are_left() -> None:
    here = _row(1)
    away = _row(2)

    found = left_for_her(
        [away, here], holds_here=lambda sequence: sequence == here.sequence, is_only_expert=False
    )

    assert found == [here]


@given(rows)
def test_a_row_is_left_only_when_every_condition_holds(held: list[HeldRow]) -> None:
    for row in left_for_her(held, holds_here=None, is_only_expert=False):
        assert row.waiting
        assert not row.answered
        assert not row.flagged
        assert not row.shown


# The order in which the rows come.


@given(rows)
def test_the_next_row_is_an_escalated_one_when_any_is_left(held: list[HeldRow]) -> None:
    first = _ordered(held)[0]

    assert first.escalated == any(row.escalated for row in held)


@given(rows)
def test_among_rows_of_one_kind_the_least_certain_comes_first(held: list[HeldRow]) -> None:
    ordered = _ordered(held)

    for earlier, later in itertools.pairwise(ordered):
        if earlier.escalated == later.escalated:
            assert earlier.lead <= later.lead


@given(rows, st.randoms())
def test_the_order_does_not_depend_on_the_order_the_file_gave_the_rows(
    held: list[HeldRow], shuffler: random.Random
) -> None:
    shuffled = list(held)
    shuffler.shuffle(shuffled)

    assert _ordered(shuffled) == _ordered(held)


@given(rows)
def test_a_field_she_set_aside_comes_back_after_the_others_in_the_order_she_set_it_aside(
    held: list[HeldRow],
) -> None:
    aside = [row.field for row in held[::2]]

    ordered = [row.field for row in _ordered(held, set_aside=aside)]

    assert ordered[len(ordered) - len(aside) :] == aside
    assert set(ordered[: len(ordered) - len(aside)]).isdisjoint(aside)


def test_a_field_that_came_back_from_repair_comes_last_in_the_order_it_came_back() -> None:
    # The later return takes the lower identifier, so an order by identifier would put it first.
    fresh, later_aside = _row(1), _row(3)
    kept = _row(2, returned_at=_BEGIN + 2 * _MINUTE)
    plain = _row(4, returned_at=_BEGIN + _MINUTE)

    ordered = _ordered([plain, kept, later_aside, fresh], set_aside=[kept.field, later_aside.field])

    assert ordered == [fresh, later_aside, plain, kept]


def test_fields_that_came_back_together_come_in_the_order_of_their_identifiers() -> None:
    # Two fields of one sequence share the instant it came back, the usual tie, and the file
    # gives them in no order, so the identifiers must decide.
    first = _row(1, returned_at=_BEGIN + _MINUTE)
    second = _row(2, sequence=first.sequence, returned_at=_BEGIN + _MINUTE)

    assert _ordered([second, first]) == [first, second]


@given(rows, st.randoms())
def test_the_fields_she_left_open_come_first_the_latest_change_before_the_others(
    held: list[HeldRow], shuffler: random.Random
) -> None:
    fields = [row.field for row in held]
    shuffler.shuffle(fields)
    opened, aside = fields[::3], fields[1::3]
    changes = {field: _BEGIN - place * _MINUTE for place, field in enumerate(opened)}

    ordered = [row.field for row in _ordered(held, set_aside=aside, left_open=changes)]

    assert ordered[: len(opened)] == opened
    assert sorted(ordered) == sorted(fields)


def test_a_field_she_left_open_comes_first_only_when_she_changed_it_after_the_repair() -> None:
    # The sequences of three fields came back from repair in minute 5. She changed one field before
    # that, one in the same instant and one after it.
    back = _BEGIN + 5 * _MINUTE
    fresh = _row(1)
    before, same, after = (_row(number, returned_at=back) for number in (2, 3, 4))
    changes = {after.field: back + _MINUTE, same.field: back, before.field: back - _MINUTE}

    ordered = _ordered([before, fresh, same, after], left_open=changes)

    assert ordered == [after, same, fresh, before]


# The place of a field in its batch.


@given(rows)
def test_the_place_of_a_field_never_depends_on_what_she_answered(held: list[HeldRow]) -> None:
    before = {row.field: position_of(held, row.field, _taken(held)) for row in held}
    answered = [replace(row, answered=True) for row in held]

    assert {
        row.field: position_of(answered, row.field, _taken(answered)) for row in answered
    } == before


@given(rows)
def test_the_places_are_one_to_the_total_without_a_gap(held: list[HeldRow]) -> None:
    places = sorted(position_of(held, row.field, _taken(held)).position for row in held)

    assert places == list(range(1, len(held) + 1))
    assert {position_of(held, row.field, _taken(held)).total for row in held} == {len(held)}


def test_the_batch_lists_escalated_fields_first_then_the_order_the_sequences_were_taken() -> None:
    late = _row(1)
    early = _row(2)
    escalated = _row(3, escalated=True)
    taken = {
        late.sequence: _BEGIN + dt.timedelta(minutes=2),
        early.sequence: _BEGIN + dt.timedelta(minutes=1),
        escalated.sequence: _BEGIN + dt.timedelta(minutes=3),
    }

    assert in_batch_order([late, early, escalated], taken) == [escalated, early, late]


@given(rows)
def test_the_next_neighbour_of_the_previous_neighbour_is_the_field_itself(
    held: list[HeldRow],
) -> None:
    ordered = in_batch_order(held, _taken(held))
    for row in ordered[1:]:
        before = neighbour(held, row.field, Direction.PREVIOUS, _taken(held))
        assert before is not None
        assert neighbour(held, before.field, Direction.NEXT, _taken(held)) == row


def test_the_first_field_has_no_previous_one_and_the_last_no_next_one() -> None:
    held = [_row(1), _row(2)]

    assert neighbour(held, held[0].field, Direction.PREVIOUS, _taken(held)) is None
    assert neighbour(held, held[1].field, Direction.NEXT, _taken(held)) is None


# What her answer locks.


def test_her_locked_answer_allows_a_comment_and_an_escalation_while_the_field_is_open() -> None:
    lock = answer_lock(locked=True, state=FieldState.OPEN, roles=frozenset({Role.EXPERT}))

    assert (lock.locked, lock.may_add_comment, lock.may_escalate) == (True, True, True)


def test_an_answer_that_is_not_locked_may_not_be_commented_on() -> None:
    lock = answer_lock(locked=False, state=FieldState.OPEN, roles=frozenset({Role.EXPERT}))

    assert (lock.locked, lock.may_add_comment) == (False, False)


def test_a_final_field_may_not_be_escalated() -> None:
    lock = answer_lock(locked=True, state=FieldState.FINAL, roles=frozenset({Role.EXPERT}))

    assert lock.may_escalate is False


def test_a_specialist_never_escalates() -> None:
    lock = answer_lock(locked=True, state=FieldState.OPEN, roles=frozenset({Role.SPECIALIST}))

    assert lock.may_escalate is False


# What an escalated field waits for.


def test_a_field_waits_for_the_person_named_while_she_holds_it() -> None:
    assert waits_for(held_by_holder=True, needs_another_expert=True) is WaitsFor.NAMED_PERSON


def test_a_field_that_needs_another_expert_waits_on_the_coordinators_list() -> None:
    assert waits_for(held_by_holder=False, needs_another_expert=True) is WaitsFor.COORDINATORS_LIST


def test_any_other_escalated_field_waits_for_the_next_review_batch() -> None:
    assert waits_for(held_by_holder=False, needs_another_expert=False) is WaitsFor.NEXT_REVIEW_BATCH


# The consistency rules of her answer (UC-16 E5).


def _counted(count: int | None, kind: AnswerKind = AnswerKind.VALUE) -> Answer:
    return Answer(kind=kind, value="x", rank=None, count=count, comment=None, tracks=())


def test_a_count_of_zero_is_an_error_that_blocks_the_save() -> None:
    found = broken_rules(_counted(0), part=_OBSERVATION, animals=1)

    assert [(rule.rule, rule.severity, rule.part) for rule in found] == [
        (COUNT_OF_ZERO, Severity.ERROR, _OBSERVATION)
    ]


def test_a_count_above_the_animals_of_the_sequence_is_a_warning() -> None:
    found = broken_rules(_counted(2), part=_OBSERVATION, animals=1)

    assert [rule.severity for rule in found] == [Severity.WARNING]


def test_a_count_up_to_the_animals_of_the_sequence_breaks_no_rule() -> None:
    assert not broken_rules(_counted(1), part=_OBSERVATION, animals=1)


def test_an_answer_that_is_no_value_or_gives_no_count_breaks_no_rule() -> None:
    assert not broken_rules(_counted(0, AnswerKind.UNKNOWN), part=_OBSERVATION, animals=1)
    assert not broken_rules(_counted(None), part=_OBSERVATION, animals=0)


# The data that the screen reads.


def test_the_mixes_list_the_one_with_the_fewest_experts_first() -> None:
    assert answer_mixes([Mix(2, 0), Mix(0, 3), Mix(1, 1)]) == (
        AnswerMix(experts_or_specialists=0, annotators=3),
        AnswerMix(experts_or_specialists=1, annotators=1),
        AnswerMix(experts_or_specialists=2, annotators=0),
    )


def test_the_standing_lists_each_option_and_the_people_who_agree_on_the_leader() -> None:
    judged = replace(
        _JUDGEMENT,
        options=(OptionVote("margay", Points(3_476_099), 2), OptionVote("ocelot", Points(1), 1)),
    )
    reading = FieldReading(
        judgement=judged, target=Points(2_944_439), votes={}, sensitive_animal=False
    )

    standing = rule_standing(reading)

    assert [(each.value, each.points) for each in standing.options] == [
        ("margay", 3_476_099),
        ("ocelot", 1),
    ]
    assert (standing.retirement_threshold, standing.agreeing_people) == (2_944_439, 2)


def test_a_field_nobody_voted_on_has_no_option_and_no_agreeing_people() -> None:
    reading = FieldReading(_JUDGEMENT, Points(2_944_439), {}, sensitive_animal=False)

    assert rule_standing(reading).options == ()
    assert rule_standing(reading).agreeing_people == 0


def test_a_time_limit_ends_on_the_date_of_the_instant_it_reaches() -> None:
    issued = dt.datetime(2030, 1, 7, 23, 0, tzinfo=dt.UTC)

    assert deadline_of(issued, dt.timedelta(days=5)) == dt.date(2030, 1, 12)
    assert deadline_of(issued, dt.timedelta(hours=26)) == dt.date(2030, 1, 9)
    assert deadline_of(issued, None) is None


# The answer as the screen shows it after she has answered (UC-16 main.4).


def _answer_row(role: Role | None) -> AnswerRow:
    return AnswerRow(
        answer=ObservationId(uuid.UUID(int=7)),
        author=PersonId(uuid.UUID(int=8)),
        role=role,
        kind=AnswerKind.VALUE,
        comment=None,
        flagged=False,
        not_blind=False,
        counted=True,
        number=None,
        values=("margay",),
    )


@pytest.mark.parametrize(
    ("role", "shown"),
    [
        (None, Role.ANNOTATOR),
        (Role.ANNOTATOR, Role.ANNOTATOR),
        (Role.EXPERT, Role.EXPERT),
        (Role.SPECIALIST, Role.SPECIALIST),
    ],
)
def test_an_answer_shows_the_role_it_kept_and_an_annotator_s_when_it_kept_none(
    role: Role | None, shown: Role
) -> None:
    view = answer_view(
        _answer_row(role), author="Greta", tracks=(), doubt_text=None, points=None, count=None
    )

    assert view.author_role is shown


@pytest.mark.parametrize(
    ("changes", "left"),
    [
        ({}, True),
        ({"in_repair": True}, True),
        ({"answered": True}, False),
        ({"flagged": True}, False),
        ({"shown": True}, False),
        ({"waiting": False}, False),
    ],
    ids=["waiting", "in repair", "answered", "flagged", "shown", "no longer waiting"],
)
def test_a_row_is_left_for_her_only_while_it_waits_and_she_has_not_dealt_with_it(
    changes: dict[str, bool], *, left: bool
) -> None:
    assert anything_left([_row(1, **changes)], is_only_expert=False) is left
