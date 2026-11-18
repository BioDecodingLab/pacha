"""The contract binding of retry_task: a failed task, alone or behind a long run.

For Q1 a failed inference run waits behind a training run that holds the hardware; for Q2 an
anonymisation since the stop makes the import start again from the beginning (UC-50 V2.2). A
binding arranges one state per clause, so the other lanes of Q1 live in
tests/unit/desktop_shell/test_shell_commands.py. P1 holds for the person who opened PACHA, since
the view of the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import RestartReason, TaskKind, TaskState
from pacha.shared_kernel.work import HardwareUse
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in


class RetryWorld:
    """A shell with one failed task to retry, and the state the retry must reach."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the tasks."""
        self.shell = shell
        self.expected = TaskState.RUNNING

    def arrange(self, clause: Clause) -> Call:
        """Fail a task, behind a running long run for Q1, with an event since its stop for Q2."""
        if clause.identifier == "Q1":
            failed = self.shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
            failed.fail("the worker stopped")
            self.shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
            self.expected = TaskState.QUEUED
        else:
            failed = self.shell.start(units=10)
            failed.advance(6)
            failed.fail("the card was removed")
        if clause.identifier == "Q2":
            self.shell.readings.events[failed.task] = RestartReason.ANONYMISATION
        self.shell.later()
        return Call(self.shell.service, {"member": self.shell.member, "task": failed.task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state."""
        stopped = {TaskState.FAILED, TaskState.INTERRUPTED}
        return self.shell.meets(precondition.identifier, call.arguments, stopped)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1, the state, and Q2, the reason to start again."""
        after = self.shell.called(call.arguments)
        return (
            result is None
            and {
                "Q1": after.state is self.expected,
                "Q2": after.restart_reason is RestartReason.ANONYMISATION,
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[RetryWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield RetryWorld(shell)
