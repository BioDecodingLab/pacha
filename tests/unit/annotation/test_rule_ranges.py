"""The ranges of the rule's parameters and the species that stay sensitive (UC-37 E1, E5)."""

import dataclasses
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.ranges import (
    FIXED_RANGES,
    VULNERABLE_OR_WORSE,
    describe,
    detector_cap,
    dropped_sensitive,
    range_violations,
)
from pacha.annotation.consensus.rule import fixed_points
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.dtos import (
    NumberFieldLimits,
    RestrictedFieldAgreement,
    RuleParameters,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import ThreatCategory
from pacha.shared_kernel.identifiers import ObservationFieldId, SpeciesId
from tests.support.rule_contract import bare_parameters

PACA = SpeciesId(uuid.UUID(int=7))
FIELD = ObservationFieldId(uuid.UUID(int=9))


_parameters = bare_parameters

# The fixed ranges as I-36 and UC-37 E1.1 state them, written apart from the code's table so that
# a wrong end in that table fails the test below.
_STATED_RANGES: Final[dict[str, tuple[float, float]]] = {
    "ordinary_target": (0.51, 0.995),
    "annotator_starting_reliability": (0.51, 0.99),
    "expert_starting_reliability": (0.51, 0.995),
    "minimum_agreeing_people": (1, 10),
    "animal_answer_weight": (0.1, 2),
    "blank_answer_weight": (0.1, 2),
    "blank_minimum_annotators": (1, 10),
    "sensitive_species_experts": (1, 3),
    "annotators_beside_one_expert": (1, 5),
    "count_tolerance_share": (0, 0.5),
    "blank_audit_share": (0.01, 0.5),
    "random_check_share": (0.01, 0.5),
    "audit_line": (0.51, 0.99),
    "box_match_overlap": (0.1, 0.95),
}


def _named(parameters: RuleParameters) -> dict[str, tuple[str, str | None]]:
    found = range_violations(parameters, DEFAULT_RULE)
    return {each.parameter: (each.range, each.dependent_on) for each in found}


def test_the_defaults_lie_inside_every_range() -> None:
    assert range_violations(_parameters(), DEFAULT_RULE) == []


def test_the_fixed_ranges_are_the_ones_that_i_36_states() -> None:
    assert set(FIXED_RANGES) == set(_STATED_RANGES)


@pytest.mark.parametrize(("name", "low", "high"), [(n, *r) for n, r in _STATED_RANGES.items()])
def test_each_fixed_range_holds_its_ends_and_refuses_one_step_beyond(
    name: str, low: float, high: float
) -> None:
    whole = isinstance(getattr(DEFAULT_RULE, name), int)
    step = 1 if whole else 0.001
    below, above = (int(low) - 1, int(high) + 1) if whole else (low - step, high + step)

    assert name not in _named(_parameters(**{name: low}))
    assert name not in _named(_parameters(**{name: high}))
    assert _named(_parameters(**{name: below}))[name] == (f"{low} to {high}", None)
    assert name in _named(_parameters(**{name: above}))


def test_the_scene_of_e1_names_the_target_the_minimum_and_the_cap_at_the_target_in_force() -> None:
    named = _named(
        _parameters(ordinary_target=1.2, minimum_agreeing_people=0, detector_blank_weight=2.0)
    )

    assert named == {
        "ordinary_target": ("0.51 to 0.995", None),
        "minimum_agreeing_people": ("1 to 10", None),
        "detector_blank_weight": ("0 to 1.472219", "ordinary_target"),
    }


def test_a_lower_target_narrows_the_cap_and_names_both_parameters() -> None:
    assert _named(_parameters(ordinary_target=0.94, detector_blank_weight=1.39)) == {
        "detector_blank_weight": ("0 to 1.375767", "ordinary_target")
    }
    assert _named(_parameters(ordinary_target=0.94, detector_blank_weight=1.375767)) == {}


def test_the_cap_reads_the_target_in_force_while_the_typed_one_lies_outside_its_range() -> None:
    in_force = dataclasses.replace(DEFAULT_RULE, ordinary_target=0.94)

    found = range_violations(_parameters(ordinary_target=1.2, detector_blank_weight=1.39), in_force)

    assert [(each.parameter, each.range) for each in found] == [
        ("ordinary_target", "0.51 to 0.995"),
        ("detector_blank_weight", "0 to 1.375767"),
    ]


def test_the_sensitive_target_runs_from_the_ordinary_one_to_the_highest_target() -> None:
    assert _named(_parameters(ordinary_target=0.99, sensitive_target=0.99)) == {}
    assert _named(_parameters(ordinary_target=0.99, sensitive_target=0.989)) == {
        "sensitive_target": ("0.99 to 0.995", "ordinary_target")
    }
    assert _named(_parameters(sensitive_target=0.995)) == {}
    assert "sensitive_target" in _named(_parameters(sensitive_target=0.996))
    assert _named(_parameters(ordinary_target=0.995, sensitive_target=0.99)) == {
        "sensitive_target": ("0.995 to 0.995", "ordinary_target")
    }


def test_the_answers_before_the_experts_are_never_fewer_than_the_agreeing_people() -> None:
    assert _named(_parameters(minimum_agreeing_people=6, answers_before_experts=6)) == {}
    assert _named(_parameters(minimum_agreeing_people=7, answers_before_experts=6)) == {
        "answers_before_experts": ("7 to 50", "minimum_agreeing_people")
    }
    assert _named(_parameters(answers_before_experts=4)) == {
        "answers_before_experts": ("5 to 50", "minimum_agreeing_people")
    }
    assert "answers_before_experts" in _named(_parameters(answers_before_experts=51))
    assert _named(_parameters(answers_before_experts=50)) == {}


def test_the_agreeing_people_in_force_set_the_fewest_answers_while_the_typed_ones_lie_outside() -> (
    None
):
    in_force = dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=8)

    found = range_violations(
        _parameters(minimum_agreeing_people=11, answers_before_experts=7), in_force
    )

    assert [(each.parameter, each.range) for each in found] == [
        ("minimum_agreeing_people", "1 to 10"),
        ("answers_before_experts", "8 to 50"),
    ]


