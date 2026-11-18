"""The scenario binding of UC-44, Sign up: a placeholder until the tasks of its queries build it.

Flow V3 of UC-44 started to run when ``list_storage_places`` got a body, since that is the only
operation that the design's map names for its steps (UC-46 main.1). ``sign_up`` has had a body
since task S6, yet every other flow also calls an operation that is still a skeleton, such as
``list_organisations_found`` (main, V5), ``get_sign_up_result`` (main, E2, V4) and
``register_computer_key`` (V4). This world therefore reports every step pending. Its claims
are what the sign-up screen says and offers, and no merged code makes them. The coder of the task
that guides a person through sign-up builds the first two operations and replaces this file with
the real binding; the task that registers a computer's key builds the third.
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
            f"{PENDING} UC-44 flow {step.flow} waits for list_organisations_found, "
            "get_sign_up_result and register_computer_key"
        )
