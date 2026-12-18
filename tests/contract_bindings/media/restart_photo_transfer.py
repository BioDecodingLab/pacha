"""The contract binding of restart_photo_transfer: a coordinator starts a cancelled upload again."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import PhotoTransferRow
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import TaskId
from tests.contract_bindings.media.repair_scene import open_scene
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import RestoreScene


class CancelledUploadWorld:
    """A world whose list of background work holds a cancelled upload."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene
        self.task: TaskId | None = None

    def arrange(self, clause: Clause) -> Call:
        """Start an upload and cancel it, then give the call."""
        del clause
        shell = self.scene.world.shell
        started = shell.start(TaskKind.UPLOAD)
        shell.service.cancel_task(shell.member, started.task)
        started.stopped()
        self.task = started.task
        return Call(self.scene.world.service, {"member": shell.member, "task": started.task})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the member, the task in the list, and a cancelled photo transfer."""
        shell = self.scene.world.shell
        standing = self.scene.world.ports.card_work.standing_of(self._task_of(call))
        return {
            "P1": call.arguments["member"] == shell.member,
            "P2": standing is not None,
            "P3": standing == (TaskKind.UPLOAD, TaskState.CANCELLED),
        }[precondition.identifier]

    def _task_of(self, call: Call) -> TaskId:
        """Give the task that the call names, which arrange made."""
        assert self.task is not None
        assert call.arguments["task"] == self.task
        return self.task

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: a record of the restart names the task and its status Running."""
        del clause
        with self.scene.world.own.bound():
            rows = list(
                PhotoTransferRow.select().where(PhotoTransferRow.task == str(self._task_of(call)))
            )
        return result is None and [row.status for row in rows] == [TaskState.RUNNING.value]

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[CancelledUploadWorld]:
    """Open a world in the folder."""
    with open_scene(folder) as scene:
        yield CancelledUploadWorld(scene)
