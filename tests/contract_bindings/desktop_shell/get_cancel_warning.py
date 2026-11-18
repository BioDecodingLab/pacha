"""The contract binding of get_cancel_warning: an evaluation with 6 of its 10 runs finished.

The six finished runs took six hours of work, which cancelling the evaluation throws away
(UC-50 V1.1; UC-32 V2). The evaluation reports once more an hour into its seventh run, and that
hour does not count. P1 holds for the person who opened PACHA, since the view of the people is
not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import CancelWarning
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.work import HardwareUse
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_FINISHED: Final = dt.timedelta(hours=6)


class WarningWorld:
    """A shell with a running evaluation that has finished six runs in six hours."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the evaluation."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Start the evaluation, report six runs and an hour of the seventh, whatever the clause."""
        del clause  # Every clause of the query reads the same evaluation.
        evaluation = self.shell.start(TaskKind.EVALUATION, units=10, hardware=HardwareUse.LONG_RUN)
        self.shell.later(6 * 60)
        evaluation.advance(6)
        self.shell.readings.finished_runs[evaluation.task] = _FINISHED
        # The module reports inside run 7, so the task's working time is seven hours.
        self.shell.later(60)
        evaluation.advance(6)
        return Call(self.shell.service, {"member": self.shell.member, "task": evaluation.task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state."""
        before = self.shell.called(call.arguments)
        return {
            "P1": call.arguments["member"] == self.shell.member,
            "P2": before.person == self.shell.member,
            "P3": before.state in {TaskState.RUNNING, TaskState.QUEUED},
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: the hours of the finished runs, or no warning when none finished."""
        del clause  # The one result clause reads the one evaluation.
        listed = self.shell.called(call.arguments)
        assert listed.progress.elapsed == dt.timedelta(hours=7), listed.progress.elapsed
        return result == CancelWarning(hours_thrown_away=_FINISHED)

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[WarningWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield WarningWorld(shell)
