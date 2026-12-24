"""The domain classes of the Desktop shell: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).

The shell keeps a task's state twice: the state that the task's own source gave, a record or the
module that runs the task, and the change that a person's command made in the list. A replay of
the records rebuilds the first and never the second (the planner's ruling of 18 November 2026
under D-1114). ``shown_change`` chooses which of the two the list shows.
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import base64
import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, Self

from pydantic import Field

from pacha.desktop_shell.errors import UnreadableVersionRecordError
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    PendingItemKind,
    RestartReason,
    TaskAction,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    NoticeId,
    PersonId,
    TaskId,
)
from pacha.shared_kernel.work import HardwareUse, Progress

if TYPE_CHECKING:
    from pacha.desktop_shell.ports import ShellReadings

# The uploads and downloads of photos, the Epicollect fetches and the notary stamps go on by
# themselves after a restart, because they only wait on the network (UC-50 V3.1; D-571, D-572).
NETWORK_KINDS: Final = frozenset(
    {TaskKind.UPLOAD, TaskKind.DOWNLOAD, TaskKind.EPICOLLECT_FETCH, TaskKind.NOTARY_STAMP}
)

# One to three whole numbers of ASCII digits, such as «1», «1.1» or «1.1.2» (C24 of D-1066).
_VERSION_TEXT: Final = re.compile(r"[0-9]{1,6}(\.[0-9]{1,6}){0,2}")

# A file name of one part, so a record cannot send the download into another folder (D-1074).
_PACKAGE_NAME: Final = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"

_SHA256_HEX: Final = r"^[0-9a-f]{64}$"

LARGEST_RECORD: Final = 65_536
"""The largest version record PACHA reads, in bytes; the folder is shared, so a member may drop
any file into it."""

RECORD_FORMAT: Final = 1
"""The number of the form that a version record's file follows, which its first key names."""

_CHUNK: Final = 1_048_576
"""How many bytes the digest reads at once: one mebibyte keeps a large installer out of memory."""

SIGNED_PREFIX: Final = b"pacha-version-record\n"
"""The first bytes of the text that the release key signs for a version record (C50 of D-1075)."""

# A finished or cancelled task stays in the list for seven days (UC-50 main.2; D-573, D-816).
LISTED_FOR: Final = dt.timedelta(days=7)

# A task that is running or waiting can be cancelled, except a synchronisation and an erasure
# (UC-50 V1.1; D-576, D-956, D-957, D-968, D-970).
NOT_CANCELLABLE: Final = frozenset(
    {
        TaskKind.SYNCHRONISATION,
        TaskKind.FILE_ERASURE,
        TaskKind.MESSAGE_ERASURE,
        TaskKind.RECYCLE_BIN_EMPTYING,
        TaskKind.COPY_REMOVAL,
    }
)

# The photo transfers that a person may start again after a cancel (UC-50 V5; D-575, D-936).
PHOTO_TRANSFERS: Final = frozenset({TaskKind.UPLOAD, TaskKind.DOWNLOAD})

# The states of a task that ended. A later need may start such a task again from its first unit,
# while a task that runs or waits already serves it.
ENDED: Final = frozenset(
    {TaskState.FINISHED, TaskState.FAILED, TaskState.INTERRUPTED, TaskState.CANCELLED}
)

# Models and datasets ends a cancelled training run Failed with this reason, and the run keeps
# its last checkpoint for the seven days it stays listed (UC-50 V1.2; D-816).
CANCELLED_RUN_REASON: Final = "cancelada"

# The next sequence or doubt of the batch that a person holds comes before every other pending
# item (UC-51 main.2).
_HELD_BATCH_ITEMS: Final = frozenset(
    {PendingItemKind.BATCH_SEQUENCES_LEFT, PendingItemKind.REVIEW_BATCH_DOUBTS}
)

_RUNNING_OR_WAITING: Final = frozenset(
    {TaskState.RUNNING, TaskState.QUEUED, TaskState.WAITING_FOR_DAILY_LIMIT}
)
_STOPPED_BY_NOBODY: Final = frozenset({TaskState.FAILED, TaskState.INTERRUPTED})


