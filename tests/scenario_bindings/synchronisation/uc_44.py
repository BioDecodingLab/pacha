"""The scenario binding of UC-44, Sign up: a placeholder that names the task each flow waits for.

Since task Q-S7, each of the 16 operations that the design's map names for the flows of UC-44
has a body: ``sign_up``, the ten queries of the sign-up screens, ``register_computer_key``,
``countersign_key_registration``, ``reject_key_registration``, ``change_display_name`` and
``get_required_version``. Their contract tests and unit tests check the operations. The flows
still need a scenario world of two or more computers over one cloud store, which shares folders
with an account and hands each computer's records to the others, since their claims are what the
sign-up screen says and offers. The following tasks bind them, each flow named by its title in
UC-44:

- Q-S7-WORLD builds that world and binds the main flow and V7, her computer's disk is not locked.
- Q-S7-JOIN binds V4, she already has a record and signs in on another computer; V5, PACHA finds
  the folders of several organisations; and V6, another organisation shares its folder later.
- Q-S7-REFUSE binds E2, her account matches no member; E3, the storage has no accounts; and E15,
  her key registration comes from an account that is not her contact.
- Q-S7-FOLDERS binds E5, the founding record carries no valid signature of its founder; and E12,
  no shared folder with a founding record matches her join code.
- Q-S7-NAMES binds E13, two members took the same display name, and orders the clash by the
  record series (D-933).
- SW2 binds the other flows.

Until each task lands, this world reports its flows pending and names the task.
"""

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Final, NoReturn

import pytest

from tests.acceptance.steps.scenario import PENDING, Step

# The task that binds each flow, as the planner split UC-44 (D-1114). A flow absent from the
# table waits for SW2, so a flow that the QA agent adds later still names a task.
_TASK_OF_FLOW: Final[dict[str, str]] = {
    "main": "Q-S7-WORLD",
    "V7": "Q-S7-WORLD",
    "V4": "Q-S7-JOIN",
    "V5": "Q-S7-JOIN",
    "V6": "Q-S7-JOIN",
    "E2": "Q-S7-REFUSE",
    "E3": "Q-S7-REFUSE",
    "E15": "Q-S7-REFUSE",
    "E5": "Q-S7-FOLDERS",
    "E12": "Q-S7-FOLDERS",
    "E13": "Q-S7-NAMES",
}
_OTHER_FLOWS_TASK: Final = "SW2"


def _task_of_flow(flow: str) -> str:
    """Name the task that binds a flow of UC-44.

    Args:
        flow: The flow of the scenario's tag, such as main or E13.

    Returns:
        The task's key on the board, such as Q-S7-JOIN.
    """
    return _TASK_OF_FLOW.get(flow, _OTHER_FLOWS_TASK)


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
            f"{PENDING} UC-44 flow {step.flow} waits for task {_task_of_flow(step.flow)}, which"
            " binds it in a world of several computers; its operations have bodies since task"
            " Q-S7"
        )
