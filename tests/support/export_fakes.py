"""Fakes of what an export writes to and reports to: a destination and a list of background work.

A fake takes the place of an outside service behind its protocol, so a test of the export decides
when the drive is full or when the coordinator cancels (C12 of D-1066).
"""

import dataclasses
import datetime as dt
import errno
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from pacha.publication.destination import FolderDestination, PackageLock, no_room_error
from pacha.publication.domain import ExportDestination
from pacha.publication.export_run import EXPORT_WORK
from pacha.publication.facts import FactsReading, RestartFacts
from pacha.publication.ports import CloudStanding, ExportDestinationPort, ExportPorts, Roles
from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import (
    AnalysisInputFile,
    ExportedPackage,
    ExportRequest,
    ExportScope,
    ReleaseRecord,
)
from pacha.shared_kernel.enumerations import MediaContent, Role, TaskKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SurveyId, TaskId
from pacha.shared_kernel.views import (
    AnalysisFiles,
    ConsensusRuleView,
    DeploymentView,
    FieldView,
    OwnerFile,
    PackageView,
    RecordFileView,
)
from pacha.shared_kernel.work import (
    BackgroundWork,
    HardwareUse,
    Progress,
    TaskProgress,
    ThreadApart,
    WorkApart,
)
from tests.support.media_upload import InlineApart
from tests.support.package_sources import request


@dataclasses.dataclass
class FakeDestination:  # pylint: disable=too-many-instance-attributes  # One per fact that a test of the export arranges or reads.
    """A destination that keeps the names it was told to write, and fills up when told to.

    Attributes:
        staging: The staging folder, where the service builds the packages that it writes.
        full: Whether the destination refuses every write for lack of room.
        room: The bytes that a full destination says it has free, and the bytes that the package
            needs; None says no figure, as a destination that cannot measure its room.
        written: The name of each package written, in order.
        locked: The requests that were locked, in order.
        listed: The packages that every folder holds, as the test arranges them.
        analysis: The analysis input files that every folder holds.
        release: The signed record beside those files, or None while the folder holds none.
    """

    staging: Staging
    full: bool = False
    room: tuple[int, int] | None = None
    written: list[str] = dataclasses.field(default_factory=list)
    locked: list[ExportRequest] = dataclasses.field(default_factory=list)
    listed: list[ExportedPackage] = dataclasses.field(default_factory=list)
    analysis: list[AnalysisInputFile] = dataclasses.field(default_factory=list)
    release: ReleaseRecord | None = None

    def write_package(
        self, request: ExportRequest, locks: Sequence[PackageLock] | None = None
    ) -> None:
        """Keep the names of the staged packages, or refuse for lack of room.

        Args:
            request: The export's request.
            locks: What would lock each package of a locked export.

        Raises:
            OSError: When ``full`` is set; it gives the room in gigabytes when ``room`` is set.
        """
        del locks  # The fake locks nothing.
        if self.full:
            if self.room is None:
                raise OSError(errno.ENOSPC, "the destination has no room")
            free, needed = self.room
            raise no_room_error(Path(request.destination), free, needed)
        self.written.extend(package.name for package in self.staging.staged(request).packages)

    def lock_package(self, request: ExportRequest) -> None:
        """Keep the request that was locked.

        Args:
            request: The export's request.
        """
        self.locked.append(request)

    def packages_at(self, destination: ExportDestination) -> list[ExportedPackage]:
        """List the packages that the test arranged, whatever the folder.

        Args:
            destination: The folder.

        Returns:
            The packages of ``listed``.
        """
        del destination
        return list(self.listed)

    def analysis_files_at(self, destination: ExportDestination) -> list[AnalysisInputFile]:
        """List the analysis input files that the test arranged, whatever the folder.

        Args:
            destination: The folder.

        Returns:
            The files of ``analysis``.
        """
        del destination
        return list(self.analysis)

    def release_record_at(self, destination: ExportDestination) -> ReleaseRecord | None:
        """Give the record that the test arranged beside the analysis files.

        Args:
            destination: The folder.

        Returns:
            The record, or None.
        """
        del destination
        return self.release


