"""The defaults that every new organisation starts with: the first rule and the six fields.

The rule's values are the defaults that UC-37 lists with each parameter, and the ranges that its
exception E1 gives must hold them (D-692, D-700). The fields are the ones that UC-43 names, each
with what the design says about it (D-802, D-804, D-793, D-510). Each test arranges nothing
outside the module's own constants, except the test of the rule's columns, which opens the
module's own file in a temporary folder to compare them (C18 of D-1066).
"""

import math
from pathlib import Path

import pytest

from pacha.annotation.defaults import (
    DEFAULT_FIELDS,
    DEFAULT_RULE,
    FIRST_RULE_NUMBER,
    RULE_PARAMETERS,
    DefaultField,
    FieldRole,
)
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    InterfaceLanguage,
    LevelOfMeasurement,
)

# Each parameter with its default in UC-37 step 1.
_UC_37_DEFAULTS = {
    "ordinary_target": 0.95,
    "sensitive_target": 0.985,
    "annotator_starting_reliability": 0.80,
    "expert_starting_reliability": 0.97,
    "minimum_agreeing_people": 3,
    "animal_answer_weight": 1.0,
    "blank_answer_weight": 0.5,
    "blank_minimum_annotators": 4,
    "detector_blank_weight": 1.39,
    "answers_before_experts": 5,
    "sensitive_species_experts": 2,
    "annotators_beside_one_expert": 2,
    "individual_needs_expert": True,
    "count_tolerance_share": 0.1,
    "blank_audit_share": 0.10,
    "random_check_share": 0.10,
    "audit_line": 0.70,
    "box_match_overlap": 0.5,
}

# Each parameter with the range that UC-37 E1 step 1 gives it, from the lowest to the highest
# value. The ranges that depend on another value are checked in their own tests.
_UC_37_RANGES = {
    "ordinary_target": (0.51, 0.995),
    "minimum_agreeing_people": (1, 10),
    "annotator_starting_reliability": (0.51, 0.99),
    "expert_starting_reliability": (0.51, 0.995),
    "animal_answer_weight": (0.1, 2),
    "blank_answer_weight": (0.1, 2),
    "blank_minimum_annotators": (1, 10),
    "answers_before_experts": (5, 50),
    "count_tolerance_share": (0.0, 0.5),
    "blank_audit_share": (0.01, 0.5),
    "random_check_share": (0.01, 0.5),
    "audit_line": (0.51, 0.99),
    "sensitive_species_experts": (1, 3),
    "annotators_beside_one_expert": (1, 5),
    "box_match_overlap": (0.10, 0.95),
}


def _points(confidence: float) -> float:
    """Give the points that a confidence needs: its log-odds, as the vote counts them."""
    return math.log(confidence / (1 - confidence))


@pytest.mark.parametrize(("name", "expected"), _UC_37_DEFAULTS.items(), ids=list(_UC_37_DEFAULTS))
def test_the_default_rule_holds_the_default_that_uc_37_gives_each_parameter(
    name: str, expected: float
) -> None:
    assert getattr(DEFAULT_RULE, name) == expected


def test_the_default_rule_names_each_parameter_that_uc_37_lists_and_no_other() -> None:
    assert set(RULE_PARAMETERS) == set(_UC_37_DEFAULTS)
    assert len(RULE_PARAMETERS) == len(_UC_37_DEFAULTS)


def test_the_first_version_of_the_rule_is_number_one() -> None:
    assert FIRST_RULE_NUMBER == 1


@pytest.mark.parametrize(("name", "span"), _UC_37_RANGES.items(), ids=list(_UC_37_RANGES))
def test_each_default_lies_in_the_range_that_uc_37_gives_its_parameter(
    name: str, span: tuple[float, float]
) -> None:
    low, high = span

    assert low <= getattr(DEFAULT_RULE, name) <= high


