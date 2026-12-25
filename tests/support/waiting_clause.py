"""A call that waits for the task that writes one clause of an operation already built.

The contract harness reports every test of a skeleton body pending. A built operation may also
gain a clause whose code belongs to a later task, and only the test of that clause must then
wait. Its binding gives the call ``WaitingArguments``. The harness still checks each precondition on
the state that the binding arranged, and the arguments end the test as pending when the harness
makes the call (tests/contracts/operations/contract.py, D-1114).
"""

from collections.abc import Iterator, KeysView, Mapping

import pytest

from tests.contracts.operations.contract import PENDING


class WaitingArguments(Mapping[str, object]):
    """The arguments of a call that no code answers yet: each can be read, and none is passed."""

    def __init__(self, arguments: Mapping[str, object], clause: str, task: str) -> None:
        """Keep the arguments and what the pending test says.

        Args:
            arguments: The operation's arguments by name, as the binding arranged them.
            clause: The clause that waits, such as Q5.
            task: The code of the task that writes the clause, such as A-INDIVIDUAL-RULE.
        """
        self._arguments = dict(arguments)
        self._reason = f"{PENDING} {clause} waits for the task {task}, which writes it"

    def __getitem__(self, name: str) -> object:
        """Give one argument, as the preconditions read it."""
        return self._arguments[name]

    def __iter__(self) -> Iterator[str]:
        """Go through the arguments' names."""
        return iter(self._arguments)

    def __len__(self) -> int:
        """Count the arguments."""
        return len(self._arguments)

    def keys(self) -> KeysView[str]:
        """Report the test pending, because a call with ``**`` asks for the names here."""
        pytest.skip(self._reason)
