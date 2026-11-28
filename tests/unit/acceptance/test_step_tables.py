"""Tests that each committed step table still matches its feature file and the core (D-1047).

The generator needs the design's map of use-case steps, which stays outside the repository, so
these tests check what the repository alone can show: each row names a step that the feature
file holds, each operation exists in its service, and each scenario waits for an operation.
"""

import re
from pathlib import Path

import pytest
from pytest_bdd.parser import FeatureParser

from tests.acceptance.steps.scenario import FEATURES, STEPS, FeatureTable, Keyword

TABLES = sorted(STEPS.glob("*/uc_*.json"))


def feature_steps(table: FeatureTable) -> dict[int, tuple[str, str, str]]:
    """Return each own step of a feature's scenarios by line: its kind, text and scenario."""
    feature = FeatureParser(str(FEATURES), table.feature).parse()
    return {
        step.line_number: (step.type, step.name, scenario.name)
        for scenario in feature.scenarios.values()
        for step in scenario.steps
        if step.background is None
    }


@pytest.mark.parametrize("path", TABLES, ids=[path.stem for path in TABLES])
def test_each_row_names_a_step_of_its_feature_file_with_its_text_and_kind(path: Path) -> None:
    table = FeatureTable.read(path)
    steps = feature_steps(table)
    for line, row in table.rows.items():
        assert line in steps, f"{path.name}: line {line} holds no step"
        assert steps[line][:2] == (row.keyword.value, row.text), f"{path.name}: line {line} changed"


@pytest.mark.parametrize("path", TABLES, ids=[path.stem for path in TABLES])
def test_each_operation_of_a_row_exists_in_its_service_and_a_then_reads_only(path: Path) -> None:
    table = FeatureTable.read(path)
    for row in table.rows.values():
        for operation in row.operations:
            assert callable(operation.method)
        if row.keyword is Keyword.THEN:
            assert all(op.cqs.value == "query" for op in row.operations), row.text


@pytest.mark.parametrize("path", TABLES, ids=[path.stem for path in TABLES])
def test_each_scenario_of_the_feature_file_waits_for_an_operation(path: Path) -> None:
    table = FeatureTable.read(path)
    # One parse serves every row: parsing UC-13's feature file once per row took 8 s on the node.
    steps = feature_steps(table)
    scenarios = {title for _, _, title in steps.values()}
    waiting = {steps[line][2] for line, row in table.rows.items() if row.operations}
    assert scenarios == waiting


@pytest.mark.parametrize("path", TABLES, ids=[path.stem for path in TABLES])
def test_each_table_has_its_test_module_and_its_use_case_matches_the_file_name(path: Path) -> None:
    table = FeatureTable.read(path)
    module = path.with_name(f"test_{path.stem}.py").read_text(encoding="utf-8")
    assert f'scenarios("{table.feature}")' in module
    name = re.fullmatch(r"uc_(\d{2})_.+", path.stem)
    assert name is not None
    assert name[1] == table.use_case.removeprefix("UC-")


def test_each_test_module_of_the_steps_has_its_table() -> None:
    modules = {path.stem.removeprefix("test_") for path in STEPS.glob("*/test_uc_*.py")}
    assert modules == {path.stem for path in TABLES}
