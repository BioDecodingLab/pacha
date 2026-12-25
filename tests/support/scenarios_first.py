"""A pytest plugin that gives each test worker its share of the acceptance scenarios first.

With ``--dist worksteal``, pytest-xdist cuts the list of tests into one share per worker, and
each worker starts at the head of its share. A worker that has finished takes tests from the
tail of another worker's share. The scenarios under ``tests/acceptance/`` are the slowest tests,
and pytest-randomly shuffles the list, so a slow scenario could start last. In the merge queue's
check of 24 December 2026, one or two of 16 workers went on alone for 394 s that way. With the
scenarios at the heads, the quick tests at the tails fill the workers' last seconds (D-1114,
D-1119).

``tests/conftest.py`` loads the plugin for every run. The runs with ``--dist worksteal`` start
this way: the check «tests», the nightly run and ``tools/flow_coverage.py``. The runs on Windows
and macOS name no ``--dist``, so pytest-xdist hands their list out from its front in small
pieces. Not every worker then starts with a scenario, but the list still ends with quick tests.
"""

import os
from collections.abc import Sequence
from itertools import chain, islice
from typing import Final

import pytest

WORKER_COUNT_VARIABLE: Final = "PYTEST_XDIST_WORKER_COUNT"
"""The variable in which pytest-xdist tells each of its workers how many of them run."""


def scenarios_at_the_heads[Test](
    *, scenarios: Sequence[Test], others: Sequence[Test], workers: int
) -> list[Test]:
    """Order the tests so that the share of each worker begins with its scenarios.

    The workers take the scenarios in turn. Of 10 scenarios and 90 other tests, the first of
    four workers starts with the scenarios 1, 5 and 9 and goes on with 22 other tests.

    Args:
        scenarios: The acceptance scenarios, in the order of the run.
        others: Every other test, in the order of the run.
        workers: The number of test workers, at least one.

    Returns:
        Each given test once: the share of the first worker, then that of the second, and so on.
    """
    sizes = _share_sizes(len(scenarios) + len(others), workers)
    heads = [scenarios[worker::workers] for worker in range(workers)]
    # When the list holds fewer other tests than workers, a share can be one test shorter than its
    # head. Its last scenario then goes to a later share with room.
    without_room = [test for head, size in zip(heads, sizes, strict=True) for test in head[size:]]
    fillers = chain(without_room, others)
    order: list[Test] = []
    for head, size in zip(heads, sizes, strict=True):
        order += head[:size]
        order += islice(fillers, max(size - len(head), 0))
    return order


def _share_sizes(tests: int, workers: int) -> list[int]:
    """Give the number of tests in each worker's share, as pytest-xdist cuts the list.

    The scheduler of ``--dist worksteal`` hands each worker in turn the tests that are left,
    divided by the workers that are left and rounded down. Another cut here would put the
    scenarios beside the heads of the real shares.
    """
    sizes: list[int] = []
    left = tests
    for worker in range(workers):
        size = left // (workers - worker)
        sizes.append(size)
        left -= size
    return sizes


# The option -m takes tests out of the list in the same hook, and pytest-xdist cuts the list that
# stays. This hook therefore runs last, when the list is the one that pytest-xdist will cut.
@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Put the scenarios at the heads of the shares when several test workers run.

    pytest-xdist stops a run whose workers collected different lists, so the order depends on
    the list and on the number of workers alone.

    Args:
        config: pytest's configuration, which knows the root folder of the tests.
        items: The tests of the run, which the hook puts in their new order.
    """
    workers = int(os.environ.get(WORKER_COUNT_VARIABLE, "1"))
    if workers < 2:
        # One worker runs the whole list alone, so its order saves no time.
        return
    folder = config.rootpath / "tests" / "acceptance"
    scenarios: list[pytest.Item] = []
    others: list[pytest.Item] = []
    for item in items:
        group = scenarios if item.path.is_relative_to(folder) else others
        group.append(item)
    items[:] = scenarios_at_the_heads(scenarios=scenarios, others=others, workers=workers)
