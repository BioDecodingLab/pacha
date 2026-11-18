"""The contract binding of recover_background_work: PACHA opens after a power cut.

The list holds the following tasks of the member, the person who opened PACHA:

- a running upload;
- a running import;
- an upload that she cancelled while it ran, which shows Stopping;
- an export that she cancelled while it ran, which shows Stopping;
- a running long run;
- a long run queued behind it;
- a finished import.

Another person's running upload completes the list. P1 holds for the member, since the view of
the people is not filled yet.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.work import HardwareUse
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))


class RecoverWorld:
    """A shell whose list PACHA's stop left half done, read before and after the call."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the tasks."""
        self.shell = shell
        self.before: list[BackgroundTask] = []

    def arrange(self, clause: Clause) -> Call:
        """List the eight tasks, whatever the clause."""
        del clause  # Every clause of recover_background_work reads the same list.
        self.shell.start(TaskKind.UPLOAD).advance(2)
        self.shell.start(TaskKind.IMPORT).advance(5)
        for kind in (TaskKind.UPLOAD, TaskKind.EXPORT):
            stopping = self.shell.start(kind)
            self.shell.service.cancel_task(self.shell.member, stopping.task)
        self.shell.start(TaskKind.UPLOAD, person=_OTHER)
        self.shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
        self.shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
        self.shell.start(TaskKind.IMPORT).finish("120 files")
        self.before = self._listed()
        self.shell.later()
        return Call(self.shell.service, {"member": self.shell.member})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 in the arranged state."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2 task by task against the list before the call."""
        after = {task.task: task.state for task in self._listed()}
        member = call.arguments["member"]
        unfinished = [t for t in self.before if t.state in {TaskState.RUNNING, TaskState.STOPPING}]
        goes_on = [t for t in unfinished if t.is_network_task() and t.person == member]
        stops = [t for t in unfinished if t not in goes_on]
        others = [t for t in self.before if t not in unfinished]
        return (
            result is None
            and self.shell.disk_lock.checks == 1
            and all(after[t.task] is t.state for t in others)
            and {
                "Q1": len(goes_on) == 2
                and all(after[t.task] is TaskState.RUNNING for t in goes_on),
                "Q2": len(stops) == 4
                and all(after[t.task] is TaskState.INTERRUPTED for t in stops),
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()

    def _listed(self) -> list[BackgroundTask]:
        return store.all_tasks(self.shell.own.connection)


@contextmanager
def open_world(folder: Path) -> Iterator[RecoverWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield RecoverWorld(shell)
