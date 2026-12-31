"""The names that the core sends the window, and the port through which it says them.

The lists of background work, the queue of heavy tasks, the notices and the measurement log live
in the core, and the window only shows them (D-1059). When a list changes, the shell names it
through ``ListChanges``, and the local API pushes the name to the window over its WebSocket, so
the window reads the list again without asking every few seconds. The core names the exchange
with the cloud store the same way, so the pill reads its standing again (UC-10, D-1114).
"""

from enum import StrEnum
from typing import Protocol


class ShellList(StrEnum):
    """The four lists that the Desktop shell keeps for the window, and the exchange (D-1059)."""

    BACKGROUND_TASKS = "background_tasks"
    HARDWARE_QUEUE = "hardware_queue"
    NOTICES = "notices"
    MEASUREMENT_EVENTS = "measurement_events"
    # No list of the shell: records entered the outbox, or an exchange started or ended, so the
    # window reads the exchange's standing again (UC-10, D-1114).
    EXCHANGE = "exchange"


class ListChanges(Protocol):
    """Takes the name of each thing that changed, from any thread of the core."""

    def announce(self, changed: ShellList) -> None:
        """Say that a list or the exchange changed, so every open window reads it again.

        Args:
            changed: The shell's list that changed, or ``EXCHANGE``.
        """
