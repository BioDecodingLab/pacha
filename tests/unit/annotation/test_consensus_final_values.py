"""The values that a Final field took, which the judgement carries for the read model (A84).

Each test builds answers by hand and reads `final_values`, so the readers of a Final field find
its values without running the rule again (D-1046). Under the default rule an annotator adds
1.386294 points, an expert 3.476099, and a field needs 2.944439 points with three people
agreeing (D-691).
"""

import datetime as dt
import uuid
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.detector import Detector, DetectorFinding
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, ListedValue, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
DEER: Final = FieldValueId(uuid.UUID(int=701))
GOAT: Final = FieldValueId(uuid.UUID(int=702))
WALK: Final = FieldValueId(uuid.UUID(int=711))
SNIFF: Final = FieldValueId(uuid.UUID(int=712))
RUN: Final = FieldValueId(uuid.UUID(int=713))
BLANK: Final = FieldValueId(uuid.UUID(int=721))
ANIMAL: Final = FieldValueId(uuid.UUID(int=722))
SPECIES: Final = FieldShape(FieldKind.SPECIES, several_values=False)
SENSITIVE: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({DEER})
)
BEHAVIOUR: Final = FieldShape(
    FieldKind.LIST_OF_VALUES,
    several_values=True,
    values=tuple(ListedValue(value, START - dt.timedelta(days=1)) for value in (WALK, SNIFF, RUN)),
)
TYPE: Final = FieldShape(
    FieldKind.LIST_OF_VALUES, several_values=False, blank_value=BLANK, animal_value=ANIMAL
)
COUNT: Final = FieldShape(FieldKind.NUMBER, several_values=False)
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())


def _three(*values: FieldValueId) -> list[CountedAnswer]:
    return [vote(*values) for _ in range(3)]


def test_a_species_field_final_with_one_value_keeps_that_value() -> None:
    judged = judge(_three(DEER), SPECIES, RULE)

    assert (judged.state, judged.final_kind, judged.final_values) == (
        FieldState.FINAL,
        FinalKind.VALUE,
        frozenset({DEER}),
    )


def test_a_species_field_keeps_the_leading_value_when_another_answer_arrived_first() -> None:
    # The goat arrives first and stays current; four deer lead it by 4.158882 points, over the
    # target, so the field becomes Final on the deer alone.
    judged = judge([vote(GOAT), *(vote(DEER) for _ in range(4))], SPECIES, RULE)

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({DEER}))


def test_a_field_that_takes_several_values_keeps_each_value_its_vote_found_present() -> None:
    # D-688: «run» stands at one present against four absent, so the field is Final without it.
    answers = [*(vote(WALK, SNIFF) for _ in range(4)), vote(WALK, SNIFF, RUN)]

    judged = judge(answers, BEHAVIOUR, RULE)

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({WALK, SNIFF}))


def test_a_count_keeps_its_number_and_no_value() -> None:
    judged = judge([vote(number=2.0) for _ in range(3)], COUNT, RULE)

    assert (judged.state, judged.final_number, judged.final_values) == (
        FieldState.FINAL,
        2.0,
        frozenset(),
    )


def test_a_final_field_that_an_experts_answer_reopens_loses_its_values() -> None:
    # D-184: her goat lowers the deer's lead to 0.682783, under the target.
    final = judge(_three(DEER), SPECIES, RULE)

    reopened = judge([*_three(DEER), vote(GOAT, role=Role.EXPERT)], SPECIES, RULE)

    assert final.final_values == frozenset({DEER})
    assert (reopened.state, reopened.final_values) == (FieldState.OPEN, frozenset())


def test_a_field_that_never_became_final_keeps_no_value() -> None:
    open_field = judge([vote(DEER), vote(DEER)], SPECIES, RULE)
    unannotated = judge([], SPECIES, RULE)

    assert (open_field.state, open_field.final_values) == (FieldState.OPEN, frozenset())
    assert (unannotated.state, unannotated.final_values) == (FieldState.UNANNOTATED, frozenset())


