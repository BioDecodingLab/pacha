"""The step definitions of every feature file, and the hooks that tell them which step runs.

Every step of every scenario reaches one definition per keyword, which hands the step to the
use case's scenario binding under the rules of scenario.py. The hooks below register each
scenario's tags as markers and report a scenario pending while its operations keep their
skeleton bodies (D-1047, D-1119).
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from pytest_bdd import given, parsers, then, when
from pytest_bdd.parser import Feature, Scenario
from pytest_bdd.parser import Step as ParsedStep

from tests.acceptance.steps.scenario import (
    FEATURES,
    GherkinStep,
    Keyword,
    RunningScenario,
    ScenarioWorld,
    opener_of,
    perform,
)

_SCENARIO: Final = pytest.StashKey[RunningScenario]()
_STEP: Final = pytest.StashKey[tuple[Keyword, GherkinStep]]()
_TAG: Final = re.compile(r"@((?:UC-\d{2})|(?:flow-[\w-]+))(?=\s|$)")
_ANY_TEXT: Final = parsers.re(r"(?P<text>.+)")


def pytest_configure(config: pytest.Config) -> None:
    """Register each use-case and flow tag of the feature files as a marker.

    pytest-bdd turns each tag into a marker, and pyproject.toml runs pytest with
    --strict-markers, which fails on a marker that nobody registered. Registered tags also let
    `pytest -m "UC-05 and flow-E1"` run one flow.

    Args:
        config: pytest's configuration.
    """
    tags = {
        match[1]
        for path in sorted(FEATURES.rglob("*.feature"))
        for match in _TAG.finditer(path.read_text(encoding="utf-8"))
    }
    for tag in sorted(tags):
        config.addinivalue_line("markers", f"{tag}: the scenarios that the tag {tag} marks")


def pytest_bdd_before_scenario(
    request: pytest.FixtureRequest, feature: Feature, scenario: Scenario
) -> None:
    """Note the scenario that starts, and report it pending while an operation is a skeleton.

    Args:
        request: The test's request.
        feature: The feature file.
        scenario: The scenario, with its outline's values filled in.

    Raises:
        pytest.skip.Exception: An operation of the scenario's rows keeps its skeleton body.
    """
    path = Path(feature.filename).resolve().relative_to(FEATURES.resolve()).as_posix()
    rule = set() if scenario.rule is None else scenario.rule.tags
    tags = frozenset(scenario.tags | feature.tags | rule)
    lines = frozenset(step.line_number for step in scenario.steps)
    running = RunningScenario.from_tags(path, scenario.name, tags, lines)
    request.node.stash[_SCENARIO] = running
    reason = running.pending_reason()
    if reason is not None:
        pytest.skip(reason)


def pytest_bdd_before_step(request: pytest.FixtureRequest, step: ParsedStep) -> None:
    """Note the step that runs next, so that its definition can describe it to the binding.

    Args:
        request: The test's request.
        step: The step as pytest-bdd parsed it, its outline's values filled in.
    """
    callspec = getattr(request.node, "callspec", None)
    example = {} if callspec is None else callspec.params.get("_pytest_bdd_example", {})
    table = (
        None
        if step.datatable is None
        else tuple(tuple(map(str, row)) for row in step.datatable.raw())
    )
    parsed = GherkinStep(step.name, step.line_number, dict(example), table, step.docstring)
    request.node.stash[_STEP] = (Keyword(step.type), parsed)


@pytest.fixture
def scenario_world(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[ScenarioWorld]:
    """Open the use case's world in the test's own folder, and close it after the scenario.

    Args:
        request: The test's request.
        tmp_path: A folder of the test's own.

    Yields:
        The world that the use case's binding opens.
    """
    running = request.node.stash[_SCENARIO]
    with opener_of(running.package, running.use_case)(tmp_path) as world:
        yield world


def _run(request: pytest.FixtureRequest, world: ScenarioWorld) -> None:
    """Hand the step that runs to the world."""
    keyword, parsed = request.node.stash[_STEP]
    perform(world, request.node.stash[_SCENARIO].step(keyword, parsed))


@given(_ANY_TEXT)
def any_given(request: pytest.FixtureRequest, scenario_world: ScenarioWorld) -> None:
    """Arrange the state that a Given step states."""
    _run(request, scenario_world)


@when(_ANY_TEXT)
def any_when(request: pytest.FixtureRequest, scenario_world: ScenarioWorld) -> None:
    """Carry out the act that a When step states."""
    _run(request, scenario_world)


@then(_ANY_TEXT)
def any_then(request: pytest.FixtureRequest, scenario_world: ScenarioWorld) -> None:
    """Check what a Then step states."""
    _run(request, scenario_world)
