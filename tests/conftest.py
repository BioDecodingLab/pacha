"""Settings that every test of the core shares: the Hypothesis profiles and the markers.

The pull-request checks run Hypothesis derandomised and without its example database, so
a check gives the same verdict on every run; the nightly run draws more examples and keeps
the database, so a rare failure shows and then repeats (D-1119).
"""

import os

import pytest
from hypothesis import settings

# No deadline: the node runs many tests at once, so a time limit per example would fail
# tests by chance, and the benchmarks measure time instead.
settings.register_profile("pr", derandomize=True, database=None, deadline=None)
settings.register_profile("nightly", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "pr"))

PRIVATE_DATA = "PACHA_PRIVATE_DATA"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip each test of the organisation's real files where their folder is unknown.

    Real files never enter the repository, so such a test reads them only through the
    folder that PACHA_PRIVATE_DATA names (D-1107).

    Args:
        items: The tests that pytest collected.
    """
    if os.environ.get(PRIVATE_DATA):
        return
    skip = pytest.mark.skip(reason=f"{PRIVATE_DATA} is not set")
    for item in items:
        if item.get_closest_marker("private_data"):
            item.add_marker(skip)
