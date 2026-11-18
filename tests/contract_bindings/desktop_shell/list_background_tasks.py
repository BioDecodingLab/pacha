"""The contract binding of list_background_tasks: her tasks, one waiting behind another person's.

The contract's result selects the tasks of her login and the queued tasks of every other person.
The field text of waits_for_other_person and UC-50 main.2 both say that a person sees only the
tasks started under her own login, and that her own task which waits behind another person's shows
only that it waits (D-936). This binding reads the list that way, as the docs page of the shell
says.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import BackgroundTask
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse
from tests.contracts.operations.contract import Call, Clause
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))


class ListTasksWorld:
    """A shell with three tasks of hers and two of another person's."""

    def __init__(self, shell: ShellSetup) -> None:
        """Keep the shell; ``arrange`` adds the tasks."""
        self.shell = shell
        self.mine: list[TaskId] = []
        self.behind_another: TaskId | None = None

    def arrange(self, clause: Clause) -> Call:
        """Start her import and upload, and her evaluation, which waits behind another's run."""
        del clause  # Every clause of the query reads the same list.
        self.mine.append(self.shell.start(TaskKind.IMPORT, units=10).task)
        self.mine.append(self.shell.start(TaskKind.UPLOAD, units=6).task)
        self.shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN, person=_OTHER)
        self.behind_another = self.shell.start(
            TaskKind.EVALUATION, hardware=HardwareUse.LONG_RUN
        ).task
        self.mine.append(self.behind_another)
        self.shell.start(TaskKind.IMPORT, person=_OTHER)
        return Call(self.shell.service, {"member": self.shell.member})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 for the person who opened PACHA; the view of the people is not filled yet."""
        assert precondition.identifier == "P1", precondition.identifier
        return call.arguments["member"] == self.shell.member

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: her tasks in the order they started, each as the file lists it."""
        del clause, call  # The one result clause reads the one list.
        assert isinstance(result, list)
        shown: list[BackgroundTask] = result
        return [task.task for task in shown] == self.mine and all(
            self._matches_the_file(task) for task in shown
        )

    def snapshot(self) -> bytes:
        """Digest the shell's file and the fakes."""
        return self.shell.snapshot()

    def _matches_the_file(self, task: BackgroundTask) -> bool:
        row = self.shell.task(task.task)
        waits = task.task == self.behind_another
        return (
            task.kind is row.kind
            and task.state is row.state
            and task.waits_for_other_person is waits
            and (task.units_done is None) is waits
            and (waits or task.units_done == row.progress.units_done)
            and (waits or task.units_total == row.progress.units_total)
            and (row.state is TaskState.QUEUED) is waits
        )


@contextmanager
def open_world(folder: Path) -> Iterator[ListTasksWorld]:
    """Open a world in the folder."""
    with shell_in(folder) as shell:
        yield ListTasksWorld(shell)
