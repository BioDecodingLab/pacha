"""Which task of the list of background work brings the media of each take (UC-50 V1, V3, V5).

The core prepares the media of the takes after every exchange, about every five minutes, so each
run must read what the earlier ones left in the list. A download that failed, or that the core's
closing cut, goes on under its own task, so an outage of a day lists one download instead of
hundreds (D-572). A download that the person cancelled stays stopped until she starts it again,
and one that she dismissed after a failure counts as cancelled (UC-50 V1, V4; D-575, D-936).

Her restart is a ``PhotoTransfer`` record that names the cancelled task, and the restart counts
once that record arrives (D-370). The next run goes on with the same task and skips the photos
already here, so her list shows one download that counts every photo (UC-50 V5.2). For example,
a download of 120 photos that she cancelled at photo 40 goes on at photo 41.

Her list shows the task cancelled until a run goes on with it, so she may start it again twice,
and the two records may arrive with two exchanges. The run therefore takes every restart that she
made before it, each by its record, whether the record arrived or still waits. She can cancel the
task again only after the run took it. Her second cancel then holds when the later record arrives
and when a replay hands both over again (UC-50 V1.2; C52 of D-1079).
"""

import dataclasses
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.media.ports import MediaPorts
from pacha.media.records import RowHandler
from pacha.media.tables import TransferRestartRow
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import RecordId, TaskId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, ListedDownload

PHOTO_TRANSFER: Final = "PhotoTransfer"
"""Media's record of a transfer that its person started again, which names the task (UC-50 V5)."""


class PhotoTransferHandler:
    """Keeps the row of a restarted transfer, and notes the restart by its record.

    Every computer notes the restart, and only the one whose list holds the task reads it. An
    upload's restart leaves a note that no run of Media reads, since Synchronisation goes on with
    the uploads (pacha.synchronisation.transfer_restarts).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._rows = RowHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the transfer's row, then note the restart and whether it counts yet.

        The bus hands the record over as soon as the act writes it, so the note is here before the
        record arrives, and a run that goes on with the task takes the restart meanwhile. A record
        handed again keeps the mark that a run took it.

        Args:
            record: Media's record of the restart; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        self._rows.handle(record, arrival)
        # The arrival check refused the record, so it starts nothing and its body stays unread.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        restart = str(record.identifier)
        TransferRestartRow.insert(
            record=restart, task=str(record.body["task"]), counts=False, taken=False
        ).on_conflict_ignore().execute()
        if record.verdict is Verdict.COUNTS:
            counted = TransferRestartRow.update(counts=True)
            counted.where(TransferRestartRow.record == restart).execute()


@dataclasses.dataclass(frozen=True)
class ListedDownloads:
    """What the list of background work says about the downloads of the takes on this computer.

    Attributes:
        unfinished: The task to go on with, by the record of the take whose media it brings; a
            cancelled task that the person started again is one of them.
        stopped: The records of the takes whose download the person cancelled or dismissed and
            has not started again.
    """

    unfinished: Mapping[RecordId, TaskId]
    stopped: frozenset[RecordId]


def listed_downloads(own: OwnRows, ports: MediaPorts) -> ListedDownloads:
    """Read the downloads that have not finished, and end each cancel made between two runs.

    A person may cancel a download, or dismiss one that failed, while no run works on it. This
    read then is Media's safe point, which reports the task as cancelled (UC-50 E2). Until then
    her list shows a cancel as «Stopping» and a dismissal as cancelled, and
    ``restart_photo_transfer`` refuses both, because it asks what Media reported last. A task
    already reported as cancelled stays as it is, because the list keeps it for seven days after
    its last change (UC-50 V5).

    Args:
        own: Media's own file, which notes her restarts.
        ports: Media's ports to the list of background work.

    Returns:
        The downloads to go on with and the takes to leave alone.
    """
    unfinished: dict[RecordId, TaskId] = {}
    stopped: set[RecordId] = set()
    restarted = _restarted(own)
    for listed in ports.card_work.unfinished_downloads():
        # AssignmentMedia names the record of the take when it starts the task.
        record = RecordId(listed.works_on)
        if _goes_on(listed, restarted, ports):
            unfinished[record] = listed.task
            continue
        if listed.state is not TaskState.CANCELLED:
            ports.work.resume(listed.task).stopped()
        stopped.add(record)
    return ListedDownloads(unfinished, frozenset(stopped))


def stopped_takes(own: OwnRows, ports: MediaPorts) -> frozenset[RecordId]:
    """Read the takes whose download the person cancelled, and change nothing.

    ``listed_downloads`` reports a cancel to the list, which only a run may do. This read is also
    safe while a download goes on.

    Args:
        own: Media's own file, which notes her restarts.
        ports: Media's ports to the list of background work.

    Returns:
        The records of the takes that no run brings until she starts them again.
    """
    restarted = _restarted(own)
    return frozenset(
        RecordId(listed.works_on)
        for listed in ports.card_work.unfinished_downloads()
        if not _goes_on(listed, restarted, ports)
    )


def _goes_on(listed: ListedDownload, restarted: frozenset[TaskId], ports: MediaPorts) -> bool:
    """Tell whether a run goes on with a listed download (UC-50 V1, V5)."""
    if listed.state is TaskState.CANCELLED:
        return listed.task in restarted
    return not ports.work.is_cancelled(listed.task)


def _restarted(own: OwnRows) -> frozenset[TaskId]:
    """Read the tasks that the person started again and that no run has taken yet."""
    with own.bound():
        untaken = TransferRestartRow.select().where(
            TransferRestartRow.counts & ~TransferRestartRow.taken
        )
        # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
        return frozenset(TaskId(uuid.UUID(row.task)) for row in untaken)


def take_restarts(own: OwnRows, task: TaskId) -> None:
    """Note that a run goes on with a task, so no restart made until now starts it once more.

    Args:
        own: Media's own file, which notes the restarts.
        task: The task that runs again; one that nobody restarted changes nothing.
    """
    with own.transaction():
        TransferRestartRow.update(taken=True).where(TransferRestartRow.task == str(task)).execute()
