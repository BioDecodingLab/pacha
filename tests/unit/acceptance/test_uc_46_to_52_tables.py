"""Tests that the step tables of UC-46 to UC-52 exist and bind each refused act to its operation.

The generator of tools/scenario_steps removes the table of a feature file whose input is gone,
and the shared table tests then still pass, so this file names the seven feature files outright.
A scenario in which PACHA refuses an act must also call the operation that refuses it. Without
that row, a binding could skip the call, and a Then step such as «nothing is recorded» would
still hold (D-1047, D-1119).
"""

from typing import Final

import pytest
from pytest_bdd.parser import FeatureParser

from tests.acceptance.steps.scenario import FEATURES, STEPS, FeatureTable, Keyword

FEATURE_FILES: Final = (
    "synchronisation/uc_46_found_the_organisation.feature",
    "annotation/uc_47_calibrate_the_consensus_rule.feature",
    "annotation/uc_48_identify_an_individual.feature",
    "annotation/uc_49_manage_the_catalogue_of_individuals.feature",
    "desktop_shell/uc_50_follow_background_work.feature",
    "desktop_shell/uc_51_consult_pending_work.feature",
    "annotation/uc_52_consult_sequences.feature",
)
"""The feature files of UC-46 to UC-52, one per use case."""

REFUSED_ACTS: Final = (
    ("synchronisation/uc_46_found_the_organisation.feature", "E3", "list_storage_places"),
    ("synchronisation/uc_46_found_the_organisation.feature", "E4", "found_organisation"),
    ("synchronisation/uc_46_found_the_organisation.feature", "E13", "get_storage_account"),
    ("annotation/uc_47_calibrate_the_consensus_rule.feature", "E1", "get_calibration_preview"),
    ("annotation/uc_48_identify_an_individual.feature", "E4", "record_individual_answer"),
    ("annotation/uc_48_identify_an_individual.feature", "E5", "record_individual_answer"),
    ("annotation/uc_49_manage_the_catalogue_of_individuals.feature", "E1", "create_individual"),
    ("annotation/uc_49_manage_the_catalogue_of_individuals.feature", "E2", "delete_individual"),
    ("annotation/uc_49_manage_the_catalogue_of_individuals.feature", "E3", "update_individual"),
    ("annotation/uc_49_manage_the_catalogue_of_individuals.feature", "E4", "merge_individuals"),
    ("annotation/uc_49_manage_the_catalogue_of_individuals.feature", "V4", "create_characteristic"),
)
"""Each flow whose scenario makes an act that PACHA refuses, with the operation that refuses it.

The design's contracts give each pair: an exception whose source cites the flow, such as
IndividualCodeTaken of create_individual for UC-49 E1, or a failure of the store during the
founding for UC-46 E4.
"""


def when_operations(feature: str, flow: str) -> set[str]:
    """Return the operations that the When steps of a flow's scenarios call, by name."""
    table = FeatureTable.read((STEPS / feature).with_suffix(".json"))
    parsed = FeatureParser(str(FEATURES), feature).parse()
    lines = {
        step.line_number
        for scenario in parsed.scenarios.values()
        if f"flow-{flow}" in scenario.tags
        for step in scenario.steps
    }
    return {
        operation.name
        for line, row in table.rows.items()
        if line in lines and row.keyword is Keyword.WHEN
        for operation in row.operations
    }


@pytest.mark.parametrize("feature", FEATURE_FILES)
def test_each_feature_file_of_uc_46_to_52_has_its_table_and_test_module(feature: str) -> None:
    path = STEPS / feature
    table = FeatureTable.read(path.with_suffix(".json"))
    assert table.feature == feature
    assert path.with_name(f"test_{path.stem}.py").is_file()


@pytest.mark.parametrize(("feature", "flow", "operation"), REFUSED_ACTS)
def test_a_refused_act_calls_the_operation_that_refuses_it(
    feature: str, flow: str, operation: str
) -> None:
    assert operation in when_operations(feature, flow)


def test_a_flow_without_the_refused_act_fails_the_check() -> None:
    # A flow that never makes the act must fail the check, or the test above could never fail and
    # would guard nothing (D-1119).
    assert "found_organisation" not in when_operations(FEATURE_FILES[0], "E13")
