"""The vote of a restricted field, which counts people and weighs no points (D-955).

The scenarios of UC-18 V5 ask one agreeing answer and join no individual. These tests cover the
fields that ask more, the answers that carry a doubt, the merges, and the waits that end.
"""

import dataclasses
import datetime as dt
import uuid
from collections import Counter
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.demand import Mix
from pacha.annotation.consensus.history import FieldHistory, Spell
from pacha.annotation.consensus.restricted import by_agreement
from pacha.annotation.consensus.rule import CountedAnswer
from pacha.annotation.merges import OptionMove
from pacha.shared_kernel.enumerations import AnswerKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.open_judgements import OPEN_JUDGEMENT

_LOW: Final = FieldValueId(uuid.UUID(int=101))
_MIDDLE: Final = FieldValueId(uuid.UUID(int=102))
_HIGH: Final = FieldValueId(uuid.UUID(int=103))
_START: Final = dt.datetime(2030, 1, 5, tzinfo=dt.UTC)


def _arrival(minute: int) -> ArrivalKey:
    return ArrivalKey(_START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=minute)))


def _answer(
    minute: int,
    value: FieldValueId = _MIDDLE,
    *,
    author: int | None = None,
    role: Role = Role.ANNOTATOR,
    flagged: bool = False,
) -> CountedAnswer:
    # Each answer comes from a person of its own unless the test names its author.
    return CountedAnswer(
        answer=ObservationId(uuid.UUID(int=minute)),
        author=PersonId(uuid.UUID(int=minute if author is None else author)),
        arrival=_arrival(minute),
        role=role,
        kind=AnswerKind.VALUE,
        values=frozenset({value}),
        number=None,
        flagged=flagged,
        made_at=_START + dt.timedelta(minutes=minute),
    )


@pytest.mark.parametrize(
    ("answers", "state", "still_needed"),
    [
        ([_answer(1)], FieldState.OPEN, 1),
        ([_answer(1), _answer(2)], FieldState.FINAL, 0),
        ([_answer(1), _answer(2, flagged=True)], FieldState.OPEN, 1),
    ],
    ids=["one of two", "two agree", "a doubt keeps it open"],
)
def test_a_field_that_asks_two_is_final_once_two_agree_without_a_doubt(
    answers: list[CountedAnswer], state: FieldState, still_needed: int
) -> None:
    judged = by_agreement(OPEN_JUDGEMENT, answers, asked=2)

    assert (judged.state, judged.answers_still_needed) == (state, still_needed)


def test_a_field_is_final_since_the_arrival_that_last_made_enough_people_agree() -> None:
    # Final at the second minute, tied at the fourth and Final again at the fifth.
    answers = [_answer(1), _answer(2), _answer(3, _HIGH), _answer(4, _HIGH), _answer(5, _HIGH)]

    judged = by_agreement(OPEN_JUDGEMENT, [*answers, _answer(6, _HIGH)], asked=2)

    assert judged.final_values == {_HIGH}
    assert judged.history.final_since == _arrival(5)


def test_a_merge_of_two_individuals_joins_the_people_who_named_either() -> None:
    merge = OptionMove(_arrival(3), absorbed=_HIGH, kept=_MIDDLE, standing=True)
    undone = OptionMove(_arrival(4), absorbed=_HIGH, kept=_MIDDLE, standing=False)
    answers = [_answer(1), _answer(2, _HIGH)]

    merged = by_agreement(OPEN_JUDGEMENT, answers, asked=2, moves=[merge])
    parted = by_agreement(OPEN_JUDGEMENT, answers, asked=2, moves=[merge, undone])

    assert merged.final_values == {_MIDDLE}
    assert merged.history.final_since == _arrival(3)
    assert parted.state is FieldState.OPEN


def test_a_field_that_people_make_final_keeps_no_wait_of_the_vote_by_points() -> None:
    wait = Spell(_arrival(1), holds=True)
    by_points = dataclasses.replace(
        OPEN_JUDGEMENT,
        needs_another_expert=True,
        more_annotators=2,
        more_experts=1,
        values_ahead=frozenset({_HIGH}),
        mixes=(Mix(0, 1),),
        history=FieldHistory(final_since=None, flag=wait, sensitive=wait, disagreement=wait),
    )

    judged = by_agreement(by_points, [_answer(1)], asked=1)

    ended = Spell(_arrival(1), holds=False)
    assert judged.history == FieldHistory(
        final_since=_arrival(1), flag=ended, sensitive=ended, disagreement=ended
    )
    assert (judged.needs_another_expert, judged.more_annotators, judged.more_experts) == (
        False,
        0,
        0,
    )
    assert (judged.values_ahead, judged.mixes) == (frozenset(), ())


