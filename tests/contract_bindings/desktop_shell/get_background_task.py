"""The contract binding of get_background_task: one import with half its files done.

The result's fields come from the task's row and its progress row, read again through the store.
P1 holds for the person who opened PACHA, since the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import BackgroundTask
from pacha.shared_kernel.enumerations import TaskKind
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in


class GetTaskWorld:
    """A shell with one import that has copied 6 of its 12 files in 12 minutes."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the task."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Start the import and report six files, whatever the clause."""
        del clause  # Every clause of the query reads the same task.
        progress = self.shell.start(TaskKind.IMPORT, units=12)
        self.shell.later(12)
        progress.advance(6)
        return Call(self.shell.service, {"member": self.shell.member, "task": progress.task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 and P2 in the arranged state."""
        if precondition.identifier == "P1":
            return call.arguments["member"] == self.shell.member
        return self.shell.called(call.arguments).person == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result against the task as the store lists it."""
        del clause  # The one result clause reads the one task.
        assert isinstance(result, BackgroundTask)
        row = self.shell.called(call.arguments)
        return (
            result.task == row.task
            and result.kind is row.kind
            and result.state is row.state
            and (result.units_done, result.units_total) == (6, 12)
            and result.time_left == row.progress.time_left
            and result.speed == row.progress.speed
            and not result.waits_for_other_person
            and result.restart_reason is None
            and result.offered == row.offered()
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[GetTaskWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield GetTaskWorld(shell)
