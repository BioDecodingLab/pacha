"""A Desktop shell wired to its own file in a test's folder, with fakes for what it asks outside.

The contract bindings and the tests of the shell share it, so each test arranges tasks through
the shell's own way to start them and reads them as the list shows them (D-1059).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask, OutsideFacts, Version
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.subscriber import RefusedActNotice, refusal_notice
from pacha.desktop_shell.tables import open_own_file
from pacha.desktop_shell.work import ShellTaskProgress, ShellWork
from pacha.local_api.pending_work import PendingWorkOfOwners
from pacha.shared_kernel.dtos import PendingItem, SearchMatch
from pacha.shared_kernel.enumerations import (
    DiskLockState,
    NoticeKind,
    RestartReason,
    Role,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import Module, OwnFile, database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    NoticeId,
    PersonId,
    TaskId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.views import OwnerFile, PendingWorkView, PeopleView, SearchView
from pacha.shared_kernel.work import HardwareUse
from tests.support.bus import arrival, stamp_at
from tests.support.clock import FakeClock
from tests.support.records import sample_record
from tests.support.releases import RUNNING, FakeReleases

# Every invented person of the scenarios has one identifier on every computer.
_NOTICES = uuid.UUID("6e1f2a40-5b3c-4d97-8a10-9c2b7d4e5f61")
_CAST = uuid.UUID("a1b2c3d4-0000-4000-8000-00000000cafe")


def person_named(name: str) -> PersonId:
    """Give the same identifier to the same invented person in every test."""
    return PersonId(uuid.uuid5(_CAST, name))


@dataclass
class FakeDiskLock:
    """A disk lock that counts its checks and finds the disk in the state the test set.

    Attributes:
        checks: How many times the shell checked the lock.
        found: The state that every check finds; unlocked unless the test sets another.
        on_check: Called at each check before it answers, so a test can note what the shell
            lists at that moment; None when the test notes nothing.
    """

    checks: int = 0
    found: DiskLockState = DiskLockState.NOT_LOCKED
    on_check: Callable[[], None] | None = None

    def check_lock(self) -> DiskLockState:
        """Run the test's hook, count the check and give the state the test set.

        Returns:
            The state in ``found``.
        """
        if self.on_check is not None:
            self.on_check()
        self.checks += 1
        return self.found


@dataclass
class FakeReadings:
    """What the other modules would tell the shell, as each test sets it.

    Attributes:
        allowed: The people whose access is in force.
        events: The event since its stop that each task's retry must name.
        facts: What the module that runs each task tells about it; none for a task not listed.
        finished_runs: The working time of the runs that Models and datasets finished for each
            evaluation; none for an evaluation that finished no run.
        asked: Each task that the shell asked about, with the instant it asked from.
    """

    allowed: set[PersonId] = field(default_factory=set)
    events: dict[TaskId, RestartReason] = field(default_factory=dict)
    facts: dict[TaskId, OutsideFacts] = field(default_factory=dict)
    finished_runs: dict[TaskId, dt.timedelta] = field(default_factory=dict)
    asked: list[tuple[TaskId, dt.datetime]] = field(default_factory=list)

    def access_in_force(self, person: PersonId) -> bool:
        """Tell whether the test granted the person access."""
        return person in self.allowed

    def event_since(self, task: TaskId, kind: TaskKind, since: dt.datetime) -> RestartReason | None:
        """Keep the instant the shell asked from, and give the event that the test set."""
        del kind  # The fake answers by task alone.
        self.asked.append((task, since))
        return self.events.get(task)

    def facts_of(self, task: TaskId, kind: TaskKind) -> OutsideFacts:
        """Give the facts that the test set for the task, and none for any other."""
        del kind  # The fake answers by task alone.
        return self.facts.get(task, OutsideFacts(None, None, None))

    def time_of_finished_runs(self, evaluation: TaskId) -> dt.timedelta:
        """Give the time that the test set for the evaluation, and none for any other."""
        return self.finished_runs.get(evaluation, dt.timedelta(0))


class FakePeople(PeopleView):  # pylint: disable=abstract-method  # The fake answers the one call the shell makes.
    """The view of the people, with the roles in force that a test sets.

    Attributes:
        roles: The roles that every person holds in force.
    """

    def __init__(self, roles: set[Role]) -> None:
        """Keep the roles; no file and no clock is read, since the fake answers from memory."""
        super().__init__(OwnerFile(Path("people.sqlite3")), FakeClock())
        self.roles = roles

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that the test set, whoever the person is."""
        del person  # The fake holds one set of roles.
        return set(self.roles)