@dataclass(frozen=True, slots=True)
class OutsideFacts:
    """What the module that runs a task knows about it, and the shell does not keep.

    For example, an upload of photos to Drive shows the days that its remaining bytes take at
    Drive's daily limit, which only Synchronisation and membership and Media can tell.

    Attributes:
        organisation: The name of the organisation the task works for, or None when the module
            names none.
        days_left_at_limit: For an upload of media, the days left at the storage's daily limit.
        room_on_this_computer: For an upload, the bytes its photos take on this computer until
            they are up.
    """

    organisation: str | None
    days_left_at_limit: float | None
    room_on_this_computer: int | None


@dataclass(frozen=True, slots=True)
class KeptUnits:
    """What a cancelled or dismissed task keeps: the whole units it had finished.

    For example, an archive import cancelled during its fourth card keeps its first three cards
    (UC-50 V1.2). The class diagrams name the type without its fields, so this task gives it the
    one field that every kind of task shares.

    Attributes:
        units: The whole units finished, from 0.
    """

    units: int

    def __post_init__(self) -> None:
        """Refuse a negative count.

        Raises:
            ValueError: When the count is negative.
        """
        if self.units < 0:
            message = f"a task keeps no negative count of units, not {self.units}"
            raise ValueError(message)


class TaskSource(StrEnum):
    """What lists a task: a record that a handler reads, or a module that starts the task here.

    A replay after a late record rebuilds only the tasks that records list (D-694).
    """

    RECORD = "Record"
    START = "Start"


@dataclass(frozen=True, slots=True)
class StateChange:
    """A task's state as one source set it, with what it keeps and the time it was set.

    Attributes:
        state: The task's state.
        kept: The whole units the task keeps.
        restart_reason: Why a retried task starts again from the beginning, or None.
        changed_at: When the source set the state, by PACHA's trusted time (D-371).
    """

    state: TaskState
    kept: KeptUnits
    restart_reason: RestartReason | None
    changed_at: dt.datetime


def shown_change(
    listed: StateChange, kept_change: StateChange | None, source: TaskSource
) -> StateChange:
    """Choose what the list shows: the person's change, unless the task's record set it later.

    A module that runs a task on this computer reports through the shell. Each report of an end
    or a resume clears the kept change, except that a resume keeps a cancel made after the
    retry. A report through ``advance`` keeps the change, so a cancelled task stays Stopping
    until its module stops. A kept change of a started task therefore always shows. The trusted
    time cannot order a change against a report, since it may stand still or step back by a
    second between the two (D-371).

    A record comes from any computer, so the trusted time orders it against the change, and the
    change shows at the same instant. For example, a person dismisses a failed training run at
    10:00, and the run's record that ends it Failed with the reason «cancelada» arrives stamped
    10:02, so the list shows the run Failed (UC-50 V4).

    Args:
        listed: The state that the task's record or its running module gave.
        kept_change: The change that a person's command made, or None.
        source: What lists the task.

    Returns:
        The state to show.
    """
    if kept_change is None:
        return listed
    if source is TaskSource.RECORD and listed.changed_at > kept_change.changed_at:
        return listed
    return kept_change


def next_thing_of(items: Iterable[dtos.PendingItem]) -> dtos.NextThing | None:
    """Choose the next thing to do from the pending items of one role.

    The next thing is the next sequence or doubt of the batch the person holds in that role.
    Otherwise it is the item with the nearest time limit, then the one that waited longest
    (UC-51 main.2). An item that names no subject cannot be the next thing, since the person has
    nothing to open. A count by stage cannot either: its subject names the stage, and the count
    asks nothing of her. For example, a coordinator whose items are two idle assignments of 14 and
    19 days and a group of late acts with no time limit sees the assignment of 19 days.

    Args:
        items: The role's pending items, in any order.

    Returns:
        The next thing, with no time estimate since an item holds none, or None when no item
        names something to open.
    """
    to_open = (
        item
        for item in items
        if item.subject is not None and item.kind is not PendingItemKind.WORK_BY_STAGE
    )
    chosen = min(to_open, key=_rank, default=None)
    if chosen is None or chosen.subject is None:
        return None
    return dtos.NextThing(
        kind=chosen.kind, subject=chosen.subject, remaining=chosen.count, estimated_time=None
    )