@dataclasses.dataclass
class ScriptedProgress(TaskProgress):
    """The report of one task, which says to stop after a number of units.

    Attributes:
        stop_after: The number of units after which ``advance`` answers False; None never stops.
        total: The units that the export said it has to do.
        done: The units that it reported.
        state: What the export last said: running, finished, failed or stopped.
        failure: Why the export failed.
    """

    stop_after: int | None = None
    total: int | None = None
    done: int = 0
    state: str = "running"
    failure: str | None = None

    @property
    def task(self) -> TaskId:
        """The identifier of the task, which is new for each report."""
        return TaskId(uuid.UUID(int=1))

    @property
    def progress(self) -> Progress:
        """The units done and to do, which an export reads so that its count never falls."""
        return Progress(units_done=self.done, units_total=self.total, elapsed=dt.timedelta(0))

    def set_total(self, units_total: int) -> None:
        """Keep the units to do, and refuse a total below the units done, as the shell does."""
        if units_total < self.done:
            message = "the units to do are fewer than the units done"
            raise ValueError(message)
        self.total = units_total

    def advance(self, units_done: int) -> bool:
        """Keep the units done and tell whether to go on, as the shell does.

        Args:
            units_done: The units finished so far.

        Returns:
            False once the units reach ``stop_after``.

        Raises:
            ValueError: When the count falls or passes the total.
        """
        if units_done < self.done or (self.total is not None and units_done > self.total):
            message = "the units done fall or pass the units to do"
            raise ValueError(message)
        self.done = units_done
        return self.stop_after is None or units_done < self.stop_after

    def finish(self, result: str | None = None) -> None:
        """Keep that the task finished."""
        del result
        self.state = "finished"

    def fail(self, failure: str) -> None:
        """Keep that the task failed, and why."""
        self.state = "failed"
        self.failure = failure

    def stopped(self) -> None:
        """Keep that the task stopped at its safe point."""
        self.state = "stopped"

    def work_on(self, subject: uuid.UUID) -> None:
        """Ignore the subject, since an export works on no card."""
        del subject


@dataclasses.dataclass
class ScriptedWork(BackgroundWork):
    """A list of background work whose tasks stop after a number of units.

    Attributes:
        stop_after: The units after which each task started says to stop; None never stops.
        started: The kind of each task started, with the person.
        reports: The report of each task started, in order.
    """

    stop_after: int | None = None
    started: list[tuple[TaskKind, PersonId]] = dataclasses.field(default_factory=list)
    reports: list[ScriptedProgress] = dataclasses.field(default_factory=list)

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> TaskProgress:
        """List a task and give its report back.

        Args:
            kind: What the task does.
            person: The person who started it.
            units_total: The units to do, or None.
            hardware: Unused; an export holds no hardware.
            works_on: Unused; an export works on no card.

        Returns:
            The task's report.
        """
        del hardware, works_on
        self.started.append((kind, person))
        report = ScriptedProgress(stop_after=self.stop_after, total=units_total)
        self.reports.append(report)
        return report

    def resume(self, task: TaskId, *, waits: bool = False) -> TaskProgress:
        """Refuse, since a test of the export never resumes a task.

        Args:
            task: The task.
            waits: Whether its work waits.

        Raises:
            LookupError: Always.
        """
        raise LookupError(task, waits)

    def retried(self, kind: TaskKind) -> list[TaskId]:
        """Give no task, since nobody retries an export in the list.

        Args:
            kind: What the tasks do.

        Returns:
            Always an empty list.
        """
        del kind
        return []

    def holds(self, task: TaskId) -> bool:
        """Refuse, since a test of the export never takes up a retry with this list.

        Args:
            task: The task.

        Raises:
            AssertionError: Always.
        """
        raise AssertionError(task)

    def is_failed(self, task: TaskId) -> bool:
        """Refuse, since only the upload of a card looks for the retry of a task.

        Args:
            task: The task.

        Raises:
            AssertionError: Always, so a test fails if an export starts to ask.
        """
        raise AssertionError(task)

    def is_stopping(self, task: TaskId) -> bool:
        """Answer no, as ``is_cancelled`` does.

        Args:
            task: The task.

        Returns:
            False.
        """
        del task
        return False

    def is_cancelled(self, task: TaskId) -> bool:
        """Answer no.

        Args:
            task: The task.

        Returns:
            False.
        """
        del task
        return False


