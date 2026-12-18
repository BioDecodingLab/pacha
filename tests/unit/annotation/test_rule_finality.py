"""The rules that shape the rule page's results: the mixes of each case, the sureness and ranges.

The scenario of UC-37's main flow gives the figures at a target of 0.975 and a minimum of two
agreeing people. The property tests check that each case's mixes grow in experts and shrink in
people, and that an ordinary species' fewest annotators are the fewest that meet the target.
"""

import dataclasses
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.finality import finality_requirements, sureness
from pacha.annotation.consensus.ranges import range_of
from pacha.annotation.consensus.rule import Points, points_of
from pacha.annotation.defaults import DEFAULT_RULE, RuleValues
from pacha.annotation.domain import RuleSettings
from pacha.annotation.rule_effect import count_roles
from pacha.annotation.rule_reading import changes, setting_changes
from pacha.shared_kernel.dtos import (
    NumberFieldLimits,
    ParameterChange,
    RestrictedFieldAgreement,
)
from pacha.shared_kernel.enumerations import FinalityCase, Role
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from pacha.shared_kernel.values import ActivePerson

_SCENARIO = dataclasses.replace(DEFAULT_RULE, ordinary_target=0.975, minimum_agreeing_people=2)
"""The values that the coordinator sets in UC-37's main flow."""


def _mixes(values: RuleValues) -> dict[FinalityCase, list[tuple[int, int]]]:
    return {
        each.case: [(mix.annotators, mix.experts) for mix in each.combinations]
        for each in finality_requirements(values)
    }


def test_each_case_lists_the_mixes_of_the_scenario_at_0_975_and_two_people() -> None:
    assert _mixes(_SCENARIO) == {
        FinalityCase.ORDINARY_SPECIES: [(3, 0), (1, 1)],
        FinalityCase.SENSITIVE_SPECIES_SPECIES_WITH_EXPERT: [(2, 1), (0, 2)],
        FinalityCase.SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT: [(4, 0)],
        FinalityCase.SENSITIVE_SPECIES_COUNT_SEX_OR_LIFE_STAGE: [(4, 0), (1, 1)],
        FinalityCase.BLANK: [(4, 0)],
    }


def test_one_disagreeing_annotator_adds_what_the_scenario_says_to_each_case() -> None:
    added = {each.case: each.disagreement for each in finality_requirements(_SCENARIO)}

    # Four against one reach 98.46% on an ordinary species, an annotator. One expert and two
    # annotators against one lead by 4.86 points. Four annotators against one reach only 98.46%
    # of a sensitive species' 98.5%, and those five answers send the count to an expert. An
    # animal answer sends a blank to the blank review.
    assert added == {
        FinalityCase.ORDINARY_SPECIES: 1,
        FinalityCase.SENSITIVE_SPECIES_SPECIES_WITH_EXPERT: 0,
        FinalityCase.SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT: 1,
        FinalityCase.SENSITIVE_SPECIES_COUNT_SEX_OR_LIFE_STAGE: 1,
        FinalityCase.BLANK: 1,
    }


def test_a_disagreement_that_reaches_the_answers_before_the_experts_counts_experts() -> None:
    values = dataclasses.replace(
        _SCENARIO,
        annotator_starting_reliability=0.99,
        expert_starting_reliability=0.6,
        sensitive_target=0.995,
        answers_before_experts=3,
    )

    added = {each.case: each.disagreement for each in finality_requirements(values)}

    # Two annotators at 0.99 against one lead by 4.6 of the 5.29 points that 0.995 asks. The
    # third answer reaches the answers before the experts, so the count goes to the experts,
    # and an expert at 0.6 adds only 0.41 points: it takes two. Without an active expert, one
    # more annotator is enough.
    assert added[FinalityCase.SENSITIVE_SPECIES_COUNT_SEX_OR_LIFE_STAGE] == 2
    assert added[FinalityCase.SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT] == 1


def test_an_animal_answer_stops_a_blank_even_where_the_blank_would_still_lead() -> None:
    (blank,) = (
        each for each in finality_requirements(DEFAULT_RULE) if each.case is FinalityCase.BLANK
    )

    # At 0.95 four blanks and the detector lead by 4.16 points, and one animal answer leaves
    # 3.47, above the 2.94 asked; the animal answer still sends the blank to the blank review.
    assert blank.disagreement == 1


def test_three_annotators_show_98_46_percent_never_the_98_5_they_miss() -> None:
    three = Points(3 * points_of(0.80))

    assert sureness(three) == 0.9846
    assert sureness(three) < DEFAULT_RULE.sensitive_target


def test_the_blank_counts_the_detector_s_vote_in_its_confidence() -> None:
    (blank,) = (
        each for each in finality_requirements(_SCENARIO) if each.case is FinalityCase.BLANK
    )

    # Four blanks at half an annotator's 1.386 points give 2.77, and the detector adds 1.39.
    assert blank.combinations[0].confidence == 0.9846