def _rank(item: dtos.PendingItem) -> tuple[bool, tuple[int, dt.datetime] | tuple[int], int]:
    """Rank a pending item; the smallest rank is the next thing to do (UC-51 main.2).

    The rank has three keys, compared in this order:

    1. The batch she holds, whose next sequence or doubt comes before every other item.
    2. The nearest time limit, with an item that has no limit last.
    3. The longest wait, so 19 days comes before 14 days and no wait comes last.

    A later key decides only between items that tie on the earlier ones. Two items that tie on
    all three keep the order of the view.
    """
    limit = (1,) if item.time_limit is None else (0, item.time_limit)
    return (item.kind not in _HELD_BATCH_ITEMS, limit, -(item.waited_days or 0))


class BackgroundTask:  # pylint: disable=too-many-instance-attributes  # The list shows each one (D-1059).
    """One unit of background work, with its kind, its state and the person who owns it.

    The list of background work lives in the Python core, in the Desktop shell's own file, and the
    window only shows the list (strike S12, D-1059).
    """

    task: TaskId
    kind: TaskKind
    state: TaskState
    kept: KeptUnits
    restart_reason: RestartReason | None
    person: PersonId
    hardware: HardwareUse
    started_at: dt.datetime
    changed_at: dt.datetime
    reported_at: dt.datetime
    progress: Progress
    result: str | None
    failure: str | None

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per attribute.
        self,
        task: TaskId,
        kind: TaskKind,
        person: PersonId,
        *,
        shown: StateChange,
        hardware: HardwareUse,
        started_at: dt.datetime,
        reported_at: dt.datetime,
        progress: Progress,
        result: str | None = None,
        failure: str | None = None,
    ) -> None:
        """Hold one listed task as the list shows it.

        Args:
            task: The task's identifier.
            kind: What the task does.
            person: The person whose act started the task.
            shown: The state that the list shows, from ``shown_change``.
            hardware: How the task uses the hardware that runs the models.
            started_at: When the task started, which gives its place in the queue (D-371).
            reported_at: When the task's source last reported on it, by trusted time; a
                person's command never moves it.
            progress: How far the task got.
            result: What the task produced, or None.
            failure: Why the task failed, or None.
        """
        self.task = task
        self.kind = kind
        self.person = person
        self.state = shown.state
        self.kept = shown.kept
        self.restart_reason = shown.restart_reason
        self.changed_at = shown.changed_at
        self.hardware = hardware
        self.started_at = started_at
        self.reported_at = reported_at
        self.progress = progress
        self.result = result
        self.failure = failure

    def at_safe_point(self) -> bool:
        """Tell whether the task can stop now without leaving a unit half done.

        A queued task has not begun, so it stops at once. A running task may be inside a unit,
        such as a file half copied, so it stops at its next safe point (UC-50 E2.1).

        Returns:
            True for a queued task.

        Steps that call it: cancel_task 3.
        """
        return self.state is TaskState.QUEUED

    def finished_units(self) -> KeptUnits:
        """Give the whole units the task finished, which a cancel or a dismissal keeps.

        Returns:
            The units done, as the task last reported them.

        Steps that call it: cancel_task 4 and dismiss_task 3.
        """
        return KeptUnits(self.progress.units_done)

    def set_state(self, state: TaskState) -> None:
        """Set the task's state.

        Args:
            state: The new state.

        Steps that call it: cancel_task 5, cancel_task 6, dismiss_task 4, retry_task 5, retry_task
        6, recover_background_work 6, recover_background_work 7 and download_new_version 5.
        """
        self.state = state

    def set_kept(self, units: KeptUnits) -> None:
        """Set the whole units that the task keeps.

        Args:
            units: The units kept.

        Steps that call it: cancel_task 7 and dismiss_task 5.
        """
        self.kept = units

    def is_heavy(self) -> bool:
        """Tell whether the task is a long run, which waits while another holds the hardware.

        A quick request runs ahead of the long runs, so it never waits (S7 of D-1061).

        Returns:
            True for a long run.

        Steps that call it: retry_task 3.
        """
        return self.hardware is HardwareUse.LONG_RUN

    def event_since_stop(self, readings: "ShellReadings") -> RestartReason | None:
        """Find the event since the task stopped that makes a retry start from the beginning.

        Such an event is an anonymisation, an access change, a blanked answer, an erased file or
        message, a change of the media choice or a mark not public (UC-50 V2.2). The modules
        that own those acts answer through ``readings``, since the shell holds none of them.

        The task stopped at its source's last report, such as an export's last file on Friday
        before the power failed. The recovery's change on Monday is no stop, so it never moves
        that time, and an anonymisation on Saturday still counts.

        Args:
            readings: What the other modules tell the shell.

        Returns:
            The event's reason, or None when the task may go on from where it stopped.

        Steps that call it: retry_task 7.
        """
        return readings.event_since(self.task, self.kind, self.reported_at)

    def set_restart_reason(self, reason: RestartReason) -> None:
        """Set why the retried task starts again from the beginning, and start its count again.

        The units done and the working time go back to 0 with the reason, so the module's
        first report counts from the first unit and the time left follows the new run alone.

        Args:
            reason: The event since the stop.

        Steps that call it: retry_task 8.
        """
        self.restart_reason = reason
        self.progress = Progress(0, self.progress.units_total, dt.timedelta(0))

    def is_network_task(self) -> bool:
        """Tell whether the task only waits on the network, so it goes on after a restart.

        Returns:
            True for an upload or a download of photos, an Epicollect fetch or a notary stamp.

        Steps that call it: recover_background_work 4.
        """
        return self.kind in NETWORK_KINDS

    def access_still_allows(self, member: PersonId, readings: "ShellReadings") -> bool:
        """Tell whether the person who opened PACHA may still run the task.

        The task must be hers, and she must still hold access, which Synchronisation and
        membership decides (UC-50 V3.1).

        Args:
            member: The person who opened PACHA.
            readings: What the other modules tell the shell.

        Returns:
            True when the task is hers and her access is in force.

        Steps that call it: recover_background_work 5.
        """
        return self.person == member and readings.access_in_force(member)

    @classmethod
    def create(
        cls,
        kind: TaskKind,
        person: PersonId,
        *,
        at: dt.datetime,
        task: TaskId | None = None,
    ) -> Self:
        """Create a task that waits, which its starter then sets to run.

        The class diagram gives ``create`` the kind and the person; the start time comes from
        PACHA's trusted clock, since the list orders tasks by it (D-371). The task has no unit
        to do known, no hardware use and nothing kept.

        Args:
            kind: What the task does.
            person: The person whose act started it.
            at: When the task starts, by PACHA's trusted time.
            task: The identifier that a later look names again to find the task, such as the
                one that a version's download keeps; a new one when None.

        Returns:
            The new task, Queued, with its own identifier.

        Steps that call it: download_new_version 4.
        """
        return cls(
            TaskId(uuid.uuid4()) if task is None else task,
            kind,
            person,
            shown=StateChange(TaskState.QUEUED, KeptUnits(0), None, at),
            hardware=HardwareUse.NONE,
            started_at=at,
            reported_at=at,
            progress=Progress(0, None, dt.timedelta(0)),
        )

    def is_cancelled_run(self) -> bool:
        """Tell whether the task is a training run that a cancel ended, with its checkpoint kept.

        Models and datasets ends such a run Failed with the reason «cancelada» (UC-50 V1.2;
        D-816), and the run is listed for seven days like any cancelled task.

        Returns:
            True for a training run that failed with that reason.
        """
        return (
            self.kind is TaskKind.TRAINING
            and self.state is TaskState.FAILED
            and self.failure == CANCELLED_RUN_REASON
        )

    def offered(self) -> frozenset[TaskAction]:
        """List what the person may do with the task now (UC-50 V1, V2, V4, V5).

        A task that is running or waiting can be cancelled, except a synchronisation and an
        erasure. A task that failed or was interrupted can be retried or dismissed, and a
        cancelled run of training is neither, since a new run starts from its checkpoint
        (UC-50 E1.2). A cancelled photo transfer can start again.

        UC-50 E1.2 also withholds Retry from a training run with a damaged checkpoint and from
        an evaluation that cannot continue. ``TaskProgress.fail`` carries only a text, so the
        shell cannot tell those failures apart and offers Retry after them. The point stays open
        until Models and datasets can report a failure that cannot continue.

        Returns:
            The actions, which may be none.
        """
        actions: set[TaskAction] = set()
        if self.state in _RUNNING_OR_WAITING and self.kind not in NOT_CANCELLABLE:
            actions.add(TaskAction.CANCEL)
        if self.state in _STOPPED_BY_NOBODY and not self.is_cancelled_run():
            actions |= {TaskAction.RETRY, TaskAction.DISMISS}
        if self.state is TaskState.CANCELLED and self.kind in PHOTO_TRANSFERS:
            actions.add(TaskAction.START_AGAIN)
        return frozenset(actions)

    def has_daily_reminder(self) -> bool:
        """Tell whether the daily reminder for a cancelled photo upload is on.

        A cancelled or dismissed upload stays listed, with a reminder each day, until its photos
        are in the cloud store (UC-50 V1.2, V4.2; D-936).

        Returns:
            True for a cancelled upload.
        """
        return self.kind is TaskKind.UPLOAD and self.state is TaskState.CANCELLED

    def listed_until(self) -> dt.datetime | None:
        """Give the instant the task leaves the list, or None while it stays.

        A finished or cancelled task stays seven days from its end. A task that failed or was
        interrupted stays until the person retries or dismisses it (D-573), and a cancelled
        upload until its photos are up (D-936).

        Returns:
            The instant, by PACHA's trusted time (D-371), or None.
        """
        leaves = self.state in {TaskState.FINISHED, TaskState.CANCELLED} or self.is_cancelled_run()
        if not leaves or self.has_daily_reminder():
            return None
        return self.changed_at + LISTED_FOR

    def describe(
        self, member: PersonId, readings: "ShellReadings", queue: "HardwareQueue"
    ) -> dtos.BackgroundTask:
        """Give the task as the list shows it to the person who owns it.

        A task of hers that waits behind a task of another person shows only that it waits, with
        no organisation, progress or result, since she must not learn what the other person runs
        (UC-50 main.2; D-936).

        Args:
            member: The person who opened PACHA.
            readings: What the other modules tell the shell, such as the organisation's name.
            queue: The queue of heavy tasks on this computer.

        Returns:
            The task's data structure for the window.
        """
        waits = self.state is TaskState.QUEUED and any(
            ahead.person != member for ahead in queue.ahead_of(self)
        )
        facts = OutsideFacts(None, None, None) if waits else readings.facts_of(self.task, self.kind)
        progress = None if waits else self.progress
        return dtos.BackgroundTask(
            task=self.task,
            kind=self.kind,
            organisation=facts.organisation,
            state=self.state,
            units_done=None if progress is None else progress.units_done,
            units_total=None if progress is None else progress.units_total,
            time_left=None if progress is None else progress.time_left,
            speed=None if progress is None else progress.speed,
            days_left_at_limit=facts.days_left_at_limit,
            room_on_this_computer=facts.room_on_this_computer,
            result=None if waits else self.result,
            failure=None if waits else self.failure,
            kept=None if waits else self._kept_text(),
            listed_until=None if waits else self.listed_until(),
            daily_reminder=not waits and self.has_daily_reminder(),
            waits_for_other_person=waits,
            restart_reason=None if waits else self.restart_reason,
            offered=self.offered(),
        )

    def _kept_text(self) -> str | None:
        # A cancelled run's checkpoint is the epochs that it finished, since the module's end
        # replaces the kept change (UC-50 V1.2; D-816).
        if self.is_cancelled_run():
            return str(self.progress.units_done)
        if self.state in {TaskState.CANCELLED, TaskState.STOPPING}:
            return str(self.kept.units)
        return None

    def hours_of_finished_work(self, readings: "ShellReadings") -> dt.timedelta:
        """Give the working time of the finished runs that cancelling an evaluation would discard.

        An evaluation discards together with itself the runs it already finished (UC-50 V1.1;
        UC-32 V2). Only Models and datasets knows which runs ended, so it answers through
        ``readings``. The task's own working time would add the run in progress, and an
        evaluation that continues from the last photo scored counts photos, never runs
        (UC-50 V3.1). No other kind of task throws finished runs away.

        Args:
            readings: What the other modules tell the shell.

        Returns:
            The working time, which is 0 for every other kind and before a first run ends.
        """
        if self.kind is not TaskKind.EVALUATION:
            return dt.timedelta(0)
        return readings.time_of_finished_runs(self.task)


