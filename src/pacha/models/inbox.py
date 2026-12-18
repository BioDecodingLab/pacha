"""Hands the worker's results from its thread to the core's thread.

The worker answers on a thread of its own, and only the core's thread may use the outbox, the bus
and the module's file (S10 of D-1061). Each line of the module that sends jobs therefore queues
every result as it arrives and drains the queue on the core's thread, as ``CardClassifications``
does for runs (D-1058).
"""

import queue
from collections.abc import Iterator

from pacha.models.worker_messages import FromWorker


class Inbox:
    """A queue of the worker's results, filled on one thread and drained on another."""

    def __init__(self) -> None:
        """Start with no result waiting."""
        self._results: queue.SimpleQueue[FromWorker] = queue.SimpleQueue()

    def put(self, message: FromWorker) -> None:
        """Queue one result; safe to call from the worker's thread.

        Args:
            message: The result.
        """
        self._results.put(message)

    def drain(self) -> Iterator[FromWorker]:
        """Give each queued result in the order it arrived, until none waits.

        Yields:
            The results that waited when the drain reached them; one that arrives during the drain
            comes too, and the drain ends at the first moment the queue is empty.
        """
        while True:
            try:
                yield self._results.get_nowait()
            except queue.Empty:
                return
