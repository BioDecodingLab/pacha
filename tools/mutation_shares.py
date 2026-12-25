"""Split the tests of the mutation step into shares that its workers run at once (D-1119).

tools/mutation_run.py times the tests and proves them clean in these shares. The split lies in a
module of its own because the pull-request checks test it, and they install no mutmut.
"""

from collections.abc import Collection
from typing import Final

SHARES_PER_WORKER: Final = 8
"""How many shares each worker takes on average.

One scenario may last minutes and most tests a tenth of a second, so a single share per worker
would leave the others waiting for the slowest. With eight, a worker that ends early takes the
next share, while pytest still starts only a hundred times or so.
"""


def split_into_shares(tests: Collection[str], workers: int) -> list[list[str]]:
    """Deal the tests out to shares, each parametrized test as a whole.

    A share names a parametrized test without its cases, and pytest then runs them all. pytest
    finds no case that Schemathesis generates by the case's own name, and one unknown name stops
    the whole run.

    Args:
        tests: The node ids of the tests, such as ``tests/test_rule.py::test_points[two votes]``.
        workers: How many workers run the shares at once.

    Returns:
        The shares. Each test lies in exactly one, and none is empty, because pytest reads an
        empty list of tests as the whole selection.

    Raises:
        ValueError: There is no test to split, or no worker to run a share.
    """
    if not tests or workers < 1:
        message = f"cannot split {len(tests)} tests among {workers} workers"
        raise ValueError(message)
    # Neighbours in name often last as long as each other, so they go to different shares.
    ordered = sorted({name.partition("[")[0] for name in tests})
    count = min(len(ordered), workers * SHARES_PER_WORKER)
    return [ordered[first::count] for first in range(count)]
