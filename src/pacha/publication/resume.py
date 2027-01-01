"""Take up the retry of a stopped export, and end what a dismissed one kept (UC-11 E6.2).

The list of background work tells no module of a retry or a dismissal, so the core calls
``StoppedExports.take_up_retries`` after each call of the window, and
``take_up_after_opening`` at PACHA's opening. A retry goes on from the finished files with the job
that the export read when it started. It starts again from the beginning when something that
``RestartFacts`` compares changed since, or when the export stopped before it had read the rows.
"""

import contextlib
import dataclasses
import logging
from collections.abc import Callable
from typing import Final, Protocol

from pacha.publication.domain import checked_version
from pacha.publication.export_run import EXPORT_WORK, closing_session
from pacha.publication.exporting import is_publication, showing_failure
from pacha.publication.jobs import ExportJob, PackagePlan, PlanSource
from pacha.publication.kept import KeptExports
from pacha.publication.package import marks_of
from pacha.publication.ports import PublicationPorts
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import Role, SamplingDesign, TaskKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import PersonId, SurveyId, TaskId
from pacha.shared_kernel.work import CoreClosingError, TaskProgress, ThreadApart

_LOG: Final = logging.getLogger(__name__)
# The retry names the task, so a refusal of the retry is a refusal of that input.
_TASK_INPUT: Final = "task"


class Prepare(Protocol):
    """Reads on the core's thread what a new export needs, as ``export_package`` does."""

    def __call__(
        self,
        coordinator: PersonId,
        request: ExportRequest,
        designs: dict[SamplingDesign, frozenset[SurveyId]],
    ) -> tuple[ExportJob, CopiedTables]:
        """Read the job of an export, and open the session that shows its rows.

        Args:
            coordinator: The person who exports.
            request: The export's request.
            designs: The surveys of each sampling design of the scope.

        Returns:
            The job and the open session, which the caller closes unless the export's thread runs.
        """


class Build(Protocol):
    """Runs the long part of an export on a thread of its own."""

    def __call__(
        self,
        job: ExportJob,
        progress: TaskProgress,
        source: PlanSource,
        apart: ThreadApart,
    ) -> None:
        """Build, check and write the packages, and close the session once its rows are read.

        Args:
            job: What the core's thread read.
            progress: The export's report in the list of background work.
            source: The open session of a new start, or the plans that a stopped export kept.
            apart: The way back to the core's thread.
        """


@dataclasses.dataclass(frozen=True, slots=True)
class ExportSteps:
    """The two steps of an export that a retry runs again, and the check of publication.

    Attributes:
        prepare: Reads the job of a new start, and opens the session that shows its rows.
        build: Runs the long part apart.
        require_cloud: Refuses a package for publication while this computer is not
            synchronised.
    """

    prepare: Prepare
    build: Build
    require_cloud: Callable[[ExportRequest], None]


