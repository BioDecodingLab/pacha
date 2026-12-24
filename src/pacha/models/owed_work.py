"""What the three lines of the models worker share when a write is refused or their work must wait.

The runs, the filled boxes and the checks of reference photos each look for owed work after every
call of the window (pacha.local_api.model_lines). Such a look may meet a locked file, a subscriber
that fails, or a model whose files have not arrived. The parts of this module keep those cases from
repeating a job, a signed record or a line of the log, so each line states only its own rules (C15
of D-1066).
"""

import enum
import logging
from collections.abc import Callable, Collection, Hashable, Iterable
from typing import Final

from pacha.models.ports import Outbox
from pacha.shared_kernel.records import Record

_LOG: Final = logging.getLogger(__name__)


class TakenMarks[Row: Hashable]:
    """Marks owed rows as taken, and remembers each row whose mark the module's file refused.

    A line marks a row once its job is out. Another program may lock the file at that moment, and
    the row that still reads owed would send its job again at the next look. The memory lasts until
    the file takes the mark, so a row sends one job however long the lock holds (D-577, D-833).
    """

    def __init__(self, write: Callable[[Collection[Row]], None]) -> None:
        """Start with no refused mark.

        Args:
            write: Writes the marks of some rows in one transaction, and raises when the file
                refuses them.
        """
        self._write = write
        self._unmarked: set[Row] = set()

    def take(self, rows: Iterable[Row]) -> None:
        """Mark rows whose job is out, or that need none, with those that the file refused before.

        The error of a refused write reaches the caller, whose look then sends no other job that
        it could not mark either.

        Args:
            rows: The rows.
        """
        self._unmarked.update(rows)
        self.repeat_refused()

    def repeat_refused(self) -> None:
        """Write the marks that the file refused so far; a look calls it before it reads the rows.

        The call costs nothing while no mark is refused, and it raises the error of the file while
        the file still refuses them.
        """
        if self._unmarked:
            self._write(self._unmarked)
            self._unmarked.clear()

    def owe_again(self, row: Row) -> None:
        """Forget the refused mark of a row that needs another job, so no later look writes it.

        Args:
            row: The row.
        """
        self._unmarked.discard(row)


class WaitCause(enum.Enum):
    """What keeps all the owed work of a line waiting."""

    MODEL_FILES = enum.auto()
    WORKER = enum.auto()


class WaitLog[Cause: Hashable]:
    """Tells the log once of each cause that keeps work waiting, until that cause ends.

    The weights of a model may take days to arrive, and a look follows each call of the window. One
    line for each look would push the refused acts out of the log (QA-5).
    """

    def __init__(self, log: logging.Logger) -> None:
        """Start with no cause to wait.

        Args:
            log: The log of the line whose work waits.
        """
        self._log = log
        self._told: set[Cause] = set()

    def waits(self, cause: Cause, level: int, message: str, *facts: object) -> None:
        """Tell the log why work waits, unless it heard of the cause since the cause began.

        Args:
            cause: What the work waits for.
            level: The level of the line in the log.
            message: The line, with one placeholder for each fact.
            *facts: What the placeholders stand for.
        """
        if cause not in self._told:
            self._log.log(level, message, *facts)
        self._told.add(cause)

    def ended(self, cause: Cause) -> None:
        """Note that nothing waits for a cause any more, so the log hears of its return.

        Args:
            cause: The cause, whether or not anything waited for it.
        """
        self._told.discard(cause)


def append_act(outbox: Outbox, subject: str, *records: Record) -> bool:
    """Append the records of one act, and go on when a subscriber fails to take them.

    The outbox holds the records before the bus hands them on, and the bus hands them again at its
    next catch-up. The act therefore stands. A caller that stopped here would leave a run that its
    record shows Running with no worker, or would sign the same act again (D-265, D-577, D-1056).

    Args:
        outbox: The outbox.
        subject: What the records tell of, as the log names it.
        *records: The records of the act.

    Returns:
        Whether every subscriber took them, so whether the module's file shows the act by now.
    """
    try:
        outbox.append(*records)
    except ExceptionGroup as failures:
        names = ", ".join(type(failure).__name__ for failure in failures.exceptions)
        _LOG.warning("A subscriber did not take the records of %s: %s", subject, names)
        return False
    return True