@pytest.mark.parametrize(
    ("answers", "ahead", "annotators", "experts"),
    [
        ([_answer(1)], {_MIDDLE}, 2, 2),
        ([_answer(1), _answer(2, _HIGH)], set(), 2, 2),
        # An answer under a doubt gives no vote (D-292), so three people must still agree.
        ([_answer(1, flagged=True)], set(), 0, 3),
    ],
    ids=["one value leads", "a tie leads nowhere", "a doubt asks no annotator"],
)
def test_an_open_field_says_which_value_leads_and_whom_it_waits_for(
    answers: list[CountedAnswer], ahead: set[FieldValueId], annotators: int, experts: int
) -> None:
    judged = by_agreement(OPEN_JUDGEMENT, answers, asked=3)

    assert judged.values_ahead == ahead
    assert judged.more_annotators == annotators
    assert (judged.more_experts, judged.mixes) == (experts, (Mix(0, experts), Mix(experts, 0)))


@pytest.mark.parametrize(
    ("numbers", "ahead"),
    [((3, 3, 5), 3), ((3, 5), None)],
    ids=["one number leads", "a tie leads nowhere"],
)
def test_an_open_number_field_says_which_number_leads(
    numbers: tuple[int, ...], ahead: int | None
) -> None:
    answers = [
        dataclasses.replace(_answer(minute), values=frozenset(), number=float(number))
        for minute, number in enumerate(numbers, start=1)
    ]

    judged = by_agreement(OPEN_JUDGEMENT, answers, asked=4)

    assert (judged.number_ahead, judged.values_ahead) == (ahead, frozenset())


def test_a_doubt_ends_with_an_experts_answer_and_her_own_doubt_ends_nothing() -> None:
    doubt = _answer(1, flagged=True)
    greta = _answer(2, _HIGH, role=Role.EXPERT)
    ivo = _answer(3, _HIGH, role=Role.SPECIALIST)

    doubting = dataclasses.replace(greta, flagged=True)

    assert by_agreement(OPEN_JUDGEMENT, [doubt, greta], asked=1).final_values == {_HIGH}
    assert by_agreement(OPEN_JUDGEMENT, [doubt, ivo], asked=1).final_values == {_HIGH}
    assert by_agreement(OPEN_JUDGEMENT, [doubt, doubting], asked=1).state is FieldState.OPEN


def test_an_annotators_unknown_sends_the_field_to_an_expert_whose_unknown_makes_it_final() -> None:
    unknown = dataclasses.replace(_answer(1), kind=AnswerKind.UNKNOWN, values=frozenset())
    greta = dataclasses.replace(unknown, author=PersonId(uuid.UUID(int=2)), role=Role.EXPERT)

    alone = by_agreement(OPEN_JUDGEMENT, [_answer(3), unknown], asked=1)
    answered = by_agreement(OPEN_JUDGEMENT, [unknown, greta], asked=1)

    assert (alone.state, alone.more_annotators) == (FieldState.OPEN, 0)
    assert answered.final_kind is FinalKind.UNKNOWN


_EXPERTS: Final = frozenset({Role.EXPERT, Role.SPECIALIST})
# Six people and three values give ties, changed minds and late majorities within a few answers.
# The last two people are an expert and a specialist, whose answers end a doubt (D-246).
_ROLES: Final = {5: Role.EXPERT, 6: Role.SPECIALIST}
_HISTORIES: Final = st.lists(
    st.tuples(st.integers(1, 6), st.sampled_from([_LOW, _MIDDLE, _HIGH]), st.booleans()),
    min_size=1,
    max_size=12,
).map(
    lambda given_answers: [
        _answer(
            minute,
            value,
            author=author,
            role=_ROLES.get(author, Role.ANNOTATOR),
            flagged=flagged,
        )
        for minute, (author, value, flagged) in enumerate(given_answers, start=1)
    ]
)


@given(answers=_HISTORIES, asked=st.integers(1, 4))
def test_a_field_is_final_exactly_while_enough_people_and_the_most_hold_one_value(
    answers: list[CountedAnswer], asked: int
) -> None:
    newest = {each.author: each for each in answers}.values()
    held = Counter(each.values for each in newest if not each.flagged)
    most = max(held.values(), default=0)
    leaders = [values for values, people in held.items() if people == most]

    judged = by_agreement(OPEN_JUDGEMENT, answers, asked)

    doubted = any(each.flagged for each in newest)
    answered = any(each.role in _EXPERTS and not each.flagged for each in newest)
    agreed = most >= asked and len(leaders) == 1 and (answered or not doubted)
    assert (judged.state is FieldState.FINAL) == agreed
    assert judged.final_kind == (FinalKind.VALUE if agreed else None)
    assert judged.final_values == (leaders[0] if agreed else frozenset())


@given(answers=_HISTORIES, asked=st.integers(1, 4), data=st.data())
def test_every_computer_judges_a_restricted_field_alike(
    answers: list[CountedAnswer], asked: int, data: st.DataObject
) -> None:
    as_they_reached_her = data.draw(st.permutations(answers))

    assert by_agreement(OPEN_JUDGEMENT, as_they_reached_her, asked) == by_agreement(
        OPEN_JUDGEMENT, answers, asked
    )
