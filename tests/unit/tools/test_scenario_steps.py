"""Tests of the generator that binds each acceptance step to its operations (D-1047, D-1119)."""

import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd.parser import FeatureParser

from tools.scenario_steps import Design, Table, build, feature_of, flow_of

FEATURE = """Feature: Count tapirs
  @UC-91 @flow-main
  Scenario: The coordinator counts the tapirs
    Given coordinator "Alma" is identified
    When Alma asks for the count
    Then PACHA shows 3 tapirs

  @UC-91 @flow-V1
  Scenario: The count is redone
    When Alma redoes the count
    And Alma asks for the count
    Then PACHA shows 3 tapirs

  @UC-91 @flow-main-create
  Scenario: The coordinator creates a count
    When Alma creates a count
"""

OP_MAP = {
    "UC-91|main.1|get_count": "get_count",
    "UC-91|main.2|save_count": "save_count",
    "UC-91|V1.2a|redo_count": "redo_count",
    "UC-91|main-create.1|create_count": "create_count",
    "UC-91|main.create.2|get_count": "get_count",
    "UC-07|V5.2|discard_count": "discard_count",
    "UC-07|V5.3|discard_count": "discard_count",
    "UC-07|V5.3|save_count": "save_count",
}
CQS = {"get_count": "query", "save_count": "command", "redo_count": "command"}
CQS |= {"create_count": "command", "discard_count": "command"}