class FakePendingWork(PendingWorkView):
    """The view of the waiting work, with the items that a test sets for each role.

    Attributes:
        items: The pending items of each role, in the order to work them.
        asked: Each role the shell asked about, in order.
    """

    def __init__(self, items: dict[Role, list[PendingItem]] | None = None) -> None:
        """Keep the items; no file is read, since the fake answers from memory."""
        super().__init__(OwnerFile(Path("pending-work.sqlite3")))
        self.items = items or {}
        self.asked: list[Role] = []

    def pending_of(self, member: PersonId, role: Role) -> list[PendingItem]:
        """Give the items that the test set for the role."""
        del member  # The fake holds one person's items.
        self.asked.append(role)
        return list(self.items.get(role, []))


class FakeSearch(SearchView):
    """The view of the searchable names, with the items that a test sets and who may see each.

    Attributes:
        visible: Each item with the roles that let a person find it.
        asked: Each call as the name part and the roles that came with it.
    """

    def __init__(self, visible: list[tuple[SearchMatch, frozenset[Role]]] | None = None) -> None:
        """Keep the items; no file is read, since the fake answers from memory."""
        super().__init__(OwnerFile(Path("search.sqlite3")))
        self.visible = visible or []
        self.asked: list[tuple[str, frozenset[Role]]] = []

    def names_containing(self, name_part: str, roles: set[Role]) -> list[SearchMatch]:
        """Give the items whose name holds the part and that one of the roles lets her find."""
        self.asked.append((name_part, frozenset(roles)))
        return [
            match for match, seen_by in self.visible if name_part in match.name and seen_by & roles
        ]


@dataclass
class FakeViews:
    """The three views that the shell reads, as fakes that a test fills.

    Attributes:
        people: The view of the roles in force.
        pending_work: The view of the waiting work.
        search: The view of the searchable names.
    """

    people: FakePeople = field(default_factory=lambda: FakePeople({Role.COORDINATOR}))
    pending_work: FakePendingWork = field(default_factory=FakePendingWork)
    search: FakeSearch = field(default_factory=FakeSearch)


