"""Tests of the groups of late acts, which every coordinator's computer makes alone.

Two computers may receive the same acts in another order, and their coordinators must see the same
groups (CE-7). The tests of the home (tests/unit/local_api/test_pending_work_membership.py) hold
which acts wait there. These tests hold what the list keeps beside them.
"""

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import NotCountedReason
from pacha.shared_kernel.identifiers import (
    BatchCode,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import UncountedAnswer
from pacha.synchronisation.domain import LateAct
from pacha.synchronisation.late_acts import late_act_groups
from tests.support.clock import START

# A few values of each kind, so that acts often share a group and a record often has two copies.
_RECORDS: Final = st.integers(0, 7).map(lambda number: RecordId(uuid.UUID(int=number)))
_PEOPLE: Final = st.sampled_from([PersonId(uuid.UUID(int=number)) for number in (101, 102)])
_INSTANTS: Final = st.integers(0, 5).map(lambda days: START + dt.timedelta(days=days))
_SEQUENCE: Final = SequenceId(uuid.UUID(int=201))
_FIELD: Final = ObservationFieldId(uuid.UUID(int=202))
_REFUSED: Final = st.lists(
    st.builds(
        LateAct,
        record=_RECORDS,
        author=_PEOPLE,
        record_type=st.just("Answer"),
        arrived_at=_INSTANTS,
        sequence=st.none(),
        field=st.none(),
    ),
    unique_by=lambda act: act.record,
)
_UNCOUNTED: Final = st.lists(
    st.builds(
        UncountedAnswer,
        answer=_RECORDS,
        author=_PEOPLE,
        sequence=st.just(_SEQUENCE),
        field=st.just(_FIELD),
        batch=st.sampled_from([None, BatchCode("EST26-0518-3c9e"), BatchCode("EST26-0601-b2d4")]),
        reason=st.none() | st.sampled_from(NotCountedReason),
        replaced_by=st.none() | _RECORDS,
        arrived_at=_INSTANTS,
    ),
    unique_by=lambda answer: answer.answer,
)
_REASSIGNED: Final = st.dictionaries(_RECORDS, _INSTANTS)
_REASSIGNMENT: Final = RecordId(uuid.UUID(int=2))


@given(refused=_REFUSED, uncounted=_UNCOUNTED, reassigned_at=_REASSIGNED)
def test_an_act_that_two_modules_keep_enters_one_group(
    refused: Sequence[LateAct],
    uncounted: Sequence[UncountedAnswer],
    reassigned_at: Mapping[RecordId, dt.datetime],
) -> None:
    groups = late_act_groups(refused, uncounted, reassigned_at)

    grouped = [act.record for group in groups for act in group.acts]
    assert len(grouped) == len(set(grouped))


@given(refused=_REFUSED, uncounted=_UNCOUNTED, reassigned_at=_REASSIGNED)
def test_the_groups_stand_in_arrival_order_whatever_order_the_acts_came_in(
    refused: Sequence[LateAct],
    uncounted: Sequence[UncountedAnswer],
    reassigned_at: Mapping[RecordId, dt.datetime],
) -> None:
    groups = late_act_groups(refused, uncounted, reassigned_at)

    # A record that both modules keep takes the arrival that Synchronisation knows.
    arrived = {answer.answer: answer.arrived_at for answer in uncounted}
    arrived |= {act.record: act.arrived_at for act in refused}
    for group in groups:
        instants = [arrived[act.record] for act in group.acts]
        assert instants == sorted(instants)
        assert group.since == instants[0]
    assert [group.since for group in groups] == sorted(group.since for group in groups)
    assert late_act_groups(refused[::-1], uncounted[::-1], reassigned_at) == groups


@pytest.mark.parametrize(("answer", "waits"), [(1, True), (3, False)], ids=["before", "after"])
def test_the_identifier_orders_an_answer_and_a_reassignment_that_arrived_together(
    answer: int, *, waits: bool
) -> None:
    late = _late_answer(answer)

    groups = late_act_groups([], [late], {_REASSIGNMENT: START})

    assert bool(groups) is waits


def test_a_refused_answer_that_came_after_her_replacement_joins_no_group() -> None:
    late = _late_answer(3)
    refused = LateAct(late.answer, late.author, "Answer", START)

    assert late_act_groups([refused], [late], {_REASSIGNMENT: START}) == []


def test_a_reassignment_whose_arrival_is_unknown_keeps_no_answer_out() -> None:
    late = _late_answer(3)

    groups = late_act_groups([], [late], {})

    assert [act.record for group in groups for act in group.acts] == [late.answer]


@pytest.mark.parametrize("known_to_annotation", [True, False])
def test_a_refused_act_that_a_coordinator_left_stands_in_a_group_of_its_own(
    *, known_to_annotation: bool
) -> None:
    left, waiting = (
        LateAct(RecordId(uuid.UUID(int=n)), PersonId(uuid.UUID(int=101)), "Answer", START)
        for n in (1, 2)
    )
    answers = [
        UncountedAnswer(
            answer=act.record,
            author=act.author,
            sequence=_SEQUENCE,
            field=_FIELD,
            batch=None,
            reason=None,
            replaced_by=None,
            arrived_at=START,
        )
        for act in (left, waiting)
        if known_to_annotation
    ]

    groups = late_act_groups([left, waiting], answers, {}, frozenset({left.record}))

    listed = {group.left: [act.record for act in group.acts] for group in groups}
    assert listed == {True: [left.record], False: [waiting.record]}


def test_an_act_that_arrives_after_a_group_was_left_forms_a_group_of_its_own() -> None:
    left, later = _late_answer(3), _late_answer(4)

    groups = late_act_groups([], [left, later], {}, {left.answer})

    assert [(group.left, [act.record for act in group.acts]) for group in groups] == [
        (True, [left.answer]),
        (False, [later.answer]),
    ]


def test_answers_that_a_coordinator_discarded_are_listed_as_left() -> None:
    discarded = _late_answer(3, NotCountedReason.DISCARDED_BY_A_COORDINATOR)

    groups = late_act_groups([], [discarded], {})

    assert [(group.reason, group.left) for group in groups] == [(discarded.reason, True)]


def test_an_answer_about_another_animal_never_joins_the_list() -> None:
    other_animal = _late_answer(3, NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES)

    assert late_act_groups([], [other_animal], {}) == []


def _late_answer(
    number: int, reason: NotCountedReason = NotCountedReason.ROLE_OR_ACCESS_ENDED
) -> UncountedAnswer:
    return UncountedAnswer(
        answer=RecordId(uuid.UUID(int=number)),
        author=PersonId(uuid.UUID(int=101)),
        sequence=_SEQUENCE,
        field=_FIELD,
        batch=None,
        reason=reason,
        replaced_by=_REASSIGNMENT,
        arrived_at=START,
    )