def test_a_field_final_as_not_visible_keeps_no_value() -> None:
    answers = [vote(kind=AnswerKind.NOT_VISIBLE) for _ in range(3)]

    one_value = judge(answers, SPECIES, RULE)
    several = judge(answers, BEHAVIOUR, RULE)

    assert (one_value.final_kind, one_value.final_values) == (FinalKind.NOT_VISIBLE, frozenset())
    assert (several.final_kind, several.final_values) == (FinalKind.NOT_VISIBLE, frozenset())


def test_a_field_final_as_unknown_keeps_no_value() -> None:
    # D-748: two experts' unknown make the field Final as unknown.
    answers = [vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT) for _ in range(2)]

    judged = judge(answers, SPECIES, RULE)

    assert (judged.final_kind, judged.final_values) == (FinalKind.UNKNOWN, frozenset())


def test_values_beside_a_minority_of_not_visible_keep_only_the_values_found_present() -> None:
    # The kinds vote first, then each value; «sniff» stands at one present against four absent.
    answers = [*(vote(WALK) for _ in range(4)), vote(WALK, SNIFF)]

    judged = judge([*answers, vote(kind=AnswerKind.NOT_VISIBLE)], BEHAVIOUR, RULE)

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({WALK}))


def test_a_disputed_blank_that_stays_final_keeps_the_blank() -> None:
    # D-247: four blanks and the detector's «nothing found» made the field Final before the
    # animal answer arrived, so it stays Final as blank.
    blanks = [vote(BLANK) for _ in range(4)]

    judged = judge(
        [*blanks, vote(ANIMAL)], TYPE, RULE, detector=Detector(DetectorFinding.NOTHING_FOUND)
    )

    assert (judged.state, judged.disputed_blank, judged.final_values) == (
        FieldState.FINAL,
        True,
        frozenset({BLANK}),
    )


def test_a_field_final_under_the_waiver_keeps_the_values_it_became_final_with() -> None:
    # D-947: a later goat lowers the lead under the strict target, yet the field stays Final
    # under the waiver with the deer it reached.
    under_waiver = [vote(DEER, on_hand=NOBODY) for _ in range(4)]

    judged = judge([*under_waiver, vote(GOAT, on_hand=NOBODY)], SENSITIVE, RULE)

    assert (judged.state, judged.final_under_waiver, judged.final_values) == (
        FieldState.FINAL,
        True,
        frozenset({DEER}),
    )


# The order in which the answers arrive never changes the values kept (D-694, D-1091), and a
# field of one value keeps at most one. The check draws both ways of voting: each value on its own
# for the behaviour, and one option per answer for the species, which the export reads.

type Choices = list[tuple[set[FieldValueId], Role]]


def _choices(values: st.SearchStrategy[set[FieldValueId]]) -> st.SearchStrategy[Choices]:
    return st.lists(
        st.tuples(values, st.sampled_from([Role.ANNOTATOR, Role.EXPERT])), min_size=1, max_size=8
    )


_FIELDS: Final = st.one_of(
    st.tuples(
        st.just(BEHAVIOUR), _choices(st.sets(st.sampled_from([WALK, SNIFF, RUN]), min_size=1))
    ),
    st.tuples(st.just(SPECIES), _choices(st.sampled_from([DEER, GOAT]).map(lambda value: {value}))),
)


def _arriving(choices: Choices, minutes: list[int]) -> list[CountedAnswer]:
    # Each person answers once, so only the arrival order differs between two lists.
    return [
        vote(*values, role=role, author=person, minute=minute)
        for person, ((values, role), minute) in enumerate(zip(choices, minutes, strict=True), 1)
    ]


@given(field=_FIELDS, data=st.data())
def test_the_order_in_which_answers_arrive_never_changes_the_values_kept(
    field: tuple[FieldShape, Choices], data: st.DataObject
) -> None:
    shape, choices = field
    in_order = list(range(len(choices)))
    shuffled = data.draw(st.permutations(in_order))

    first = judge(_arriving(choices, in_order), shape, RULE)
    second = judge(_arriving(choices, shuffled), shape, RULE)

    assert first.final_values == second.final_values
    assert first.final_values <= frozenset[FieldValueId]().union(*(v for v, _ in choices))
    assert shape.several_values or len(first.final_values) <= 1