_TARGETS = st.decimals(min_value="0.51", max_value="0.99", places=3).map(float)
_RELIABILITIES = st.decimals(min_value="0.6", max_value="0.99", places=2).map(float)


@given(
    target=_TARGETS,
    annotator=_RELIABILITIES,
    expert=_RELIABILITIES,
    minimum=st.integers(min_value=1, max_value=10),
    beside=st.integers(min_value=1, max_value=5),
    experts=st.integers(min_value=1, max_value=3),
)
def test_every_mix_needs_fewer_people_than_the_mixes_with_fewer_experts(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One per drawn parameter.
    target: float, annotator: float, expert: float, minimum: int, beside: int, experts: int
) -> None:
    values = dataclasses.replace(
        DEFAULT_RULE,
        ordinary_target=target,
        sensitive_target=max(target, DEFAULT_RULE.sensitive_target),
        annotator_starting_reliability=annotator,
        expert_starting_reliability=expert,
        minimum_agreeing_people=minimum,
        annotators_beside_one_expert=beside,
        sensitive_species_experts=experts,
    )

    for mixes in _mixes(values).values():
        people = [annotators + experts_ for annotators, experts_ in mixes]
        assert mixes
        assert people == sorted(people, reverse=True)
        assert len(set(people)) == len(people)
        assert [experts_ for _, experts_ in mixes] == sorted({e for _, e in mixes})


@given(target=_TARGETS, annotator=_RELIABILITIES, minimum=st.integers(min_value=1, max_value=10))
def test_one_annotator_fewer_never_makes_an_ordinary_field_final(
    target: float, annotator: float, minimum: int
) -> None:
    values = dataclasses.replace(
        DEFAULT_RULE,
        ordinary_target=target,
        annotator_starting_reliability=annotator,
        minimum_agreeing_people=minimum,
    )
    (ordinary, *_) = finality_requirements(values)
    fewest = ordinary.combinations[0].annotators

    lead = fewest * points_of(annotator)
    assert lead >= points_of(target)
    assert fewest >= minimum
    assert (fewest - 1) * points_of(annotator) < points_of(target) or fewest - 1 < minimum


def test_a_dependent_range_reads_the_value_it_depends_on() -> None:
    raised = dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=7)

    assert range_of("detector_blank_weight", DEFAULT_RULE) == "0 to 1.472219"
    assert range_of("detector_blank_weight", _SCENARIO) == "0 to 1.831781"
    assert range_of("sensitive_target", DEFAULT_RULE) == "0.95 to 0.995"
    assert range_of("answers_before_experts", raised) == "7 to 50"
    assert range_of("individual_needs_expert", DEFAULT_RULE) == "0 to 1"


def test_a_version_shows_only_the_values_it_changed() -> None:
    later = dataclasses.replace(
        DEFAULT_RULE, minimum_agreeing_people=4, individual_needs_expert=False
    )

    assert changes(DEFAULT_RULE, later) == (
        ParameterChange(parameter="minimum_agreeing_people", before=3.0, after=4.0),
        ParameterChange(parameter="individual_needs_expert", before=1.0, after=0.0),
    )


def test_a_version_shows_the_numbers_of_the_field_settings_it_changed() -> None:
    nest, kept, added = (ObservationFieldId(uuid.UUID(int=number)) for number in (1, 2, 3))
    before = RuleSettings(
        number_fields=(NumberFieldLimits(field=nest, range_low=0, range_high=30, tolerance=2),),
        restricted_fields=(RestrictedFieldAgreement(field=kept, agreeing_answers=2),),
    )
    after = RuleSettings(
        number_fields=(NumberFieldLimits(field=nest, range_low=1, range_high=40, tolerance=3),),
        restricted_fields=(
            RestrictedFieldAgreement(field=kept, agreeing_answers=3),
            RestrictedFieldAgreement(field=added, agreeing_answers=2),
        ),
    )

    # The field that only the later version sets has no value before, so it shows no change.
    assert setting_changes(before, after) == (
        ParameterChange(parameter=f"number_field_limits[{nest}].range_low", before=0, after=1),
        ParameterChange(parameter=f"number_field_limits[{nest}].range_high", before=30, after=40),
        ParameterChange(parameter=f"number_field_limits[{nest}].tolerance", before=2, after=3),
        ParameterChange(
            parameter=f"restricted_field_agreements[{kept}].agreeing_answers", before=2, after=3
        ),
    )


def test_a_person_with_an_expert_grant_counts_once_as_an_expert() -> None:
    def person(*roles: Role) -> ActivePerson:
        return ActivePerson(
            person=PersonId(uuid.uuid4()),
            roles_in_force=frozenset(roles),
            specialties=frozenset(),
            access_end=None,
            time_limit=None,
        )

    counted = count_roles(
        [
            person(Role.ANNOTATOR, Role.EXPERT),
            person(Role.SPECIALIST),
            person(Role.ANNOTATOR),
            person(Role.COORDINATOR),
        ]
    )

    assert counted == (1, 2)
