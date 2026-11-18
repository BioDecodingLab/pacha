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

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Self

from pacha.shared_kernel.enumerations import NoticeKind, RestartReason, TaskKind, TaskState
from pacha.shared_kernel.identifiers import NoticeId, PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse, Progress

if TYPE_CHECKING:
    from pacha.desktop_shell.ports import ShellReadings

# The uploads and downloads of photos, the Epicollect fetches and the notary stamps go on by
# themselves after a restart, because they only wait on the network (UC-50 V3.1; D-571, D-572).
NETWORK_KINDS: Final = frozenset(
    {TaskKind.UPLOAD, TaskKind.DOWNLOAD, TaskKind.EPICOLLECT_FETCH, TaskKind.NOTARY_STAMP}
)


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
    def create(cls, kind: TaskKind, person: PersonId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: download_new_version 4.
        """
        raise NotImplementedError

    def describe(self, member: PersonId) -> "BackgroundTask":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_background_task 3 and list_background_tasks 3.
        """
        raise NotImplementedError

    def hours_of_finished_work(self) -> dt.timedelta:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_cancel_warning 3.
        """
        raise NotImplementedError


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


class Notice:
    """A notice for one person, who marks the notice read.

    The Desktop shell keeps the notices in its own file, and the window only shows them (strike S13,
    D-1059).
    """

    notice: NoticeId
    person: PersonId
    read: bool
    kind: NoticeKind

    def __init__(self, notice: NoticeId, person: PersonId, kind: NoticeKind, *, read: bool) -> None:
        """Hold one notice as the list shows it.

        Args:
            notice: The notice's identifier.
            person: The person the notice is for.
            kind: What the notice tells.
            read: Whether she marked it read.
        """
        self.notice = notice
        self.person = person
        self.kind = kind
        self.read = read

    def set_read(self, *, read: bool) -> None:
        """Mark the notice read or unread.

        Args:
            read: The new mark.

        Steps that call it: mark_notices_read 3.
        """
        self.read = read


@dataclass(frozen=True, slots=True)
class VersionRecord:
    """The record of a new version of PACHA that the shared folder holds.

    PACHA reads the record to learn what changed, downloads the version in the background, checks
    its signature and installs it at the next start. The release record of an export is another
    thing (D-1097).
    """


class MeasurementEvent:
    """One timing of the measurement log, which checks every quality attribute (IFR-10).

    The Desktop shell keeps the log in its own file, and the class diagram gives the event no
    attributes yet (D-1059).
    """
