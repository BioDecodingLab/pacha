"""Take up the retry of a stopped export, and end what a dismissed one kept (UC-11 E6.2).

The list of background work tells no module of a retry or a dismissal, so the core calls
``StoppedExports.settle`` after each call of the window and at PACHA's opening. A retry goes on
from the finished files with the job that the export read when it started. It starts again from
the beginning when one of the six things of UC-11 E6.2 changed since, or when PACHA cannot tell.
"""

import contextlib
import dataclasses
import logging
from collections.abc import Callable
from typing import Final, Protocol

from pacha.publication.domain import checked_version
from pacha.publication.export_run import EXPORT_WORK
from pacha.publication.exporting import is_publication, showing_failure
from pacha.publication.jobs import ExportJob, PackagePlan
from pacha.publication.kept import KeptExport, KeptExports
from pacha.publication.ports import PublicationPorts
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import Role, SamplingDesign, TaskKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import PersonId, SurveyId, TaskId
from pacha.shared_kernel.work import TaskProgress, ThreadApart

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
    ) -> ExportJob:
        """Read the job of an export.

        Args:
            coordinator: The person who exports.
            request: The export's request.
            designs: The surveys of each sampling design of the scope.

        Returns:
            The job.
        """


class Build(Protocol):
    """Runs the long part of an export on a thread of its own."""

    def __call__(
        self,
        job: ExportJob,
        progress: TaskProgress,
        plans: tuple[PackagePlan, ...] | None,
        apart: ThreadApart,
    ) -> None:
        """Build, check and write the packages.

        Args:
            job: What the core's thread read.
            progress: The export's report in the list of background work.
            plans: The plans that a stopped export kept, or None to read them.
            apart: The way back to the core's thread.
        """


@dataclasses.dataclass(frozen=True, slots=True)
class ExportSteps:
    """The two steps of an export that a retry runs again, and the check of publication.

    Attributes:
        prepare: Reads the job of a new start.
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

    def settle(self) -> None:
        """Lock leftovers, drop what a dismissed export kept, and take up each retry.

        Nothing happens while an export runs, whose folders are in use.
        """
        if self._ports.apart.runs(EXPORT_WORK):
            return
        self._kept.settle_leftovers()
        for task in self._kept.tasks():
            # A dismissal and a cancel show alike, and either ends the retry (UC-50 V1, V4).
            if self._ports.work.is_cancelled(task):
                self._kept.discard(task)
        for task in self._ports.work.retried(TaskKind.EXPORT):
            if self._ports.apart.runs(EXPORT_WORK):
                return
            # The list shows why a retry failed, so the next one is still taken up.
            with contextlib.suppress(Exception):
                self._take_up(task)

    def _take_up(self, task: TaskId) -> None:
        """Go on with one retried export, or start it again."""
        progress = self._ports.work.resume(task)
        with showing_failure(progress):
            job, plans = self._resumed(task)
            # A closing core refuses the work, and the next opening lists the task interrupted.
            build = self._steps.build
            self._ports.apart.run_apart(
                EXPORT_WORK, lambda apart: build(job, progress, plans, apart)
            )

    def _resumed(self, task: TaskId) -> tuple[ExportJob, tuple[PackagePlan, ...] | None]:
        """Give the job and the plans that the retry builds from; no plans means a new start.

        Raises:
            InvalidInputError: When the export kept nothing, or its person is no longer a
                coordinator, or a new start finds no sampling design.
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
        if self._ports.facts.read() != job.facts:
            _LOG.info("a stopped export starts again, since something changed after its start")
            # The files of the first attempt go before the new start reads anything.
            self._kept.discard(task)
            designs = self._ports.deployments.sampling_designs_of(job.request.scope)
            again = self._steps.prepare(job.coordinator, job.request, designs)
            return dataclasses.replace(again, locks=job.locks), None
        return job, self._renumbered(export)

    def _renumbered(self, export: KeptExport) -> tuple[PackagePlan, ...]:
        """Give each package for publication the next number of its line as it stands now.

        Another export may have published the kept number since the stop, so the retry takes the
        next one. A number that the coordinator typed stays (UC-11 V2).
        """
        request = export.job.request
        plans = []
        for plan in export.plans:
            published = plan.published
            if published is not None and not request.version:
                number = self._ports.packages.next_version_number(
                    request.earlier_package, published.sampling_design
                )
                published = dataclasses.replace(published, version_number=checked_version(number))
            plans.append(dataclasses.replace(plan, published=published))
        return tuple(plans)