class StoppedExports:
    """The stopped exports of this computer, which wait for a retry or a dismissal."""

    def __init__(self, ports: PublicationPorts, kept: KeptExports, steps: ExportSteps) -> None:
        """Keep the ports, what exports kept and the steps of an export.

        Args:
            ports: The export's ports.
            kept: What stopped exports keep on this computer.
            steps: The steps of an export.
        """
        self._ports = ports.export
        self._kept = kept
        self._steps = steps
        # The retries that wait behind a running export, so that a cancel of one ends it at once.
        self._waiting: set[TaskId] = set()

    def take_up_after_opening(self) -> None:
        """Lock what a power cut left in the clear, on a thread apart, and take up each retry.

        The core's thread answers one call at a time, so the locking of gigabytes runs apart
        (D-1059). It runs under the export's name, so no export or retry starts beside it.
        """
        if self._kept.leftovers():
            self._ports.apart.run_apart(EXPORT_WORK, self._lock_leftovers)
        self.take_up_retries()

    def take_up_retries(self) -> None:
        """End each cancelled export, drop what no listed task owns, and take up each retry.

        A retry waits while an export runs, whose folders are in use.
        """
        work = self._ports.work
        if self._ports.apart.runs(EXPORT_WORK):
            # A module resumed the running export already, so the list gives none of it here.
            self._waiting.update(work.retried(TaskKind.EXPORT))
            self._end_cancelled(self._waiting)
            return
        kept = self._kept.tasks()
        self._end_cancelled({*self._waiting, *kept})
        self._waiting.clear()
        for task in kept:
            # An update that changes the shell's tables empties the list (S2 of D-1061), so
            # nobody could retry or dismiss this export any more.
            if not work.holds(task):
                self._kept.discard(task)
        for task in work.retried(TaskKind.EXPORT):
            if self._ports.apart.runs(EXPORT_WORK):
                self._waiting.add(task)
                continue
            # The list shows why a retry failed, so the next one is still taken up.
            with contextlib.suppress(Exception):
                self._take_up(task)

    def _lock_leftovers(self, apart: ThreadApart) -> None:
        def stop_when_closing() -> None:
            if apart.stopping:
                raise CoreClosingError

        self._kept.lock_leftovers(stop_when_closing)

    def _end_cancelled(self, tasks: set[TaskId]) -> None:
        """End each task that its person cancelled or dismissed, and drop what it kept.

        A cancel of a retry that no module took up shows «Stopping» until the task's module ends
        it (UC-50 V1.2, E2.1). A dismissed task counts as cancelled and has ended, so it keeps
        the reason of its failure in the list.
        """
        for task in list(tasks):
            if self._ports.work.is_cancelled(task):
                if self._ports.work.is_stopping(task):
                    self._ports.work.resume(task).stopped()
                self._kept.discard(task)
                self._waiting.discard(task)

    def _take_up(self, task: TaskId) -> None:
        """Go on with one retried export, or start it again."""
        progress = self._ports.work.resume(task)
        with showing_failure(progress):
            job, source = self._resumed(task)
            build = self._steps.build
            with closing_session(source) as closings:
                # A closing core refuses the work, and the next opening lists the task interrupted.
                if self._ports.apart.run_apart(
                    EXPORT_WORK, lambda apart: build(job, progress, source, apart)
                ):
                    closings.pop_all()

    def _resumed(self, task: TaskId) -> tuple[ExportJob, PlanSource]:
        """Give the job that the retry builds from, with its kept plans or a new start's session.

        Raises:
            InvalidInputError: When the export kept nothing, or its person is no longer a
                coordinator, or a new start cannot lock its packages or finds no sampling design.
            CloudStoreNotSynchronised: When a package for publication meets a computer that is
                not synchronised; what was kept stays.
        """
        export = self._kept.load(task)
        if export is None:
            self._kept.discard(task)
            problem = "this export kept nothing to go on from; export the package again"
            raise InvalidInputError(_TASK_INPUT, problem)
        job = export.job
        if Role.COORDINATOR not in self._ports.roles.roles_in_force(job.coordinator):
            self._kept.discard(task)
            problem = "only a coordinator exports the data"
            raise InvalidInputError(_TASK_INPUT, problem)
        if is_publication(job.request):
            self._steps.require_cloud(job.request)
        if export.plans is None or self._ports.facts.read() != job.facts:
            return self._started_again(task, job)
        return job, self._renumbered(job, export.plans)

    def _started_again(self, task: TaskId, job: ExportJob) -> tuple[ExportJob, CopiedTables]:
        """Read the job of a retry that starts from the beginning, and open its session.

        The files of the earlier start go before PACHA reads anything, and the request stays
        kept, so a stop during the reading still leaves a retry. PACHA keeps no password, so the
        new start locks with the locks of the first one and cannot hold more packages (D-951).

        Raises:
            InvalidInputError: When the packages need a lock and the scope now reaches more
                sampling designs than at the start, or when it reaches none.
        """
        _LOG.info("a stopped export starts again from the beginning")
        self._kept.discard_files(task)
        designs = self._ports.deployments.sampling_designs_of(job.request.scope)
        if marks_of(job.request) and len(designs) > len(job.locks):
            problem = (
                "the data now falls into more sampling designs than when the export started, and"
                " PACHA keeps no password; export the package again with its password"
            )
            raise InvalidInputError(_TASK_INPUT, problem)
        again, session = self._steps.prepare(job.coordinator, job.request, designs)
        return dataclasses.replace(again, locks=job.locks), session

    def _renumbered(self, job: ExportJob, kept: tuple[PackagePlan, ...]) -> tuple[PackagePlan, ...]:
        """Give each package for publication the next number of its line as it stands now.

        Another export may have published the kept number since the stop, so the retry takes the
        next one. A number that the coordinator typed stays (UC-11 V2).
        """
        request = job.request
        plans = []
        for plan in kept:
            published = plan.published
            if published is not None and not request.version:
                number = self._ports.packages.next_version_number(
                    request.earlier_package, published.sampling_design
                )
                published = dataclasses.replace(published, version_number=checked_version(number))
            plans.append(dataclasses.replace(plan, published=published))
        return tuple(plans)