@dataclasses.dataclass
class ParkedApart(WorkApart, ThreadApart):
    """A runner of long work that keeps the work until the test runs it, as a thread that waits.

    The call that starts an export returns while the work still waits, which is how the running
    core's call returns once the export's thread starts. A test then sees what the call itself
    decided, and runs the work to see what the thread does.

    Attributes:
        closing: Whether the core is closing, so each start is refused and the work stops.
        parked: The name of each work that waits, with its function.
    """

    closing: bool = False
    parked: list[tuple[str, Callable[[ThreadApart], None]]] = dataclasses.field(
        default_factory=list
    )

    @property
    def stopping(self) -> bool:
        """Whether the core is closing."""
        return self.closing

    def runs(self, name: str) -> bool:
        """Tell whether work of a name waits, as a thread's work counts until its last step."""
        return any(parked == name for parked, _ in self.parked)

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Keep the work, unless the core is closing."""
        if self.closing:
            return False
        self.parked.append((name, work))
        return True

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step at once, as the core's thread runs each step in the order handed back.

        A closing core drops the step instead, so a test that sets ``closing`` reads the state
        that the step writes as the fake's, not as PACHA's.
        """
        step()

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Run the step at once, as a step of ``hand_back``."""
        step()

    def run_parked(self) -> None:
        """Run each work that waits, on the calling thread, which then stands for the thread."""
        while self.parked:
            _, work = self.parked.pop(0)
            work(self)


class FailingApart(InlineApart):
    """An export's runner that fails at one report, as a drive or a disk that stops halfway.

    Attributes:
        reports_left: The reports that still pass before the failure, or None for no failure.
        busy: Whether an export still runs, as the runner answers ``runs`` for its name.
        holding: Whether each new work waits until ``run_held``, as a thread of the running core.
        held: The name of each work that waits, with its function.
        closing: Whether the core is closing, as the work apart reads ``stopping``.
    """

    def __init__(self) -> None:
        """Start with no failure."""
        super().__init__()
        self.reports_left: int | None = None
        self.busy = False
        self.holding = False
        self.held: list[tuple[str, Callable[[ThreadApart], None]]] = []
        self.closing = False

    @property
    def stopping(self) -> bool:
        """Give ``closing``."""
        return self.closing

    def runs(self, name: str) -> bool:
        """Tell whether an export runs while ``busy``, or a work of the name waits."""
        exporting = self.busy and name == EXPORT_WORK
        return exporting or any(held == name for held, _ in self.held)

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Run the work at once, or keep it while ``holding``.

        Like the core's runner, the fake refuses a second work while one of the name waits.
        """
        if not self.holding:
            return super().run_apart(name, work)
        if self.runs(name):
            return False
        self.held.append((name, work))
        return True

    def run_held(self) -> None:
        """Run the work that waits, on the calling thread, which then stands for the thread."""
        self.holding = False
        _, work = self.held.pop(0)
        work(self)

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step, or fail once when no report is left.

        Args:
            step: The report.

        Raises:
            OSError: At the report that ``reports_left`` chose.
        """
        if self.reports_left == 0:
            self.reports_left = None
            message = "the export stops"
            raise OSError(message)
        if self.reports_left is not None:
            self.reports_left -= 1
        super().hand_back(step)


class FillingDrive(FolderDestination):
    """A drive that writes as a folder does, and refuses every write once a test fills it.

    Attributes:
        room: The bytes that the full drive says it has free, and the bytes that the package
            needs; None while the drive has room.
    """

    room: tuple[int, int] | None = None

    def write_package(
        self, request: ExportRequest, locks: Sequence[PackageLock] | None = None
    ) -> None:
        """Write the package, or refuse for lack of room.

        Args:
            request: The export's request.
            locks: What locks each package of a locked export.

        Raises:
            OSError: When ``room`` is set; it gives the room in gigabytes.
        """
        if self.room is not None:
            free, needed = self.room
            raise no_room_error(Path(request.destination), free, needed)
        super().write_package(request, locks)


@dataclasses.dataclass
class FakeCloud:
    """How this computer stands with the cloud store, as a test arranges it.

    Attributes:
        completed: Whether the last exchange ended without a failure.
        waiting: The records that wait in the outbox.
        behind: A real reading that answers in the fake's place, or None.
    """

    completed: bool = True
    waiting: int = 0
    behind: CloudStanding | None = None

    def last_exchange_completed(self) -> bool:
        """Give ``completed``, or what the real reading says."""
        return self.completed if self.behind is None else self.behind.last_exchange_completed()

    def records_waiting(self) -> int:
        """Give ``waiting``, or what the real reading says."""
        return self.waiting if self.behind is None else self.behind.records_waiting()


UNCHANGED_FACTS = RestartFacts(
    anonymised="",
    access="",
    protected="",
    not_public="",
    restricted="",
    blanked="",
    withheld="",
    people_media=False,
    clip_sound=False,
)
"""What a retry compares, in a test that changes none of it."""


class FixedFacts:
    """What a retry compares, where a test changes none of it."""

    def read(self) -> RestartFacts:
        """Give ``UNCHANGED_FACTS``."""
        return UNCHANGED_FACTS


class CoordinatorRoles:
    """Every person holds the coordinator's role."""

    def roles_in_force(self, person: PersonId) -> frozenset[Role]:
        """Give the coordinator's role, whoever the person."""
        del person
        return frozenset({Role.COORDINATOR})


