"""A scenario world that reports every scenario pending, for a use case with no binding yet.

A scenario turns from pending to running when the last operation of its rows gets a body, and it
then needs its use case's scenario binding (tests/acceptance/steps/scenario.py). When the
operation that ends the waiting belongs to one task and the binding to another, this world keeps
the suite honest in between: the scenario still reports pending, with the reason, instead of
failing for a file that nobody has written.
"""

import pytest

from tests.acceptance.steps.scenario import Step


class PendingWorld:
    """A world whose every step skips the scenario with a reason that starts with «pending:»."""

    def __init__(self, reason: str) -> None:
        """Keep the reason, which names what the scenario waits for.

        Args:
            reason: The words after «pending:», such as the binding that no task wrote yet.
        """
        self._reason = f"pending: {reason}"

    def given(self, step: Step) -> None:
        """Report the scenario pending."""
        del step  # No step runs.
        pytest.skip(self._reason)

    def when(self, step: Step) -> None:
        """Report the scenario pending."""
        del step  # No step runs.
        pytest.skip(self._reason)

    def then(self, step: Step) -> bool:
        """Report the scenario pending."""
        del step  # No step runs.
        pytest.skip(self._reason)

    def snapshot(self) -> bytes:
        """Give an empty digest, since the world keeps no state."""
        return b""