class ProgressRecord:
    """The small record that a running training run writes after each epoch.

    Any computer of the organisation shows the run's progress from these records, and the class
    diagram gives the record no attributes yet (D-924; strike S12, D-1059).
    """


class HardwareQueue:
    """The queue of heavy tasks on this computer, in one instance (D-1059).

    A heavy task that starts again waits behind the tasks that hold the hardware while the queue is
    held (UC-50 V2.2; Object-Oriented Analysis and Design for Information Systems, §13.3.4).
    """

    def __init__(self, tasks: Iterable[BackgroundTask]) -> None:
        """Hold the listed tasks that use the hardware.

        Args:
            tasks: The listed tasks, of every kind.
        """
        self._tasks = tuple(task for task in tasks if task.hardware is not HardwareUse.NONE)

    def is_held(self) -> bool:
        """Tell whether a long run holds the hardware, running or stopping at its safe point.

        Returns:
            True while a long run holds it.

        Steps that call it: retry_task 4.
        """
        holding = {TaskState.RUNNING, TaskState.STOPPING}
        return any(task.is_heavy() and task.state in holding for task in self._tasks)

    def ahead_of(self, task: BackgroundTask) -> list[BackgroundTask]:
        """List the tasks that a waiting task goes behind, which hold the hardware or queue first.

        Args:
            task: The task.

        Returns:
            The tasks ahead, which is none for a task that does not wait.
        """
        if task.state is not TaskState.QUEUED:
            return []
        holding = {TaskState.RUNNING, TaskState.STOPPING}
        holders = [t for t in self._tasks if t.is_heavy() and t.state in holding]
        # The task came from its own read, so the queue finds it by identifier.
        before: list[BackgroundTask] = []
        for waiting in self.order():
            if waiting.task == task.task:
                break
            before.append(waiting)
        return holders + before

    def order(self) -> list[BackgroundTask]:
        """List the waiting tasks in the order the hardware takes them.

        A quick request goes before every long run, and the long runs keep their order of
        arrival, so a quick request never costs a long run its place (S7 of D-1061). Models and
        datasets reads this order and sends the next job sheet itself (D-1079).

        Returns:
            The queued tasks, quick requests first, each group by its start.
        """
        waiting = (task for task in self._tasks if task.state is TaskState.QUEUED)
        return sorted(waiting, key=lambda task: (task.is_heavy(), task.started_at, task.task))