def test_the_sensitive_target_lies_between_the_ordinary_target_and_the_highest_target() -> None:
    assert DEFAULT_RULE.ordinary_target <= DEFAULT_RULE.sensitive_target <= 0.995


def test_the_experts_wait_for_no_fewer_answers_than_the_people_who_must_agree() -> None:
    assert DEFAULT_RULE.answers_before_experts >= DEFAULT_RULE.minimum_agreeing_people


def test_the_detector_alone_never_makes_a_blank_final_at_the_default() -> None:
    # UC-37 E1 keeps the detector's vote under half the target's points, 1.47 at 0.95.
    half_the_points = _points(DEFAULT_RULE.ordinary_target) / 2

    assert 0 <= DEFAULT_RULE.detector_blank_weight <= half_the_points
    assert round(half_the_points, 2) == 1.47


def test_the_detector_votes_as_much_as_an_annotator_at_the_starting_reliability() -> None:
    # The model's example: an answer at 0.80 adds 1.39 points.
    assert round(_points(DEFAULT_RULE.annotator_starting_reliability), 2) == 1.39


def test_three_annotators_at_the_starting_reliability_reach_98_46_percent() -> None:
    # UC-37 shows that three annotators fall short of the 0.985 that a sensitive species asks.
    points = DEFAULT_RULE.minimum_agreeing_people * _points(
        DEFAULT_RULE.annotator_starting_reliability
    )
    confidence = 1 / (1 + math.exp(-points))

    assert round(confidence * 100, 2) == 98.46
    assert confidence < DEFAULT_RULE.sensitive_target


