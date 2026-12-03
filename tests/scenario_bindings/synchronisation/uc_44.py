"""The scenario binding of UC-44, Sign up: a placeholder until a task writes its scenario world.

Flow V3 of UC-44 started to run when ``list_storage_places`` got a body, since that is the only
operation that the design's map names for its steps (UC-46 main.1). Since task Q-S7, every
operation that the map names for the other flows has a body: ``sign_up``, the ten queries of the
sign-up screens, ``register_computer_key``, ``countersign_key_registration``,
``reject_key_registration``, ``update_person``, ``change_display_name`` and ``synchronise``. The
flows still need a scenario world of two or more computers over one cloud store, which shares
folders with an account and hands each computer's records to the others. Their contract tests
and unit tests check the operations, and this world reports each flow pending until that world
exists, since its claims are what the sign-up screen says and offers.
"""

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest

from tests.acceptance.steps.scenario import PENDING, Step


@contextlib.contextmanager
def open_world(folder: Path) -> Iterator["_PendingWorld"]:
    """Open a world whose every step reports pending.

    Args:
        folder: The scenario's own folder; the world keeps nothing in it.

    Yields:
        The world.
    """
    del folder  # The world holds no state, so it needs no folder.
    yield _PendingWorld()


class _PendingWorld:
    """A scenario world that arranges, acts and reads nothing, and reports each step pending."""

    def given(self, step: Step) -> NoReturn:
        """Report the scenario pending at its first Given step."""
        self._pending(step)

    def when(self, step: Step) -> NoReturn:
        """Report the scenario pending at its first When step."""
        self._pending(step)

    def then(self, step: Step) -> NoReturn:
        """Report the scenario pending at its first Then step."""
        self._pending(step)

    def snapshot(self) -> bytes:
        """Give the digest of a world that holds nothing."""
        return b""

    @staticmethod
    def _pending(step: Step) -> NoReturn:
        pytest.skip(
            f"{PENDING} UC-44 flow {step.flow} waits for its scenario world of several computers;"
            " its operations have bodies since task Q-S7"
        )