# pylint: disable-next=too-many-instance-attributes  # The list shows every column of the notice's row.
class Notice:
    """A notice for one person, who marks the notice read.

    The Desktop shell keeps the notices in its own file, and the window only shows them (strike S13,
    D-1059).
    """

    notice: NoticeId
    person: PersonId
    read: bool
    kind: NoticeKind
    text: str | None
    raised_at: dt.datetime | None
    field: FieldOfASequenceId | None
    assignment: AssignmentId | None

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per attribute.
        self,
        notice: NoticeId,
        person: PersonId,
        kind: NoticeKind,
        *,
        read: bool,
        text: str | None = None,
        raised_at: dt.datetime | None = None,
        field: FieldOfASequenceId | None = None,
        assignment: AssignmentId | None = None,
    ) -> None:
        """Hold one notice as the list shows it.

        Args:
            notice: The notice's identifier.
            person: The person the notice is for.
            kind: What the notice tells.
            read: Whether she marked it read.
            text: What the notice names, such as the reason a record was refused.
            raised_at: When the notice arose, by PACHA's trusted time (D-371).
            field: The field of a sequence the notice names, or None.
            assignment: The assignment the notice names, or None.
        """
        self.notice = notice
        self.person = person
        self.kind = kind
        self.read = read
        self.text = text
        self.raised_at = raised_at
        self.field = field
        self.assignment = assignment

    def describe(self) -> dtos.Notice:
        """Give the notice as the window shows it.

        The reactions keep the field and the assignment that a notice names, and the list returns
        both. The shell's file keeps no reason of a closure yet, so the reason stays empty until
        the subscriber that raises a closing notice keeps it.

        Returns:
            The notice's data structure.
        """
        return dtos.Notice(
            kind=self.kind,
            reason=None,
            assignment=self.assignment,
            field=self.field,
            notice=self.notice,
            text=self.text,
            read=self.read,
            raised_at=self.raised_at,
        )

    def set_read(self, *, read: bool) -> None:
        """Mark the notice read or unread.

        Args:
            read: The new mark.

        Steps that call it: mark_notices_read 3.
        """
        self.read = read


