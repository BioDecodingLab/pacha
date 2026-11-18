"""The contract binding of cancel_task: a running import, or a long run queued behind another.

Each world starts its tasks through the shell's own way to start them (D-1059). P1 holds for the
person who opened PACHA, since the view of the people that would read it is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.work import HardwareUse
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

if TYPE_CHECKING:
    from pacha.desktop_shell.domain import BackgroundTask

_NEVER_CANCELLED: Final = frozenset(
    {
        TaskKind.SYNCHRONISATION,
        TaskKind.FILE_ERASURE,
        TaskKind.MESSAGE_ERASURE,
        TaskKind.RECYCLE_BIN_EMPTYING,
        TaskKind.COPY_REMOVAL,
    }
)


class CancelWorld:
    """A shell with one task to cancel, read before and after the call."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the task."""
        self.shell = shell
        self.before: BackgroundTask | None = None

    def arrange(self, clause: Clause) -> Call:
        """Start a long run queued behind another for Q1, and a running import otherwise."""
        if clause.identifier == "Q1":
            self.shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
            task = self.shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN).task
        else:
            progress = self.shell.start(TaskKind.IMPORT, units=10)
            progress.advance(4)
            task = progress.task
        self.before = self.shell.task(task)
        self.shell.later()
        return Call(self.shell.service, {"member": self.shell.member, "task": task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state."""
        before = self.shell.called(call.arguments)
        return {
            "P1": call.arguments["member"] == self.shell.member,
            "P2": before.task == call.arguments["task"],
            "P3": before.state in {TaskState.RUNNING, TaskState.QUEUED}
            and before.kind not in _NEVER_CANCELLED,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2 against the task as it was before the call."""
        assert self.before is not None, "arrange runs before holds"
        after = self.shell.called(call.arguments)
        expected = TaskState.CANCELLED if self.before.at_safe_point() else TaskState.STOPPING
        return (
            result is None
            and {
                "Q1": after.state is expected,
                "Q2": after.kept == self.before.finished_units(),
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[CancelWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield CancelWorld(shell)