def test_the_rule_values_hold_one_attribute_for_each_parameter_column(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        columns = {
            str(row[0])
            for row in own.connection.execute(
                "SELECT name FROM pragma_table_info(?)", ("consensus_rule",)
            )
        }

    parameters = set(RULE_PARAMETERS)
    others = {
        "id",
        "number",
        "signed_at",
        "arrived_at",
        # The record whose arrival put the version in force, which the draw orders by (D-1091).
        "arrived_record",
        "in_force",
        "organisation",
        "organisation_ruled",
        "signed_by",
        "replaces",
    }
    assert columns == parameters | others
    assert not parameters & others


def test_the_rule_values_are_frozen() -> None:
    with pytest.raises(AttributeError):
        DEFAULT_RULE.ordinary_target = 0.5  # type: ignore[misc]  # The test proves that the class is frozen.


def _field(role: FieldRole) -> DefaultField:
    return next(default for default in DEFAULT_FIELDS if default.role == role)


def test_the_default_fields_are_the_six_that_uc_43_names_in_its_order() -> None:
    names = [default.name.original for default in DEFAULT_FIELDS]

    assert names == [
        "Especie",
        "Cuántos",
        "Tipo de observación",
        "Sexo",
        "Etapa de desarrollo",
        "Qué hace",
    ]


def test_the_default_fields_keep_one_role_each_since_the_role_gives_the_identifier() -> None:
    roles = [default.role for default in DEFAULT_FIELDS]

    assert len(set(roles)) == len(roles) == 6


def test_the_roles_keep_the_six_values_that_the_identifiers_of_every_release_derive_from() -> None:
    # After a rename, a computer on the later release would derive other identifiers for the
    # fields of an existing organisation than the computers on earlier releases hold (C52 of
    # D-1079).
    assert [role.value for role in FieldRole] == [
        "species",
        "count",
        "observation type",
        "sex",
        "life stage",
        "behaviour",
    ]
    assert [default.role for default in DEFAULT_FIELDS] == list(FieldRole)


def test_each_default_field_is_named_in_spanish_with_an_english_translation() -> None:
    for default in DEFAULT_FIELDS:
        assert default.name.original_language is InterfaceLanguage.SPANISH
        assert set(default.name.translations) == {InterfaceLanguage.ENGLISH}


def test_the_english_names_of_the_default_fields_are_the_terms_of_the_dictionary() -> None:
    # D-807 ships both languages of every default field, and the dictionary gives the terms.
    english = [default.name.translations[InterfaceLanguage.ENGLISH] for default in DEFAULT_FIELDS]

    assert english == [
        "Species",
        "Count",
        "Observation type",
        "Sex",
        "Life stage",
        "Behaviour",
    ]


def test_only_the_count_and_the_observation_type_are_fixed() -> None:
    fixed = {default.name.original for default in DEFAULT_FIELDS if default.fixed}

    assert fixed == {"Cuántos", "Tipo de observación"}


def test_the_species_field_is_the_only_one_of_the_species_kind() -> None:
    kinds = {default.role: default.kind for default in DEFAULT_FIELDS}

    assert kinds[FieldRole.SPECIES] is FieldKind.SPECIES
    assert kinds[FieldRole.COUNT] is FieldKind.NUMBER
    assert [role for role, kind in kinds.items() if kind is FieldKind.LIST_OF_VALUES] == [
        FieldRole.OBSERVATION_TYPE,
        FieldRole.SEX,
        FieldRole.LIFE_STAGE,
        FieldRole.BEHAVIOUR,
    ]


def test_only_the_behaviour_takes_several_values_and_time_ranges_along_the_track() -> None:
    several = [default.role for default in DEFAULT_FIELDS if default.several_values]
    ranged = [
        default.role
        for default in DEFAULT_FIELDS
        if default.answer_granularity is AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK
    ]

    assert several == ranged == [FieldRole.BEHAVIOUR]


def test_the_count_is_a_ratio_the_life_stage_is_ordinal_and_every_other_field_is_nominal() -> None:
    levels = {default.role: default.level_of_measurement for default in DEFAULT_FIELDS}

    assert levels[FieldRole.COUNT] is LevelOfMeasurement.RATIO
    assert levels[FieldRole.LIFE_STAGE] is LevelOfMeasurement.ORDINAL
    others = [role for role in levels if role not in {FieldRole.COUNT, FieldRole.LIFE_STAGE}]
    assert {levels[role] for role in others} == {LevelOfMeasurement.NOMINAL}


def test_the_count_is_the_only_field_with_a_unit_and_that_unit_is_empty() -> None:
    with_a_unit = [default.role for default in DEFAULT_FIELDS if default.unit is not None]

    assert with_a_unit == [FieldRole.COUNT]
    assert _field(FieldRole.COUNT).unit == ""


def test_only_the_count_the_sex_and_the_life_stage_depend_on_the_species() -> None:
    # D-510 asks the species with the count, the sex and the life stage, and D-805 widens the rule.
    depending = {
        default.role: default.depends_on for default in DEFAULT_FIELDS if default.depends_on
    }

    assert depending == {
        FieldRole.COUNT: (FieldRole.SPECIES,),
        FieldRole.SEX: (FieldRole.SPECIES,),
        FieldRole.LIFE_STAGE: (FieldRole.SPECIES,),
    }


def test_a_default_field_never_depends_on_itself_or_on_a_field_that_depends_on_it() -> None:
    # D-805 allows no circle.
    depends = {default.role: set(default.depends_on) for default in DEFAULT_FIELDS}

    for role, on in depends.items():
        assert role not in on
        assert all(role not in depends[other] for other in on), role


@pytest.mark.parametrize(
    ("role", "column"),
    [
        (FieldRole.SPECIES, "scientificName"),
        (FieldRole.COUNT, "count"),
        (FieldRole.OBSERVATION_TYPE, "observationType"),
        (FieldRole.SEX, "sex"),
        (FieldRole.LIFE_STAGE, "lifeStage"),
        (FieldRole.BEHAVIOUR, "behavior"),
    ],
)
def test_each_default_field_writes_to_its_camtrap_dp_column(role: FieldRole, column: str) -> None:
    assert _field(role).camtrap_column == column