@dataclass(frozen=True, slots=True, order=True)
class Version:
    """A version of PACHA: the whole numbers of its release tag, which order the versions.

    Semantic Versioning gives the numbers their meaning (C24 of D-1066). For example, version 1.1
    comes after 1.0.9 and equals 1.1.0. The text of a version shows its major and minor numbers,
    and its patch only when it is not 0.

    Attributes:
        major: The number that a release raises for a change that breaks what came before.
        minor: The number that a release raises for a new feature that breaks nothing.
        patch: The number that a release raises for a fix.
    """

    major: int
    minor: int = 0
    patch: int = 0

    def __post_init__(self) -> None:
        """Refuse a negative number, since a release tag holds whole numbers from 0.

        The constructor keeps the rule that every version must hold (C9 of D-1066).
        """
        if min(self.major, self.minor, self.patch) < 0:
            message = (
                f"a version holds no negative number, not {self.major}.{self.minor}.{self.patch}"
            )
            raise ValueError(message)

    @classmethod
    def parse(cls, text: str) -> Self:
        """Read a version from its dotted text.

        Args:
            text: One to three numbers of ASCII digits joined by dots, such as «1», «1.1» or
                «1.1.2». A tag with a pre-release part, such as «1.1.0-rc1», is no version that
                PACHA offers, since only a release is offered (C24 of D-1066).

        Returns:
            The version.

        Raises:
            ValueError: When the text is not one to three numbers joined by dots.
        """
        if _VERSION_TEXT.fullmatch(text) is None:
            message = f"«{text}» is not a version of one to three whole numbers joined by dots"
            raise ValueError(message)
        return cls(*(int(number) for number in text.split(".")))

    def __str__(self) -> str:
        """Show the version as «1.1», or as «1.1.2» when its patch is not 0."""
        numbers = [self.major, self.minor, self.patch]
        if self.patch == 0:
            numbers.pop()
        return ".".join(str(number) for number in numbers)


