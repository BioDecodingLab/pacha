"""The scenario binding of UC-44, Sign up: a world of several computers and the parts that bind it.

The world of uc_44_world.py opens Celia's computer, which founds the organisation, and the
computer of each person who signs up, all over one fake cloud store. Each part of the binding,
a module ``uc_44_<part>.py``, fills a table with the handlers of its flows; a task that binds
more flows adds its part's import and its table to ``_PARTS``. The following part exists:

- uc_44_invited binds the main flow and V7, her computer's disk is not locked.

Every other flow reports pending and names the task that binds it, each flow named by its title
in UC-44:

- Q-S7-JOIN binds V4, she already has a record and signs in on another computer; V5, PACHA finds
  the folders of several organisations; and V6, another organisation shares its folder later.
- Q-S7-REFUSE binds E2, her account matches no member; E3, the storage has no accounts; and E15,
  her key registration comes from an account that is not her contact.
- Q-S7-FOLDERS binds E5, the founding record carries no valid signature of its founder; and E12,
  no shared folder with a founding record matches her join code.
- Q-S7-NAMES binds E13, two members took the same display name, and orders the clash by the
  record series (D-933).
- SW2 binds the other flows.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from tests.scenario_bindings.synchronisation import uc_44_invited
from tests.scenario_bindings.synchronisation.uc_44_world import SignUpWorld, Steps

_PARTS: Final[tuple[Steps, ...]] = (uc_44_invited.INVITED,)
"""The tables of the parts of the binding."""

# The task that binds each flow that no part binds yet, as the planner split UC-44 (D-1114). A
# flow absent from the table waits for SW2, so a flow that the QA agent adds later still names a
# task.
_TASK_OF_FLOW: Final[dict[str, str]] = {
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
        flow: The flow of the scenario's tag, such as V4 or E13.

    Returns:
        The task's key on the board, such as Q-S7-JOIN.
    """
    return _TASK_OF_FLOW.get(flow, _OTHER_FLOWS_TASK)


@contextmanager
def open_world(folder: Path) -> Iterator[SignUpWorld]:
    """Open the world of one scenario of UC-44, and close its computers' files at the end.

    Args:
        folder: The scenario's own folder.

    Yields:
        The world, which opens each computer at its first use.
    """
    with SignUpWorld.open(folder, _PARTS, _task_of_flow) as world:
        yield world
