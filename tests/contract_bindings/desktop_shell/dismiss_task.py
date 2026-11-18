"""The contract binding of dismiss_task: an import that failed after three of its ten files.

P1 holds for the person who opened PACHA, since the view of the people that would read it is not
filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.desktop_shell.domain import KeptUnits
from pacha.shared_kernel.enumerations import TaskState
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in


class DismissWorld:
    """A shell with one failed import to dismiss."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the task."""
        self.shell = shell

    def arrange(self, clause: Clause) -> Call:
        """Fail an import after three files, whatever the clause."""
        del clause  # Every clause of dismiss_task applies to the same failed import.
        progress = self.shell.start(units=10)
        progress.advance(3)
        progress.fail("the card was removed")
        self.shell.later()
        return Call(self.shell.service, {"member": self.shell.member, "task": progress.task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state."""
        stopped = {TaskState.FAILED, TaskState.INTERRUPTED}
        return self.shell.meets(precondition.identifier, call.arguments, stopped)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2: cancelled, keeping the three files."""
        after = self.shell.called(call.arguments)
        return (
            result is None
            and {
                "Q1": after.state is TaskState.CANCELLED,
                "Q2": after.kept == KeptUnits(3),
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[DismissWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield DismissWorld(shell)
