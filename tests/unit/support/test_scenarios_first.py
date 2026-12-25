"""Tests of the plugin that starts each test worker with its share of the scenarios (D-1114)."""

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.support import scenarios_first
from tests.support.scenarios_first import (
    WORKER_COUNT_VARIABLE,
    pytest_collection_modifyitems,
    scenarios_at_the_heads,
)


@dataclass(frozen=True)
class Suite:
    """An invented suite, whose tests are numbered in the order of the run.

    Attributes:
        scenario_count: The number of its acceptance scenarios.
        other_count: The number of its other tests.
        workers: The number of test workers that run it.
    """

    scenario_count: int
    other_count: int
    workers: int

    @property
    def scenarios(self) -> list[str]:
        """The names of the scenarios, in the order of the run."""
        return [f"scenario {number}" for number in range(self.scenario_count)]

    @property
    def others(self) -> list[str]:
        """The names of the other tests, in the order of the run."""
        return [f"other {number}" for number in range(self.other_count)]

    def order(self) -> list[str]:
        """Give the order in which the plugin puts the suite's tests."""
        return scenarios_at_the_heads(
            scenarios=self.scenarios, others=self.others, workers=self.workers
        )

    def shares(self) -> list[list[str]]:
        """Cut the order into one share per worker, as pytest-xdist does.

        The shares differ by one test at most, and the shorter ones come first.
        """
        order = self.order()
        size, longer = divmod(len(order), self.workers)
        shares: list[list[str]] = []
        for worker in range(self.workers):
            end = size if worker < self.workers - longer else size + 1
            shares.append(order[:end])
            order = order[end:]
        return shares


suites = st.builds(
    Suite,
    scenario_count=st.integers(min_value=0, max_value=60),
    other_count=st.integers(min_value=0, max_value=60),
    workers=st.integers(min_value=1, max_value=24),
)
# Hypothesis may draw these three suites rarely, and each breaks a careless cut in its own way.
MORE_SCENARIOS_THAN_A_SHARE_HOLDS = Suite(scenario_count=7, other_count=0, workers=4)
FEWER_TESTS_THAN_WORKERS = Suite(scenario_count=1, other_count=2, workers=8)
NO_SCENARIO = Suite(scenario_count=0, other_count=9, workers=4)


@given(suite=suites)
@example(suite=MORE_SCENARIOS_THAN_A_SHARE_HOLDS)
@example(suite=FEWER_TESTS_THAN_WORKERS)
@example(suite=NO_SCENARIO)
def test_the_new_order_holds_each_test_once(suite: Suite) -> None:
    order = suite.order()

    assert sorted(order) == sorted(suite.scenarios + suite.others)


@given(suite=suites)
@example(suite=MORE_SCENARIOS_THAN_A_SHARE_HOLDS)
@example(suite=FEWER_TESTS_THAN_WORKERS)
@example(suite=NO_SCENARIO)
def test_the_other_tests_keep_their_order(suite: Suite) -> None:
    order = suite.order()

    assert [test for test in order if test in suite.others] == suite.others


@given(suite=suites)
@example(suite=MORE_SCENARIOS_THAN_A_SHARE_HOLDS)
@example(suite=FEWER_TESTS_THAN_WORKERS)
@example(suite=NO_SCENARIO)
def test_each_share_begins_with_the_scenarios_of_its_worker_in_their_order(suite: Suite) -> None:
    shares = suite.shares()

    for worker, share in enumerate(shares):
        dealt = suite.scenarios[worker :: suite.workers]
        assert share[: len(dealt)] == dealt[: len(share)]


def _order_after_the_hook(names: list[str]) -> list[str]:
    """Run the plugin's hook on the tests of the given paths, and give the paths in their new order.

    Args:
        names: The path of each test below the folder «tests», in the order of the run.
    """
    folder = Path("invented") / "tests"
    # The hook reads the root folder of the configuration and the path of each test alone.
    config = cast("pytest.Config", SimpleNamespace(rootpath=folder.parent))
    items = cast("list[pytest.Item]", [SimpleNamespace(path=folder / name) for name in names])
    pytest_collection_modifyitems(config, items)
    return [item.path.relative_to(folder).as_posix() for item in items]


@pytest.mark.parametrize("count", [None, "1"], ids=["no-worker", "one-worker"])
def test_a_run_without_several_workers_keeps_its_order(
    monkeypatch: pytest.MonkeyPatch, count: str | None
) -> None:
    # A test worker may run this test, so the variable of the run around it goes first.
    monkeypatch.delenv(WORKER_COUNT_VARIABLE, raising=False)
    if count is not None:
        monkeypatch.setenv(WORKER_COUNT_VARIABLE, count)
    shuffled = ["unit/a", "acceptance/steps/b"]

    order = _order_after_the_hook(shuffled)

    assert order == shuffled


def test_the_hook_moves_only_the_scenarios_and_keeps_the_order_of_each_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(WORKER_COUNT_VARIABLE, "2")
    shuffled = ["unit/b", "acceptance/steps/d", "unit/a", "acceptance/steps/c", "integration/e"]

    order = _order_after_the_hook(shuffled)

    first_share = ["acceptance/steps/d", "unit/b"]
    second_share = ["acceptance/steps/c", "unit/a", "integration/e"]
    assert order == first_share + second_share


def test_every_run_of_the_repositorys_tests_loads_the_plugin(pytestconfig: pytest.Config) -> None:
    # The plugin is no fixture that a test asks for, so a run without it would only be slower.
    assert pytestconfig.pluginmanager.has_plugin(scenarios_first.__name__)