class _RecordFile(FrozenModel):
    """The form of a version record's file, which Pydantic checks in strict mode (D-1047)."""

    # A Literal takes no constant, so the literal below repeats RECORD_FORMAT (D-1097).
    format: Literal[1]
    version: str
    store_needs: str
    release_notes: str
    package: str = Field(pattern=_PACKAGE_NAME)
    size: int = Field(ge=1)
    digest: str = Field(pattern=_SHA256_HEX)
    signature: str


def digest_of(file: Path) -> str:
    """Compute the SHA-256 of a file, which the signed record names for its package.

    The release job signs this digest, and PACHA computes it again on the package that it
    downloaded, so one function serves both sides (C50 of D-1075).

    Args:
        file: The package.

    Returns:
        The digest in lower-case hexadecimal.
    """
    digest = hashlib.sha256()
    with file.open("rb") as content:
        while chunk := content.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class VersionRecord:
    """The record of a new version of PACHA that the shared folder holds.

    PACHA reads the record to learn what changed, downloads the version in the background, checks
    its signature and installs it at the next start. The release record of an export is another
    thing (D-1097). The class diagram gives the record no attributes, so these come from what the
    use cases show: the notes and the version needed (UC-10 V5.2, E6.1), and the package with the
    digest that the release key signs (C50 of D-1075).

    Attributes:
        version: The version that the record offers.
        store_needs: The oldest version that reads every record file of the folder once this
            version is out. A version that writes a new record format names itself here.
        release_notes: What changed, in the words of the release.
        package: The file name of the version's installer in the folder of releases.
        size: The installer's size in bytes, which the download reports as its units.
        digest: The installer's SHA-256, in lower-case hexadecimal.
        signature: The release key's signature over ``signed_text``.
    """

    version: Version
    store_needs: Version
    release_notes: str
    package: str
    size: int
    digest: str
    signature: bytes

    @classmethod
    def read(cls, content: bytes) -> Self:
        """Read a version record from the bytes of its file.

        Args:
            content: The file's bytes, a JSON object with the keys that the class lists.

        Returns:
            The record. Its signature is not checked yet: ``signed_text`` says what the key signs.

        Raises:
            UnreadableVersionRecordError: When the file does not follow that form.
        """
        if len(content) > LARGEST_RECORD:
            message = f"a version record of {len(content)} bytes is larger than {LARGEST_RECORD}"
            raise UnreadableVersionRecordError(message)
        try:
            file = _RecordFile.model_validate_json(content)
            return cls(
                Version.parse(file.version),
                Version.parse(file.store_needs),
                file.release_notes,
                file.package,
                file.size,
                file.digest,
                base64.b64decode(file.signature, validate=True),
            )
        except ValueError as unreadable:
            # Pydantic's error, a malformed version and base64's error are all ValueErrors, so
            # one message serves the three (D-1097).
            message = f"the file is no version record: {unreadable}"
            raise UnreadableVersionRecordError(message) from unreadable

    def signed_text(self) -> bytes:
        """Give the text that the release key signs: everything the record says but the signature.

        A prefix names the text's purpose, so a signature that the same key made over another
        kind of file, such as the training pack, never passes for a version record (C50 of D-1075).
        The keys come in alphabetical order and the JSON holds no spaces, so the one version
        record always has the one text.

        Returns:
            The text, in UTF-8.
        """
        body = {
            "digest": self.digest,
            "package": self.package,
            "release_notes": self.release_notes,
            "size": self.size,
            "store_needs": str(self.store_needs),
            "version": str(self.version),
        }
        text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return SIGNED_PREFIX + text.encode("utf-8")

    def file(self) -> bytes:
        """Write the record as the file that the folder of releases holds.

        The release job writes each record with this method, and ``read`` reads it back, so the
        form of the file lives in one place (D-1097).

        Returns:
            The file's bytes, a JSON object in UTF-8 with the keys that the class lists and the
            signature in base64.
        """
        body = {
            "format": RECORD_FORMAT,
            "version": str(self.version),
            "store_needs": str(self.store_needs),
            "release_notes": self.release_notes,
            "package": self.package,
            "size": self.size,
            "digest": self.digest,
            "signature": base64.b64encode(self.signature).decode("ascii"),
        }
        return json.dumps(body, ensure_ascii=False).encode("utf-8")


class MeasurementEvent:
    """One timing of the measurement log, which checks every quality attribute (IFR-10).

    The Desktop shell keeps the log in its own file, and the class diagram gives the event no
    attributes yet (D-1059).
    """
