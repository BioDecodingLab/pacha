"""Compose the service of Models and datasets from the parts that the start-up gives it.

The composition of Models and datasets keeps a file of its own, as every module's does (C13 of
D-1066; the arbiter's ruling of 17 December 2026 under D-1114). A task that wires the module
changes this file alone, so ``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.media_parts import media_view
from pacha.local_api.models_stand_ins import ModelsViewsNotBuilt, RunViewsNotBuilt
from pacha.local_api.module_starts import StartMoment
from pacha.local_api.stand_ins import ModelsPartsNotBuilt
from pacha.models.adapters import ADAPTERS as MODELS_ADAPTERS
from pacha.models.local_models import MODELS_FOLDER
from pacha.models.option_views import RunOptionViews
from pacha.models.ports import ModelsPorts
from pacha.models.run_fields import AnnotationRunFields
from pacha.models.service import Models
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import OrganisationView, OwnerFile


def models_wiring(parts: ComposedModule) -> Models:
    """Make the service of Models and datasets from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, with a stand-in for each part that a later task builds.
    """
    unbuilt = ModelsPartsNotBuilt()
    views = ModelsViewsNotBuilt()
    run_views = RunViewsNotBuilt()
    ports = ModelsPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        source=MODELS_ADAPTERS.source(parts.folder / MODELS_FOLDER),
        cloud=unbuilt,
        room=media_view(parts.folder),
        cloud_files=unbuilt,
        scopes=unbuilt,
        runs=parts.lines.runs,
        values=unbuilt,
        fields=AnnotationRunFields.in_folder(parts.folder),
        hardware=unbuilt,
        people=parts.people,
        datasets=unbuilt,
        versions=views,
        sequences=views,
        run_views=run_views,
        plan_views=run_views,
        option_views=RunOptionViews.in_folder(parts.folder),
        job_kits=run_views,
        timings=unbuilt,
        shown=parts.seen.settings,
    )
    # The lines look for owed work when PACHA opens, once records arrived and after each call, so
    # an imported card gets its run and a retry in the list is found (D-833, UC-50 V2).
    for moment in (StartMoment.OPENING, StartMoment.ARRIVAL, StartMoment.CALL):
        parts.starts.add(moment, parts.lines.start_owed)
    return Models(parts.own, ports)