class ShellSetup:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """The shell's service, its work and its fakes over one own file.

    Attributes:
        own: The shell's own file.
        clock: The trusted time, which a test moves by hand.
        member: The person who opened PACHA, whose access is in force.
        disk_lock: The fake disk lock.
        readings: The fake readings of the other modules.
        views: The fake views of the people, the waiting work and the searchable names.
        releases: The fake folder of releases, release key and outbox of the offer of a version.
        service: The shell's service.
        work: The shell's side of the kernel's way to start a task.
    """

    def __init__(
        self,
        own: OwnFile,
        running: Version = RUNNING,
        *,
        clock: FakeClock | None = None,
        disk_lock: FakeDiskLock | None = None,
    ) -> None:
        """Wire the service and the work to the file and to fresh fakes.

        Args:
            own: The shell's own file, open for writing.
            running: The version of PACHA that runs.
            clock: The trusted clock, which a restart of the computer keeps (D-371); a new
                clock at its first instant when None.
            disk_lock: The disk lock, such as one that notes what the list shows at each
                check; a fake that counts its checks when None.
        """
        self.own = own
        self.clock = FakeClock() if clock is None else clock
        self.member = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))
        self.disk_lock = FakeDiskLock() if disk_lock is None else disk_lock
        self.readings = FakeReadings({self.member})
        self.views = FakeViews()
        self.releases = FakeReleases(version=running)
        self.service = self._service_over(self.releases.parts())
        self._seconds = 0.0
        self.work = ShellWork(own, self.clock, counter=lambda: self._seconds)

    def use_releases(self, releases: Releases) -> None:
        """Serve the three operations on a new version from other parts, such as real ones.

        The shell's file and the rest of its fakes stay as they are, as at a restart of PACHA
        over the same data folder.

        Args:
            releases: The parts that the shell then offers and downloads a version with.
        """
        self.service = self._service_over(releases)

    def launch_again(self) -> None:
        """Open the shell again over the same file, as the start after a power cut does.

        The new launch started none of the tasks that the file lists, so the recovery takes them
        for work of the last launch (UC-50 V3.1).
        """
        self.work = ShellWork(self.own, self.clock, counter=lambda: self._seconds)
        self.service = self._service_over(self.releases.parts(), self.work.goes_on_here)

    def home_over(self, folder: Path) -> DesktopShell:
        """Give the shell of a computer whose home reads the real files of its data folder.

        The shell's own file and the rest of its fakes stay as they are, so the home shows the
        notices of this shell beside the work that the owners' files hold.

        Args:
            folder: The data folder, with the file of every module that the home reads.

        Returns:
            The shell, whose roles in force come from Synchronisation's file (D-1057).
        """
        people = PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION), self.clock)
        return DesktopShell(
            self.own,
            self.clock,
            self.disk_lock,
            self.readings,
            people=people,
            pending_work=PendingWorkOfOwners(folder, people, self.clock),
            search=self.views.search,
            releases=self.releases.parts(),
            goes_on_here=self.work.goes_on_here,
        )

    def _service_over(
        self, releases: Releases, goes_on_here: Callable[[TaskId], bool] = lambda _: False
    ) -> DesktopShell:
        return DesktopShell(
            self.own,
            self.clock,
            self.disk_lock,
            self.readings,
            people=self.views.people,
            pending_work=self.views.pending_work,
            search=self.views.search,
            releases=releases,
            goes_on_here=goes_on_here,
        )

    def later(self, minutes: int = 1) -> None:
        """Move the trusted time and the working counter forward."""
        self.clock.advance(dt.timedelta(minutes=minutes))
        self._seconds += 60.0 * minutes

    def elapse(self, seconds: float) -> None:
        """Move the trusted time and the working counter forward by whole or part seconds."""
        self.clock.advance(dt.timedelta(seconds=seconds))
        self._seconds += seconds

    def advance_to(self, instant: dt.datetime) -> None:
        """Move the trusted time and the working counter forward to an instant."""
        self.elapse((instant - self.clock.now()).total_seconds())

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

    def add_notice(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column the test sets.
        self,
        person: PersonId,
        kind: NoticeKind,
        text: str,
        minute: int,
        *,
        field: FieldOfASequenceId | None = None,
        assignment: AssignmentId | None = None,
    ) -> NoticeId:
        """List a notice of any kind for a person, as a row that the test arranges.

        A test that needs a notice of a kind that no subscriber raises in it, or one that names a
        field or an assignment, writes the row itself, as a reaction would.
        """
        notice = NoticeId(uuid.uuid5(_NOTICES, f"{person}|{text}"))
        with self.own.transaction() as connection:
            connection.execute(
                "INSERT INTO notice"
                " (id, notice, person, read, kind, text, raised_at, record, field, assignment)"
                " VALUES (?, ?, ?, 0, ?, ?, ?, NULL, ?, ?)",
                (
                    str(notice),
                    str(notice),
                    str(person),
                    kind.value,
                    text,
                    to_column(stamp_at(minute)),
                    to_column(field),
                    to_column(assignment),
                ),
            )
        return notice

    def snapshot(self) -> bytes:
        """Digest the shell's file and what the fakes kept."""
        return f"{database_digest(self.own.connection)}|{self.disk_lock.checks}".encode()


@contextmanager
def shell_in(
    folder: Path,
    *,
    running: Version = RUNNING,
    clock: FakeClock | None = None,
    disk_lock: FakeDiskLock | None = None,
) -> Iterator[ShellSetup]:
    """Open the shell's file in the folder and close it at the end of the with block.

    Args:
        folder: The data folder, which must exist.
        running: The version of PACHA that runs.
        clock: The clock of a computer that opens again over the same time (D-371); a new clock
            when None.
        disk_lock: The disk lock to check; a fake that counts its checks when None.

    Yields:
        The shell over the folder's file.
    """
    with open_own_file(folder) as own:
        yield ShellSetup(own, running, clock=clock, disk_lock=disk_lock)
