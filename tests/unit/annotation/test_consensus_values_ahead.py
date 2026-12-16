"""What the vote puts ahead on a field that is not Final, which the judgement carries (D-530).

At the second and third evidence levels, Final fields with the fields an expert answered and
every human answer, an export takes the answer that the consensus rule puts ahead on a field that
is not Final, and a tie stays out. Each test builds answers by hand and reads `values_ahead` or
`number_ahead`. Under the default rule an annotator adds 1.386294 points, an expert 3.476099, and
a field needs 2.944439 points with three people agreeing (D-691).
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    Points,
    Rule,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.subscriber import REBUILT
from pacha.shared_kernel.bus import EVERY_ROW
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
DEER: Final = FieldValueId(uuid.UUID(int=731))
GOAT: Final = FieldValueId(uuid.UUID(int=732))
WALK: Final = FieldValueId(uuid.UUID(int=741))
SNIFF: Final = FieldValueId(uuid.UUID(int=742))
RUN: Final = FieldValueId(uuid.UUID(int=743))
SPECIES: Final = FieldShape(FieldKind.SPECIES, several_values=False)
SENSITIVE: Final = dataclasses.replace(SPECIES, sensitive_values=frozenset({DEER}))
BEHAVIOUR: Final = FieldShape(
    FieldKind.LIST_OF_VALUES,
    several_values=True,
    values=tuple(ListedValue(value, START - dt.timedelta(days=1)) for value in (WALK, SNIFF, RUN)),
)
COUNT: Final = FieldShape(FieldKind.NUMBER, several_values=False)
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())


def test_an_open_species_field_carries_the_value_that_leads() -> None:
    # Deer 2.772588 against goat 1.386294: the deer leads, and two people are too few for Final.
    judged = judge([vote(DEER), vote(GOAT), vote(DEER)], SPECIES, RULE)

    assert (judged.state, judged.values_ahead) == (FieldState.OPEN, frozenset({DEER}))


def test_a_tie_carries_no_value_and_no_number() -> None:
    species = judge([vote(DEER), vote(GOAT)], SPECIES, RULE)
    count = judge([vote(number=2.0), vote(number=3.0)], COUNT, RULE)

    assert (species.state, species.values_ahead) == (FieldState.OPEN, frozenset())
    assert (count.state, count.number_ahead) == (FieldState.OPEN, None)


def test_an_open_count_carries_the_number_that_leads() -> None:
    judged = judge([vote(number=2.0), vote(number=3.0), vote(number=2.0)], COUNT, RULE)

    assert (judged.state, judged.number_ahead, judged.values_ahead) == (
        FieldState.OPEN,
        2.0,
        frozenset(),
    )


def test_a_field_that_becomes_final_carries_its_final_values_and_nothing_ahead() -> None:
    open_field = judge([vote(DEER), vote(DEER)], SPECIES, RULE)
    final = judge([vote(DEER), vote(DEER), vote(DEER)], SPECIES, RULE)

    assert open_field.values_ahead == frozenset({DEER})
    assert (final.state, final.final_values, final.values_ahead) == (
        FieldState.FINAL,
        frozenset({DEER}),
        frozenset(),
    )


def test_a_field_that_an_experts_answer_reopens_carries_its_leader_ahead() -> None:
    # D-184: her goat lowers the deer's lead to 0.682783, under the target, yet the deer leads.
    answers = [vote(DEER), vote(DEER), vote(DEER), vote(GOAT, role=Role.EXPERT)]

    judged = judge(answers, SPECIES, RULE)

    assert (judged.state, judged.final_values, judged.values_ahead) == (
        FieldState.OPEN,
        frozenset(),
        frozenset({DEER}),
    )


def test_a_list_field_carries_each_value_whose_present_leads_and_leaves_a_tied_value_out() -> None:
    # D-688: walk, the list's first value, stands at one present against one absent, and sniff
    # and run at two against none. The tie leaves out walk alone.
    answers = [vote(WALK, SNIFF, RUN), vote(SNIFF, RUN)]

    judged = judge(answers, BEHAVIOUR, RULE)

    assert (judged.state, judged.values_ahead) == (FieldState.OPEN, frozenset({SNIFF, RUN}))


def test_a_leading_not_visible_or_unknown_carries_no_value() -> None:
    not_visible = [vote(kind=AnswerKind.NOT_VISIBLE), vote(kind=AnswerKind.NOT_VISIBLE)]
    # D-748: an expert's unknown is a vote, and one expert is too few for Final.
    unknown = [vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT), vote(DEER)]

    hidden = judge([*not_visible, vote(DEER)], SPECIES, RULE)
    behaviour = judge([*not_visible, vote(WALK)], BEHAVIOUR, RULE)
    undecided = judge(unknown, SPECIES, RULE)

    assert [hidden.values_ahead, behaviour.values_ahead, undecided.values_ahead] == [
        frozenset(),
        frozenset(),
        frozenset(),
    ]
    assert {hidden.state, behaviour.state, undecided.state} == {FieldState.OPEN}


def test_values_that_lead_a_not_visible_carry_their_values_and_their_number() -> None:
    # The kinds vote first: «value» leads not visible by 1.386294, then each value votes.
    hidden = vote(kind=AnswerKind.NOT_VISIBLE)

    behaviour = judge([vote(WALK), vote(WALK, SNIFF), hidden], BEHAVIOUR, RULE)
    count = judge([vote(number=2.0), vote(number=2.0), hidden], COUNT, RULE)

    assert (behaviour.state, behaviour.values_ahead) == (FieldState.OPEN, frozenset({WALK}))
    assert (count.state, count.number_ahead) == (FieldState.OPEN, 2.0)


def test_a_tie_between_values_and_not_visible_leaves_the_whole_field_out() -> None:
    # An expert worth three annotators ties three walks with her not visible. «Value» leads the
    # kinds' vote on people alone, by no point, so the vote cannot tell whether the behaviour shows.
    rule = dataclasses.replace(RULE, expert=Points(3 * RULE.annotator))
    answers = [vote(WALK), vote(WALK), vote(WALK)]

    judged = judge([*answers, vote(kind=AnswerKind.NOT_VISIBLE, role=Role.EXPERT)], BEHAVIOUR, rule)

    assert (judged.state, judged.lead, judged.values_ahead) == (FieldState.OPEN, 0, frozenset())


def test_a_field_that_a_flag_holds_still_carries_its_leader() -> None:
    # Three deer meet the rule, yet the flag holds the field for an expert (D-246). The flagged
    # answer gives no vote (D-292), and the three deer still lead the vote.
    agreeing = [vote(DEER), vote(DEER), vote(DEER)]

    judged = judge([*agreeing, vote(DEER, flagged=True)], SPECIES, RULE)

    assert (judged.state, judged.values_ahead) == (FieldState.OPEN, frozenset({DEER}))


def test_a_field_that_stands_final_after_its_lead_falls_carries_nothing_ahead() -> None:
    # With no expert on hand, the rule waives the experts of a sensitive species and of a flag,
    # and asks the stricter lead of 4.184591 (D-273). Four agreeing annotators reach 5.545176 and
    # make each field Final; one more answer lowers the lead to 4.158882. Each field stays Final
    # under the waiver, with the values of that arrival and nothing ahead (D-947).
    deer = [vote(DEER, on_hand=NOBODY) for _ in range(4)]
    twos = [vote(number=2.0, on_hand=NOBODY) for _ in range(4)]
    flag = vote(number=2.0, flagged=True, on_hand=NOBODY)

    species = judge([*deer, vote(GOAT, on_hand=NOBODY)], SENSITIVE, RULE)
    count = judge([flag, *twos, vote(number=3.0, on_hand=NOBODY)], COUNT, RULE)

    assert (species.state, species.final_under_waiver, species.lead) == (
        FieldState.FINAL,
        True,
        Points(4_158_882),
    )
    assert (species.final_values, species.values_ahead, species.number_ahead) == (
        frozenset({DEER}),
        frozenset(),
        None,
    )
    assert (count.state, count.final_under_waiver, count.final_number, count.number_ahead) == (
        FieldState.FINAL,
        True,
        2.0,
        None,
    )


def test_a_replay_clears_the_values_ahead_before_it_judges_each_field_again() -> None:
    # Only the judge writes the rows, so a replay may clear them all (C52 of D-1079).
    assert REBUILT["field_of_a_sequence_values_ahead"] is EVERY_ROW


# A field holds values ahead or final values, never both, in every state and under every case of
# the rule that the strategy draws: flags, not visible, experts' unknown and the waiver of an
# absent expert. An export therefore reads one list per field. A field that stays Final under the
# waiver after its lead falls needs answers that the strategy seldom draws, so a test above
# names it.

_ROLES: Final = st.sampled_from([Role.ANNOTATOR, Role.EXPERT])
_KINDS: Final = st.sampled_from([AnswerKind.VALUE, AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])


@st.composite
def _answer(draw: st.DrawFn, shape: FieldShape, on_hand: ExpertsOnHand | None) -> CountedAnswer:
    kind = draw(_KINDS)
    values: frozenset[FieldValueId] = frozenset()
    number = None
    if kind is AnswerKind.VALUE and shape.kind is FieldKind.NUMBER:
        number = draw(st.sampled_from([1.0, 2.0, 3.0]))
    elif kind is AnswerKind.VALUE:
        chosen = [WALK, SNIFF, RUN] if shape.several_values else [DEER, GOAT]
        maximum = len(chosen) if shape.several_values else 1
        values = frozenset(draw(st.sets(st.sampled_from(chosen), min_size=1, max_size=maximum)))
    return vote(
        *values,
        role=draw(_ROLES),
        kind=kind,
        number=number,
        flagged=draw(st.booleans()),
        on_hand=on_hand,
    )


@st.composite
def _fields(draw: st.DrawFn) -> tuple[FieldShape, list[CountedAnswer]]:
    shape = draw(st.sampled_from([SPECIES, SENSITIVE, BEHAVIOUR, COUNT]))
    on_hand = draw(st.sampled_from([None, NOBODY]))
    return shape, draw(st.lists(_answer(shape, on_hand), max_size=7))


@given(field=_fields())
def test_a_field_holds_values_ahead_or_final_values_never_both(
    field: tuple[FieldShape, list[CountedAnswer]],
) -> None:
    shape, answers = field

    judged = judge(answers, shape, RULE)

    if judged.state is FieldState.FINAL:
        assert (judged.values_ahead, judged.number_ahead) == (frozenset(), None)
    else:
        assert (judged.final_values, judged.final_number) == (frozenset(), None)
    assert shape.several_values or len(judged.values_ahead) <= 1