def export_ports(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword for each part that a test may swap.
    folder: Path,
    *,
    files: AnalysisFiles | None = None,
    staging: Staging | None = None,
    destination: ExportDestinationPort | None = None,
    work: BackgroundWork | None = None,
    apart: WorkApart | None = None,
    media_store: Path | None = None,
    cloud: CloudStanding | None = None,
    facts: FactsReading | None = None,
    roles: Roles | None = None,
) -> ExportPorts:
    """Make the export's ports, each view over the module's file in the folder.

    With no argument but the folder, the ports serve a test of another command of the module: a
    view opens its file only when it reads, so the files that do not exist cost nothing, and the
    destination and the list of work are fakes. A test that exports passes the real parts.

    Args:
        folder: The test's own folder.
        files: The files that DuckDB reads together; a file that need not exist by default.
        staging: The staging folder; a folder of the test by default.
        destination: The destination; a fake over the staging folder by default.
        work: The list of background work; one that stops nothing by default.
        apart: The runner of long work; one that runs the work at once, on the calling thread, by
            default.
        media_store: Media's local store; a folder of the test by default.
        cloud: The standing with the cloud store; synchronised by default.
        facts: The reading of what a retry compares; one that never changes by default.
        roles: Who holds which role; every person coordinates by default.

    Returns:
        The ports.
    """
    staged = Staging(folder / "export-staging") if staging is None else staging
    return ExportPorts(
        files=AnalysisFiles(folder, [Module.FIELD_REGISTER]) if files is None else files,
        deployments=DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER)),
        fields=FieldView(OwnerFile.of(folder, Module.ANNOTATION)),
        packages=PackageView(OwnerFile.of(folder, Module.PUBLICATION)),
        rules=ConsensusRuleView(OwnerFile.of(folder, Module.ANNOTATION)),
        record_files=RecordFileView(OwnerFile.of(folder, Module.SYNCHRONISATION)),
        staging=staged,
        media_store=folder / "media" if media_store is None else media_store,
        destination=FakeDestination(staged) if destination is None else destination,
        work=ScriptedWork() if work is None else work,
        apart=InlineApart() if apart is None else apart,
        cloud=FakeCloud() if cloud is None else cloud,
        facts=FixedFacts() if facts is None else facts,
        roles=CoordinatorRoles() if roles is None else roles,
    )


def plain_request(destination: Path, **changes: object) -> ExportRequest:
    """Make the request of an internal package of one survey, with references only.

    Args:
        destination: The folder that the package is written to.
        **changes: The fields to change, such as ``purpose`` or ``people_files``.

    Returns:
        The request.
    """
    fields: dict[str, object] = {
        "scope": ExportScope(
            surveys=frozenset({SurveyId(uuid.UUID(int=1))}), deployments=frozenset(), period=None
        ),
        "media_content": MediaContent.REFERENCES_ONLY,
        "destination": str(destination),
    }
    return request(**(fields | changes))
