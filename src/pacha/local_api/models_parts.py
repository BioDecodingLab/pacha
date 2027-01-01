"""Compose the service of Models and datasets from the parts that the start-up gives it.

The composition of Models and datasets keeps a file of its own, as every module's does (C13 of
D-1066; the arbiter's ruling of 17 December 2026 under D-1114). A task that wires the module
changes this file alone, so ``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.media_views import media_view
from pacha.local_api.models_stand_ins import ModelsViewsNotBuilt, RunViewsNotBuilt
from pacha.local_api.module_starts import StartMoment
from pacha.local_api.run_plan_views import RunPlanViews
from pacha.local_api.run_report_views import RunReportViews
from pacha.local_api.run_scopes import ViewRunScopes
from pacha.local_api.stand_ins import ModelsPartsNotBuilt
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.models.adapters import ADAPTERS as MODELS_ADAPTERS
from pacha.models.local_models import MODELS_FOLDER, LocalModelFiles
from pacha.models.option_views import RunOptionViews
from pacha.models.ports import ModelsPorts
from pacha.models.run_fields import AnnotationRunFields
from pacha.models.service import Models
from pacha.models.timing_log import ShellTimingLog
from pacha.models.timings import ModelTimings, TimingPorts
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import (
    FieldValueView,
    OrganisationView,
    OwnerFile,
    StorageAccountView,
    TaskView,
)
from pacha.synchronisation.domain import folders_of


def models_wiring(parts: ComposedModule) -> Models:
    """Make the service of Models and datasets from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, with a stand-in for each part that a later task builds.
    """
    unbuilt = ModelsPartsNotBuilt()
    views = ModelsViewsNotBuilt()
    kits = RunViewsNotBuilt()
    outbox = HandingOutbox(parts.outbox, parts.bus)
    organisation = OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION))
    tasks = TaskView(OwnerFile.of(parts.folder, Module.DESKTOP_SHELL))
    timings = _timings(parts, outbox, tasks)
    ports = ModelsPorts(
        outbox=outbox,
        clock=parts.clock,
        key=parts.key,
        organisations=organisation,
        source=MODELS_ADAPTERS.source(parts.folder / MODELS_FOLDER),
        cloud=unbuilt,
        room=media_view(parts.folder),
        cloud_files=unbuilt,
        scopes=ViewRunScopes.in_folder(parts.folder),
        runs=parts.lines.runs,
        values=unbuilt,
        fields=AnnotationRunFields.in_folder(parts.folder),
        hardware=unbuilt,
        people=parts.people,
        datasets=unbuilt,
        versions=views,
        sequences=views,
        run_views=RunReportViews(
            folder=parts.folder,
            own=parts.own,
            line=parts.lines.runs,
            people=parts.people,
            key=parts.key,
            clock=parts.clock,
        ),
        plan_views=RunPlanViews(
            own=parts.own,
            organisation=organisation,
            media=media_view(parts.folder),
            tasks=tasks,
            accounts=StorageAccountView(
                OwnerFile.of(parts.folder, Module.SYNCHRONISATION), parts.people, folders_of
            ),
            time_for_plan=timings.time_for_plan,
        ),
        option_views=RunOptionViews.in_folder(parts.folder),
        job_kits=kits,
        timings=timings,
        timing_log=ShellTimingLog.in_folder(parts.folder, parts.key),
        detector_results=views,
        retired_values=FieldValueView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        shown=parts.seen.settings,
    )
    # The lines and the timings look for owed work when PACHA opens, after each exchange and
    # after each call, so an imported card gets its run and a retry in the list is found (D-833,
    # UC-50 V2). The models run on this computer, so a silent store holds none of this work back.
    for moment in (
        StartMoment.OPENING,
        StartMoment.ARRIVAL,
        StartMoment.SILENT_STORE,
        StartMoment.CALL,
    ):
        parts.starts.add(moment, parts.lines.start_owed)
        parts.starts.add(moment, timings.start_retried)
    return Models(parts.own, ports)


def _timings(parts: ComposedModule, outbox: HandingOutbox, tasks: TaskView) -> ModelTimings:
    """Make the timings over the core's one worker and the threads of long work."""
    return ModelTimings(
        parts.own,
        TimingPorts(
            work=parts.work,
            is_going=tasks.waits_or_runs,
            apart=parts.apart,
            worker=parts.lines.worker,
            model_files=LocalModelFiles(parts.folder / MODELS_FOLDER),
            media_store=parts.folder / MEDIA_STORE_FOLDER,
            outbox=outbox,
            clock=parts.clock,
            key=parts.key,
        ),
    )
