"""The Desktop shell's lists, and the port through which the shell says that one changed.

The lists of background work, the queue of heavy tasks, the notices and the measurement log live
in the core, and the window only shows them (D-1059). When a list changes, the shell names it
through ``ListChanges``, and the local API pushes the name to the window over its WebSocket, so
the window reads the list again without asking every few seconds.
"""

from enum import StrEnum
from typing import Protocol


class ShellList(StrEnum):
    """The four lists that the Desktop shell keeps for the window (D-1059)."""

    BACKGROUND_TASKS = "background_tasks"
    HARDWARE_QUEUE = "hardware_queue"
    NOTICES = "notices"
    MEASUREMENT_EVENTS = "measurement_events"


class ListChanges(Protocol):
    """Takes the name of each list that changed, from any thread of the core."""

    def announce(self, changed: ShellList) -> None:
        """Say that a list changed, so every open window reads it again.

        Args:
            changed: The list that changed.
        """