def test_the_scene_of_e1_refuses_a_number_field_from_20_to_10_with_a_tolerance_of_15() -> None:
    limits = NumberFieldLimits(field=FIELD, range_low=20.0, range_high=10.0, tolerance=15.0)

    named = _named(_parameters(number_field_limits=(limits,)))

    name = f"number_field_limits[{FIELD}]"
    assert named == {
        f"{name}.range_low": ("any value below 10", f"{name}.range_high"),
        f"{name}.tolerance": ("0 to 0", f"{name}.range_low"),
    }


@pytest.mark.parametrize(
    ("low", "high", "tolerance", "refused"),
    [
        (0.0, 20.0, 20.0, set()),
        (0.0, 20.0, 20.001, {"tolerance"}),
        (0.0, 20.0, -0.001, {"tolerance"}),
        (10.0, 10.0, 0.0, {"range_low"}),
        (0.0, float("inf"), 500.0, set()),
        (0.0, float("inf"), float("inf"), {"tolerance"}),
        (float("-inf"), 20.0, 1.0, {"range_low", "tolerance"}),
        (0.0, float("nan"), 1.0, {"range_low", "tolerance"}),
        (0.0, 20.0, float("nan"), {"tolerance"}),
    ],
)
def test_a_number_field_s_range_and_tolerance(
    low: float, high: float, tolerance: float, refused: set[str]
) -> None:
    limits = NumberFieldLimits(field=FIELD, range_low=low, range_high=high, tolerance=tolerance)

    named = _named(_parameters(number_field_limits=(limits,)))

    assert {key.rsplit(".", 1)[1] for key in named} == refused


@pytest.mark.parametrize(("answers", "refused"), [(0, True), (1, False), (10, False), (11, True)])
def test_a_restricted_field_takes_1_to_10_agreeing_answers(answers: int, *, refused: bool) -> None:
    agreement = RestrictedFieldAgreement(field=FIELD, agreeing_answers=answers)

    named = _named(_parameters(restricted_field_agreements=(agreement,)))

    assert named == (
        {f"restricted_field_agreements[{FIELD}].agreeing_answers": ("1 to 10", None)}
        if refused
        else {}
    )


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_a_value_that_is_no_finite_number_lies_in_no_range(value: float) -> None:
    named = _named(
        _parameters(ordinary_target=value, sensitive_target=value, detector_blank_weight=value)
    )

    assert set(named) == {"ordinary_target", "sensitive_target", "detector_blank_weight"}


def test_the_message_names_each_parameter_with_its_range() -> None:
    found = range_violations(_parameters(ordinary_target=0.94, audit_line=1.0), DEFAULT_RULE)

    assert describe(found) == (
        "audit_line must lie from 0.51 to 0.99; detector_blank_weight must lie from 0 to"
        " 1.375767, a range that ordinary_target sets"
    )


@given(
    target=st.floats(min_value=0.51, max_value=0.995),
    weight=st.floats(min_value=-0.5, max_value=2),
)
def test_the_detector_passes_exactly_when_its_millionths_reach_no_further_than_the_cap(
    target: float, weight: float
) -> None:
    named = _named(
        _parameters(ordinary_target=target, sensitive_target=0.995, detector_blank_weight=weight)
    )

    assert ("detector_blank_weight" in named) == (
        not 0 <= fixed_points(weight) <= detector_cap(target)
    )


def _threat(iucn: ThreatCategory | None, national: ThreatCategory | None) -> SpeciesThreat:
    return SpeciesThreat(species=PACA, iucn=iucn, national=national, sensitive=False)


@pytest.mark.parametrize("category", list(ThreatCategory))
def test_a_species_listed_vulnerable_or_worse_on_either_list_stays_sensitive(
    category: ThreatCategory,
) -> None:
    listed = {PACA} if category in VULNERABLE_OR_WORSE else set()

    entered = dropped_sensitive(_parameters(threat_categories=(_threat(None, category),)), ())
    in_force = dropped_sensitive(_parameters(), (_threat(category, None),))

    assert entered == in_force == listed
    assert (
        dropped_sensitive(
            _parameters(
                threat_categories=(_threat(category, category),),
                sensitive_species=frozenset({PACA}),
            ),
            (_threat(category, category),),
        )
        == set()
    )


def test_vulnerable_or_worse_holds_the_five_categories_of_i_62() -> None:
    assert {
        ThreatCategory.VULNERABLE,
        ThreatCategory.ENDANGERED,
        ThreatCategory.CRITICALLY_ENDANGERED,
        ThreatCategory.EXTINCT_IN_THE_WILD,
        ThreatCategory.EXTINCT,
    } == VULNERABLE_OR_WORSE


def test_lowering_the_categories_keeps_the_species_sensitive_in_that_version() -> None:
    lowered = _threat(ThreatCategory.LEAST_CONCERN, ThreatCategory.LEAST_CONCERN)
    in_force = _threat(ThreatCategory.VULNERABLE, None)

    assert dropped_sensitive(_parameters(threat_categories=(lowered,)), (in_force,)) == {PACA}
