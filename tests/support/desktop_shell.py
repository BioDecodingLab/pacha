"""A Desktop shell wired to its own file in a test's folder, with fakes for what it asks outside.

The contract bindings and the tests of the shell share it, so each test arranges tasks through
the shell's own way to start them and reads them as the list shows them (D-1059).
"""

import datetime as dt
import uuid
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.subscriber import RefusedActNotice, refusal_notice
from pacha.desktop_shell.tables import open_own_file
from pacha.desktop_shell.work import ShellTaskProgress, ShellWork
from pacha.shared_kernel.enumerations import DiskLockState, RestartReason, TaskKind, TaskState
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import NoticeId, PersonId, TaskId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.work import HardwareUse
from tests.support.bus import arrival
from tests.support.clock import FakeClock
from tests.support.records import sample_record


@dataclass
class FakeDiskLock:
    """A disk lock that counts its checks and finds the disk unlocked.

    Attributes:
        checks: How many times the shell checked the lock.
    """

    checks: int = 0

    def check_lock(self) -> DiskLockState:
        """Count the check.

        Returns:
            Always NotLocked.
        """
        self.checks += 1
        return DiskLockState.NOT_LOCKED


@dataclass
class FakeReadings:
    """What the other modules would tell the shell, as each test sets it.

    Attributes:
        allowed: The people whose access is in force.
        events: The event since its stop that each task's retry must name.
        asked: Each task that the shell asked about, with the instant it asked from.
    """

    allowed: set[PersonId] = field(default_factory=set)
    events: dict[TaskId, RestartReason] = field(default_factory=dict)
    asked: list[tuple[TaskId, dt.datetime]] = field(default_factory=list)

    def access_in_force(self, person: PersonId) -> bool:
        """Tell whether the test granted the person access."""
        return person in self.allowed

    def event_since(self, task: TaskId, kind: TaskKind, since: dt.datetime) -> RestartReason | None:
        """Keep the instant the shell asked from, and give the event that the test set."""
        del kind  # The fake answers by task alone.
        self.asked.append((task, since))
        return self.events.get(task)


class ShellSetup:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """The shell's service, its work and its fakes over one own file.

    Attributes:
        own: The shell's own file.
        clock: The trusted time, which a test moves by hand.
        member: The person who opened PACHA, whose access is in force.
        disk_lock: The fake disk lock.
        readings: The fake readings of the other modules.
        service: The shell's service.
        work: The shell's side of the kernel's way to start a task.
    """

    def __init__(self, own: OwnFile) -> None:
        """Wire the service and the work to the file and to fresh fakes.

        Args:
            own: The shell's own file, open for writing.
        """
        self.own = own
        self.clock = FakeClock()
        self.member = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))
        self.disk_lock = FakeDiskLock()
        self.readings = FakeReadings({self.member})
        self.service = DesktopShell(own, self.clock, self.disk_lock, self.readings)
        self._seconds = 0.0
        self.work = ShellWork(own, self.clock, counter=lambda: self._seconds)

    def later(self, minutes: int = 1) -> None:
        """Move the trusted time and the working counter forward."""
        self.clock.advance(dt.timedelta(minutes=minutes))
        self._seconds += 60.0 * minutes

    def start(
        self,
        kind: TaskKind = TaskKind.IMPORT,
        *,
        units: int = 10,
        hardware: HardwareUse = HardwareUse.NONE,
        person: PersonId | None = None,
    ) -> ShellTaskProgress:
        """Start a task of the member's, or of another person's, a minute after the last."""
        self.later()
        return self.work.start(kind, person or self.member, units, hardware)

    def task(self, task: TaskId) -> BackgroundTask:
        """Read a task as the list shows it."""
        found = store.find_task(self.own.connection, task)
        assert found is not None, f"the list holds no task {task}"
        return found

    def called(self, arguments: Mapping[str, object]) -> BackgroundTask:
        """Read the task that a call names, as the list shows it now."""
        task = arguments["task"]
        assert isinstance(task, uuid.UUID), f"a call names its task by TaskId, not {task!r}"
        return self.task(TaskId(task))

    def meets(
        self, precondition: str, arguments: Mapping[str, object], states: Collection[TaskState]
    ) -> bool:
        """Read P1, P2 and P3 of a command on one task, whose P3 asks for one of the states."""
        before = self.called(arguments)
        return {
            "P1": arguments["member"] == self.member,
            "P2": before.task == arguments["task"],
            "P3": before.state in states,
        }[precondition]

    def refused_notice(self, minute: int, person: PersonId | None = None) -> NoticeId:
        """List the notice of a refused record of the member's, as the subscriber does."""
        record = sample_record(number=minute).model_copy(update={"author": person or self.member})
        arrived = arrival(record, minute, Verdict.NOT_COUNTED)
        with self.own.transaction():
            RefusedActNotice(self.own).handle(arrived.record, arrived.key)
        return refusal_notice(arrived.record)

    def snapshot(self) -> bytes:
        """Digest the shell's file and what the fakes kept."""
        return f"{database_digest(self.own.connection)}|{self.disk_lock.checks}".encode()


@contextmanager
def shell_in(folder: Path) -> Iterator[ShellSetup]:
    """Open the shell's file in the folder and close it at the end of the with block."""
    with open_own_file(folder) as own:
        yield ShellSetup(own)
