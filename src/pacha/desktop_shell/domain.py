"""The domain classes of the Desktop shell: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import datetime as dt
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import NoticeId, PersonId


@dataclass(frozen=True, slots=True)
class KeptUnits:
    """The class diagrams name this type without its fields.

    BackgroundTask uses it. The task that first needs its fields gives them.
    """


class BackgroundTask:
    """One unit of background work, with its kind, its state and the person who owns it.

    The list of background work lives in the Python core, in the Desktop shell's own file, and the
    window only shows the list (strike S12, D-1059).
    """

    kind: TaskKind
    state: TaskState
    kept: KeptUnits
    restart_reason: str | None
    person: PersonId

    def at_safe_point(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: cancel_task 3.
        """
        raise NotImplementedError

    def finished_units(self) -> KeptUnits:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: cancel_task 4 and dismiss_task 3.
        """
        raise NotImplementedError

    def set_state(self, state: TaskState) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: cancel_task 5, cancel_task 6, dismiss_task 4, retry_task 5, retry_task
        6, recover_background_work 6, recover_background_work 7 and download_new_version 5.
        """
        raise NotImplementedError

    def set_kept(self, units: KeptUnits) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: cancel_task 7 and dismiss_task 5.
        """
        raise NotImplementedError

    def is_heavy(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: retry_task 3.
        """
        raise NotImplementedError

    def event_since_stop(self) -> str | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: retry_task 7.
        """
        raise NotImplementedError

    def set_restart_reason(self, reason: str) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: retry_task 8.
        """
        raise NotImplementedError

    def is_network_task(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: recover_background_work 4.
        """
        raise NotImplementedError

    def access_still_allows(self, member: PersonId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: recover_background_work 5.
        """
        raise NotImplementedError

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

    def is_held(self) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: retry_task 4.
        """
        raise NotImplementedError


class Notice:
    """A notice for one person, who marks the notice read.

    The Desktop shell keeps the notices in its own file, and the window only shows them (strike S13,
    D-1059).
    """

    notice: NoticeId
    person: PersonId
    read: bool

    def set_read(self, *, read: bool) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: mark_notices_read 3.
        """
        raise NotImplementedError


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
