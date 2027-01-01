"""How an export that runs on a thread of its own reports to the core's thread (UC-50 E2).

An export may take half an hour for a season of 14 GB, and the core's thread answers every call of
the local API one at a time. The export therefore runs apart (D-1055, D-1059), and its thread never
writes the list of background work: that list lives in the Desktop shell's file, which only the
core's thread may write. The thread hands each report back as a step, and the core's thread runs
the steps in the order handed back.

A cancel reaches the export through those steps. The core's thread learns of the cancel when it
runs a step that reports a unit, so the thread apart sees it at the next unit, not at once. That
delay is the safe point of UC-50 E2: the unit in hand ends whole.
"""

import threading
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from functools import partial
from typing import Final

from pacha.publication.exporting import ExportStopped
from pacha.publication.jobs import PlanSource
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.work import TaskProgress, ThreadApart

EXPORT_WORK: Final = "export"
"""The name under which the core lists the export's thread, so that only one export runs at a time.

Two exports at once would number the next version of a line from the same rows, and would write
one hidden folder at the destination, so the second waits for the first (UC-11 V2.2, E6; D-766)."""


@contextmanager
def closing_session(source: PlanSource) -> Iterator[ExitStack]:
    """Close the session of an export when the block ends, whatever ends it.

    The core's thread opens the session and the export's thread reads it, so each of the two holds
    it in such a block while it owns it. A retry that goes on from its kept plans has no session,
    and the block then closes nothing.

    Args:
        source: What the export takes its plans from.

    Yields:
        What the end of the block closes. The core's thread calls ``pop_all`` on it once the
        export's thread runs, and so leaves the session open for that thread to close.
    """
    with ExitStack() as closings:
        if isinstance(source, CopiedTables):
            closings.callback(source.close)
        yield closings


class ExportRun:
    """The reports of one export, handed from its thread apart to the core's thread."""

    def __init__(self, progress: TaskProgress, apart: ThreadApart) -> None:
        """Keep the export's report in the list and the way back to the core's thread.

        Args:
            progress: The export's report in the list of background work.
            apart: The way back from the export's thread to the core's thread.
        """
        self._progress = progress
        self._apart = apart
        self._cancelled = threading.Event()
        self._done = 0

    def set_total(self, units_total: int) -> None:
        """Tell the list how many units the export has to do, once it has counted them.

        Args:
            units_total: A unit is a file that leaves or a package built.
        """
        self._apart.hand_back(partial(self._set_total, units_total))

    @property
    def cancelled(self) -> bool:
        """Whether the coordinator cancelled the export, as an earlier report learned."""
        return self._cancelled.is_set()

    def one_more(self) -> None:
        """Report one more finished unit, and stop at this safe point when told to.

        Raises:
            ExportStopped: When the coordinator cancelled the export, as an earlier report
                learned, or PACHA is closing.
        """
        self._done += 1
        self._apart.hand_back(partial(self._advance, self._done))
        self.stop_when_asked()

    def stop_when_asked(self) -> None:
        """Stop at this safe point when the coordinator cancelled the export or PACHA is closing.

        Raises:
            ExportStopped: When an earlier report learned of the cancel, or PACHA is closing.
        """
        if self._cancelled.is_set() or self._apart.stopping:
            raise ExportStopped

    def stopped(self) -> None:
        """Tell the list that the export stopped at its safe point."""
        self._apart.hand_back(self._progress.stopped)

    def failed(self, reason: str) -> None:
        """Tell the list why the export failed.

        Args:
            reason: The text that the list shows, so the coordinator can fix it and export again.
        """
        self._apart.hand_back(partial(self._progress.fail, reason))

    def _set_total(self, units_total: int) -> None:
        """Run on the core's thread: give the units, never fewer than a resumed task has done."""
        self._progress.set_total(max(units_total, self._progress.progress.units_done))

    def _advance(self, done: int) -> None:
        """Run on the core's thread: report the units and keep the answer to the thread apart."""
        # A resumed task keeps its count, which no report may lower, while this run counts again
        # from its first file (UC-50 V2.2).
        if not self._progress.advance(max(done, self._progress.progress.units_done)):
            self._cancelled.set()
