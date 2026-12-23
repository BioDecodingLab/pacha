"""How many more people each field takes if every next answer agrees (UC-07, D-541, D-545).

Each test builds answers by hand and reads the two counts of the judgement: the annotators that
an annotation batch takes and the experts that a review batch takes. Under the default rule an
annotator adds 1.386294 points and an expert 3.476099, and a field needs 2.944439 points with
three people agreeing, an expert counting as two (D-691). A blank answer adds 0.693147 for an
annotator, and the detector's «nothing found» adds 1.39 (D-692, D-1008).
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.annotation.consensus.demand import Demand, ExpertsDemand
from pacha.annotation.consensus.detector import Detector, DetectorFinding
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import FieldJudgement, judge
from pacha.annotation.consensus.rule import (
    PEOPLE_OF_AN_EXPERT,
    CountedAnswer,
    FieldShape,
    ListedValue,
    Points,
    Rule,
    Standing,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
DEER: Final = FieldValueId(uuid.UUID(int=711))
JAGUAR: Final = FieldValueId(uuid.UUID(int=712))
EMPTY: Final = FieldValueId(uuid.UUID(int=721))
SOME_ANIMAL: Final = FieldValueId(uuid.UUID(int=722))
FEEDS: Final = FieldValueId(uuid.UUID(int=731))
RESTS: Final = FieldValueId(uuid.UUID(int=732))
SPECIES_FIELD: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({JAGUAR})
)
TYPE_FIELD: Final = FieldShape(
    FieldKind.LIST_OF_VALUES, several_values=False, blank_value=EMPTY, animal_value=SOME_ANIMAL
)
COUNT_FIELD: Final = FieldShape(FieldKind.NUMBER, several_values=False)
BEHAVIOUR_FIELD: Final = FieldShape(
    FieldKind.LIST_OF_VALUES,
    several_values=True,
    values=tuple(ListedValue(value, START - dt.timedelta(days=2)) for value in (FEEDS, RESTS)),
)
NOTHING_FOUND: Final = Detector(DetectorFinding.NOTHING_FOUND)
NO_EXPERT_OR_SPECIALIST: Final = ExpertsOnHand(frozenset(), frozenset())
SPECIALIST_ONLY: Final = ExpertsOnHand(frozenset(), frozenset({PersonId(uuid.UUID(int=741))}))


def _people(judged: FieldJudgement) -> tuple[int, int]:
    return judged.more_annotators, judged.more_experts


def _agreeing(count: int, value: FieldValueId, role: Role = Role.ANNOTATOR) -> list[CountedAnswer]:
    return [vote(value, role=role) for _ in range(count)]


# A field with no answer counts as an ordinary species (UC-07 step 2).


@pytest.mark.parametrize(
    ("shape", "detector"),
    [
        (SPECIES_FIELD, Detector()),
        (TYPE_FIELD, Detector()),
        (TYPE_FIELD, NOTHING_FOUND),
        (COUNT_FIELD, Detector()),
    ],
    ids=["species", "observation type", "observation type the detector found empty", "count"],
)
def test_a_field_with_no_answer_takes_the_people_of_an_ordinary_species(
    shape: FieldShape, detector: Detector
) -> None:
    judged = judge([], shape, RULE, detector=detector)

    assert _people(judged) == (3, 2)


# The figures of UC-07 step 3 under the rule's defaults.


@pytest.mark.parametrize(("answered", "more"), [(1, 2), (2, 1), (3, 0)])
def test_an_ordinary_species_takes_three_annotators_in_all(answered: int, more: int) -> None:
    judged = judge(_agreeing(answered, DEER), SPECIES_FIELD, RULE)

    assert judged.more_annotators == more


@pytest.mark.parametrize(("answered", "more"), [(1, 3), (2, 2), (3, 1), (4, 0)])
def test_a_blank_takes_four_annotators_in_all_beside_the_detectors_nothing_found(
    answered: int, more: int
) -> None:
    judged = judge(_agreeing(answered, EMPTY), TYPE_FIELD, RULE, detector=NOTHING_FOUND)

    assert judged.more_annotators == more


def test_without_the_detectors_vote_four_blanks_take_a_fifth_annotator() -> None:
    # Four blanks lead by 2.772588 points, short of the 2.944439 that the target asks (D-692).
    judged = judge(_agreeing(4, EMPTY), TYPE_FIELD, RULE)

    assert judged.more_annotators == 1


def test_the_sensitive_target_alone_takes_four_annotators() -> None:
    # A sensitive species' count, sex or life stage needs 4.184591 points and no expert, and
    # three annotators reach only 4.158882 (D-727, D-963).
    demand = Demand(RULE.sensitive.target, RULE.minimum_people, RULE.annotator, RULE.expert)

    assert demand.annotators_for(Standing("", Points(0), 0)) == 4


@pytest.mark.parametrize(("answered", "people"), [(1, (1, 2)), (2, (0, 1)), (3, (0, 1))])
def test_a_sensitive_species_takes_two_annotators_then_goes_to_the_experts(
    answered: int, people: tuple[int, int]
) -> None:
    # Two annotators agree, and one agreeing expert beside them makes the field Final (D-944).
    judged = judge(_agreeing(answered, JAGUAR), SPECIES_FIELD, RULE)

    assert _people(judged) == people


@pytest.mark.parametrize("each", [2, 3])
def test_a_sensitive_species_that_annotators_dispute_goes_to_the_experts_and_takes_two(
    each: int,
) -> None:
    # As many annotators as the rule asks beside one expert agree on the leader, so the field
    # goes to the experts whatever its lead (D-944). One expert's 3.476099 points fall short of
    # the sensitive target of 4.184591 over a lead of 0, so it takes two (UC-07 V3).
    judged = judge([*_agreeing(each, JAGUAR), *_agreeing(each, DEER)], SPECIES_FIELD, RULE)

    assert _people(judged) == (0, 2)


@pytest.mark.parametrize(
    ("opposing", "people"),
    [(0, (2, 1)), (2, (3, 2))],
    ids=["the rule asks two annotators beside her", "her lead asks three annotators"],
)
def test_beside_one_agreeing_expert_a_sensitive_species_takes_the_annotators_it_lacks(
    opposing: int, people: tuple[int, int]
) -> None:
    # Annotators may make the field Final beside one agreeing expert (D-741, UC-16 main). With no
    # other answer, her «jaguar» takes the two annotators that the strict rule asks beside her, or
    # a second expert. Against two annotators' «deer» she leads by 0.703511 points: two more
    # annotators bring the lead to 3.476099 and one more expert to 4.179610, both short of the
    # sensitive target of 4.184591.
    answers = [*_agreeing(opposing, DEER), vote(JAGUAR, role=Role.EXPERT)]

    judged = judge(answers, SPECIES_FIELD, RULE)

    assert _people(judged) == people


def test_with_no_expert_or_specialist_a_sensitive_species_takes_four_annotators_in_all() -> None:
    # The waiver leaves the sensitive target alone (D-273).
    judged = judge([vote(JAGUAR, on_hand=NO_EXPERT_OR_SPECIALIST)], SPECIES_FIELD, RULE)

    assert judged.more_annotators == 3


def test_the_experts_of_a_waived_sensitive_species_read_its_strict_demand() -> None:
    # The first expert's answer carries her grant, which ends the waiver (D-947). The strict
    # rule then asks two experts, since one expert needs two agreeing annotators beside her and
    # only one agrees (D-741).
    judged = judge([vote(JAGUAR, on_hand=NO_EXPERT_OR_SPECIALIST)], SPECIES_FIELD, RULE)

    assert judged.more_experts == 2


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
@pytest.mark.parametrize(("experts", "more"), [(1, 1), (2, 0)])
def test_each_agreeing_expert_lowers_the_annotators_an_ordinary_species_takes(
    role: Role, experts: int, more: int
) -> None:
    judged = judge(_agreeing(experts, DEER, role), SPECIES_FIELD, RULE)

    assert judged.more_annotators == more


@pytest.mark.parametrize(("annotators", "more"), [(1, 1), (2, 1), (3, 0)])
def test_a_review_batch_takes_the_experts_that_would_make_the_field_final(
    annotators: int, more: int
) -> None:
    judged = judge(_agreeing(annotators, DEER), SPECIES_FIELD, RULE)

    assert judged.more_experts == more


def test_a_field_of_several_values_takes_what_its_neediest_value_takes() -> None:
    # «Feeds» has three people present and is met; «rests» leads by one annotator only.
    answers = [vote(FEEDS, RESTS), vote(FEEDS, RESTS), vote(FEEDS)]

    judged = judge(answers, BEHAVIOUR_FIELD, RULE)

    assert judged.more_annotators == 2


@pytest.mark.parametrize("first", [FEEDS, RESTS])
def test_a_field_of_several_values_takes_the_experts_of_its_neediest_value(
    first: FieldValueId,
) -> None:
    # With five people to agree, the value that three name takes one expert, and the value
    # that two leave out takes two, since only two people agree on its absence.
    second = RESTS if first == FEEDS else FEEDS
    five = Rule.of(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=5))
    answers = [vote(first, second), vote(first), vote(first)]

    judged = judge(answers, BEHAVIOUR_FIELD, five)

    assert judged.more_experts == 2


@pytest.mark.parametrize(("reliability", "more"), [(0.80, 3), (0.95, 1)])
def test_the_counts_read_the_role_weights_of_the_rule_in_force(
    reliability: float, more: int
) -> None:
    # An annotator at 0.95 adds the whole target, 2.944439 points, so one suffices where the
    # minimum of agreeing people is one (UC-37).
    values = dataclasses.replace(
        DEFAULT_RULE, annotator_starting_reliability=reliability, minimum_agreeing_people=1
    )

    judged = judge([], SPECIES_FIELD, Rule.of(values))

    assert judged.more_annotators == more


# A field that waits for an expert's answer takes no more annotators (D-246), unless the rule
# waives that expert (D-273).


def test_a_flagged_field_takes_no_annotator_and_the_expert_who_ends_the_hold() -> None:
    judged = judge([vote(DEER, flagged=True), *_agreeing(2, DEER)], SPECIES_FIELD, RULE)

    assert _people(judged) == (0, 1)


def test_agreeing_annotators_beside_a_flag_still_take_the_expert_who_ends_the_hold() -> None:
    # The three unflagged annotators meet the rule, yet the flag holds the field for her.
    judged = judge([*_agreeing(3, DEER), vote(DEER, flagged=True)], SPECIES_FIELD, RULE)

    assert _people(judged) == (0, 1)


@pytest.mark.parametrize(
    ("values", "kind", "flagged"),
    [((DEER,), AnswerKind.VALUE, True), ((), AnswerKind.UNKNOWN, False)],
    ids=["a flagged deer", "an annotator's unknown"],
)
def test_a_flag_whose_expert_is_waived_takes_annotators_toward_the_stricter_lead(
    values: tuple[FieldValueId, ...], kind: AnswerKind, *, flagged: bool
) -> None:
    # With no expert on hand the rule waives the flag's expert, so the flag holds nothing and the
    # stricter lead of 4.184591 alone makes the field Final (D-273). The doubtful answer gives no
    # vote, so four annotators reach 5.545176 where three reach 4.158882 (D-292, D-564). An
    # expert's answer ends the flag, and the three agreeing people that the rule then asks take
    # two experts, each counting as two (D-246, D-691).
    doubt = vote(*values, kind=kind, flagged=flagged, on_hand=NO_EXPERT_OR_SPECIALIST)

    judged = judge([doubt], SPECIES_FIELD, RULE)

    assert _people(judged) == (4, 2)


def test_the_experts_of_a_waived_flag_read_the_target_that_their_answer_restores() -> None:
    # With no expert on hand the flag is waived, and the blank needs 4.184591 points (D-273).
    # A specialist's answer ends the flag and its stricter lead, so two specialists' blanks of
    # 1.738049 each, beside the annotator's 0.693147, reach the general 2.944439.
    answers = [
        vote(EMPTY, flagged=True, on_hand=SPECIALIST_ONLY),
        vote(EMPTY, on_hand=SPECIALIST_ONLY),
    ]

    judged = judge(answers, TYPE_FIELD, RULE)

    assert judged.more_experts == 2


def test_an_annotators_unknown_takes_no_annotator_and_two_experts() -> None:
    judged = judge([vote(kind=AnswerKind.UNKNOWN)], SPECIES_FIELD, RULE)

    assert _people(judged) == (0, 2)


def test_an_experts_unknown_takes_no_annotator_and_one_more_expert() -> None:
    judged = judge([vote(role=Role.EXPERT, kind=AnswerKind.UNKNOWN)], SPECIES_FIELD, RULE)

    assert _people(judged) == (0, 1)


def test_a_disputed_blank_takes_no_annotator_and_the_experts_of_its_blank() -> None:
    # Three blanks lead the animal by 0.693147 points; an expert's blank adds 1.738049, so two
    # experts reach the target, and the first of them ends the hold (D-277, D-978).
    judged = judge([*_agreeing(3, EMPTY), vote(SOME_ANIMAL)], TYPE_FIELD, RULE)

    assert _people(judged) == (0, 2)


def test_a_blank_final_before_its_dispute_takes_nobody() -> None:
    # The blank stays Final, disputed, until an expert answers it (D-247).
    answers = [*_agreeing(4, EMPTY), vote(SOME_ANIMAL)]

    judged = judge(answers, TYPE_FIELD, RULE, detector=NOTHING_FOUND)

    assert (judged.state, judged.disputed_blank, *_people(judged)) == (FieldState.FINAL, True, 0, 0)


# Properties that hold for any answers and any standing.

_SHAPES = st.sampled_from([SPECIES_FIELD, TYPE_FIELD, COUNT_FIELD, BEHAVIOUR_FIELD])
_GIVEN = st.lists(
    st.builds(
        vote,
        st.sampled_from([DEER, JAGUAR, EMPTY, SOME_ANIMAL, FEEDS, RESTS]),
        role=st.sampled_from(list(Role)),
        author=st.integers(min_value=1, max_value=4),
        kind=st.sampled_from(list(AnswerKind)),
        number=st.sampled_from([None, 3.0, 4.0]),
        flagged=st.booleans(),
        on_hand=st.sampled_from([None, NO_EXPERT_OR_SPECIALIST]),
    ),
    max_size=9,
)
_DETECTORS = st.builds(Detector, st.sampled_from(list(DetectorFinding)))


@given(answers=_GIVEN, shape=_SHAPES, detector=_DETECTORS)
def test_neither_count_falls_below_zero(
    answers: list[CountedAnswer], shape: FieldShape, detector: Detector
) -> None:
    judged = judge(answers, shape, RULE, detector=detector)

    assert min(_people(judged)) >= 0


@given(answers=_GIVEN, shape=_SHAPES, detector=_DETECTORS)
def test_a_final_field_takes_nobody(
    answers: list[CountedAnswer], shape: FieldShape, detector: Detector
) -> None:
    judged = judge(answers, shape, RULE, detector=detector)

    assert judged.state is not FieldState.FINAL or _people(judged) == (0, 0)


@given(answers=_GIVEN, shape=_SHAPES, detector=_DETECTORS)
def test_a_field_that_is_not_final_takes_at_least_one_expert(
    answers: list[CountedAnswer], shape: FieldShape, detector: Detector
) -> None:
    # Answers that already agree change nothing, so a field that is not Final needs one more.
    judged = judge(answers, shape, RULE, detector=detector)

    assert judged.state is FieldState.FINAL or judged.more_experts >= 1


_STANDINGS = st.builds(
    lambda lead, annotators, experts: Standing(
        "deer", Points(lead), annotators + PEOPLE_OF_AN_EXPERT * experts, experts
    ),
    st.integers(min_value=-6_000_000, max_value=12_000_000),
    st.integers(min_value=0, max_value=6),
    st.integers(min_value=0, max_value=3),
)
_DEMANDS = st.builds(
    Demand,
    st.sampled_from([RULE.target, RULE.sensitive.target]),
    st.integers(min_value=1, max_value=6),
    st.sampled_from([RULE.annotator, RULE.blank.annotator]),
    st.sampled_from([RULE.expert, RULE.blank.expert]),
    st.none()
    | st.builds(
        ExpertsDemand, st.integers(min_value=1, max_value=3), st.integers(min_value=1, max_value=5)
    ),
)


def _joined(standing: Standing, demand: Demand, *, annotators: int, experts: int) -> Standing:
    # The further answers agree with the leader, each at its role's points (UC-07 step 4).
    added = annotators * demand.per_annotator + experts * demand.per_expert
    return Standing(
        standing.option,
        Points(standing.lead + added),
        standing.people + annotators + PEOPLE_OF_AN_EXPERT * experts,
        standing.experts + experts,
    )


@given(standing=_STANDINGS, demand=_DEMANDS)
@example(
    standing=Standing("deer", RULE.target, 3),
    demand=Demand(RULE.target, 3, RULE.annotator, RULE.expert),
)
def test_the_experts_counted_are_the_fewest_that_meet_the_demand(
    standing: Standing, demand: Demand
) -> None:
    more = demand.experts_for(standing)

    met = [
        demand.met_by(_joined(standing, demand, annotators=0, experts=k)) for k in range(more + 1)
    ]

    assert met == [False] * more + [True]


def _takes_no_annotator(standing: Standing, demand: Demand) -> bool:
    # The standing meets the demand, or as many annotators as the rule asks beside one expert
    # agree on a sensitive species' species before any expert does, which sends the field to
    # the experts (D-944).
    experts = demand.experts
    sent = (
        experts is not None
        and experts.waits_for_expert(standing)
        and standing.annotators >= experts.annotators_beside_one_expert
    )
    return sent or demand.met_by(standing)


@given(standing=_STANDINGS, demand=_DEMANDS)
def test_the_annotators_counted_are_the_fewest_that_meet_the_demand_or_reach_the_experts(
    standing: Standing, demand: Demand
) -> None:
    more = demand.annotators_for(standing)

    done = [
        _takes_no_annotator(_joined(standing, demand, annotators=k, experts=0), demand)
        for k in range(more + 1)
    ]

    assert done == [False] * more + [True]