@pytest.fixture
def design(tmp_path: Path) -> Design:
    (tmp_path / "ssd").mkdir()
    (tmp_path / "ssd/op_map.json").write_text(json.dumps(OP_MAP), encoding="utf-8")
    catalog = {"operations": [{"name": name, "cqs": cqs} for name, cqs in CQS.items()]}
    (tmp_path / "ssd/ops_catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    placed = {name: {"module": "annotation", "service": "Annotation"} for name in CQS}
    (tmp_path / "operations.json").write_text(json.dumps(placed), encoding="utf-8")
    return Design.read(tmp_path, tmp_path / "operations.json")


@pytest.fixture
def features(tmp_path: Path) -> Path:
    folder = tmp_path / "features"
    (folder / "annotation").mkdir(parents=True)
    (folder / "annotation/uc_91_count_tapirs.feature").write_text(FEATURE, encoding="utf-8")
    return folder


GOOD: dict[str, Any] = {
    "main": {"Alma asks for the count": ["main.1", "main.2"], "PACHA shows 3 tapirs": "main.1"},
    "V1": {
        "Alma redoes the count": ["V1.2a", "UC-07 V5.2"],
        "Alma asks for the count": "main.1:get_count",
    },
    "main-create": {"Alma creates a count": "main-create.1"},
    "unrealised": {
        "main-create": {"main.create.2:get_count": "The count appears in UC-91's main flow."}
    },
}


def built(design: Design, features: Path, realises: dict[str, Any]) -> Table:
    return build("UC-91", realises, design, features)


def test_a_good_input_gives_one_row_per_step_with_its_operations_and_no_problem(
    design: Design, features: Path
) -> None:
    table = built(design, features, GOOD)
    assert not table.problems
    assert sorted(table.rows) == [5, 6, 10, 11, 16]
    assert [op["name"] for op in table.rows[5]["operations"]] == ["get_count", "save_count"]
    assert table.rows[10]["realises"] == ["V1.2a", "UC-07 V5.2"]
    assert [op["name"] for op in table.rows[10]["operations"]] == ["redo_count", "discard_count"]


def test_the_table_file_lists_rows_by_line_and_the_reasons_of_the_unrealised(
    design: Design, features: Path
) -> None:
    body = json.loads(built(design, features, GOOD).as_json())
    assert [row["line"] for row in body["steps"]] == [5, 6, 10, 11, 16]
    assert body["unrealised"][0]["operation"] == "get_count"


def test_the_test_module_makes_the_tests_of_its_feature_file(
    design: Design, features: Path
) -> None:
    module = built(design, features, GOOD).test_module()
    assert 'scenarios("annotation/uc_91_count_tapirs.feature")' in module


def test_an_unknown_flow_text_or_code_is_named(design: Design, features: Path) -> None:
    realises = {
        **GOOD,
        "V9": {},
        "V1": {"Alma whistles": "V1.2a", "Alma redoes the count": ["V1.7", "V1.2a"]},
    }
    problems = built(design, features, realises).problems
    assert "no scenario has the flow V9" in problems
    assert "V1: no step reads «Alma whistles»" in problems
    assert "V1: «Alma redoes the count»: V1.7 names no operation of the design's map" in problems


def test_a_code_with_an_operation_names_that_operation_only(design: Design, features: Path) -> None:
    realises = {
        **GOOD,
        "V1": {
            "Alma redoes the count": ["V1.2a", "UC-07 V5.3:save_count"],
            "Alma asks for the count": "main.1:redo_count",
        },
    }
    table = built(design, features, realises)
    assert [op["name"] for op in table.rows[10]["operations"]] == ["redo_count", "save_count"]
    assert table.problems == [
        "V1: «Alma asks for the count»: main.1:redo_count names no operation of the design's map"
    ]


def test_a_text_that_is_no_code_is_named(design: Design, features: Path) -> None:
    realises = {**GOOD, "V1": {**GOOD["V1"], "Alma redoes the count": ["V1.2a", "V1"]}}
    assert built(design, features, realises).problems == [
        "V1: «Alma redoes the count»: «V1» is no code of a use-case step"
    ]


def test_a_then_that_calls_a_command_is_refused(design: Design, features: Path) -> None:
    realises = {
        **GOOD,
        "main": {"Alma asks for the count": "main.1", "PACHA shows 3 tapirs": "main.2"},
    }
    assert (
        "main: the Then step «PACHA shows 3 tapirs» calls a command"
        in built(design, features, realises).problems
    )


def test_an_operation_of_the_flow_that_no_step_calls_is_named(
    design: Design, features: Path
) -> None:
    realises = {**GOOD, "main": {"Alma asks for the count": "main.1"}}
    problems = built(design, features, realises).problems
    assert "main: «The coordinator counts the tapirs» never calls save_count of main.2" in problems


def test_a_scenario_without_a_row_cannot_be_pending(design: Design, features: Path) -> None:
    realises = {key: value for key, value in GOOD.items() if key != "main-create"}
    problems = built(design, features, realises).problems
    assert (
        "main-create: «The coordinator creates a count» calls no operation, so it cannot be pending"
        in problems
    )
    assert (
        "main-create: «The coordinator creates a count» never calls create_count of main-create.1"
        in problems
    )


def test_an_unrealised_entry_needs_a_reason_and_an_operation_that_no_step_calls(
    design: Design, features: Path
) -> None:
    unrealised = {
        "main-create": {"main.create.2:get_count": " ", "main-create.1:create_count": "No reason."}
    }
    problems = built(design, features, {**GOOD, "unrealised": unrealised}).problems
    assert "main-create: «unrealised» gives no reason for main.create.2:get_count" in problems
    assert (
        "main-create: «unrealised» names main-create.1:create_count, which a step calls" in problems
    )


def test_an_unrealised_entry_names_a_flow_and_a_step_of_the_map(
    design: Design, features: Path
) -> None:
    unrealised = {
        "main-create": {
            "main.create.2:get_count": "The count appears in UC-91's main flow.",
            "main.create.9:get_count": "No step of the map has this code.",
        },
        "V7": {"main.1:get_count": "No scenario has this flow."},
    }
    assert built(design, features, {**GOOD, "unrealised": unrealised}).problems == [
        "«unrealised» names the unknown flow V7",
        "main-create: «unrealised» names main.create.9:get_count, which the design's map lacks",
    ]


def test_a_scenario_with_two_flow_tags_has_no_flow(design: Design, features: Path) -> None:
    two_flows = """Feature: Recount tapirs
  @UC-93 @flow-main @flow-V1
  Scenario: The coordinator recounts the tapirs
    When Alma asks for the count
"""
    path = features / "annotation/uc_93_recount_tapirs.feature"
    path.write_text(two_flows, encoding="utf-8")
    scenario = next(iter(FeatureParser(str(features), str(path)).parse().scenarios.values()))
    assert flow_of(scenario) == ""
    assert build("UC-93", {}, design, features).problems == [
        "«The coordinator recounts the tapirs» has no single flow tag"
    ]


def test_a_feature_file_is_found_by_its_use_case(features: Path) -> None:
    assert feature_of("UC-91", features) == Path("annotation/uc_91_count_tapirs.feature")
    with pytest.raises(ValueError, match="UC-92 needs one feature file, and 0 have its name"):
        feature_of("UC-92", features)


def test_both_spellings_of_a_path_of_the_main_flow_belong_to_its_flow(design: Design) -> None:
    assert design.operations_of_flow("UC-91", "main-create") == {
        ("main-create.1", "create_count"),
        ("main.create.2", "get_count"),
    }
    assert design.operations_of_flow("UC-91", "V1") == {("V1.2a", "redo_count")}
