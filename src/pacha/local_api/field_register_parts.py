"""Compose the service of the Field register from the parts that the start-up gives it.

The register's composition keeps a file of its own, as every module's does (C13 of D-1066; the
arbiter's ruling of 17 December 2026 under D-1114). A task that wires the Field register changes
this file alone, so ``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from functools import partial

from pacha.field_register.adapters import ADAPTERS as REGISTER_ADAPTERS
from pacha.field_register.adapters import AnnotationWork, EpicollectParts, SurveySpecies
from pacha.field_register.client_apps import FolderClientApp, follow_folder_app
from pacha.field_register.ports import RegisterPorts
from pacha.field_register.service import FieldRegister
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.media_views import media_view
from pacha.local_api.module_starts import StartMoment
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import (
    AnswerView,
    BatchView,
    CardView,
    FieldOfASequenceView,
    OrganisationView,
    OwnerFile,
    SequenceView,
)
from pacha.synchronisation.adapters.coordinator_files import CoordinatorFiles
from pacha.synchronisation.exchange_sources import FolderList


def field_register_wiring(parts: ComposedModule) -> FieldRegister:
    """Make the service of the Field register from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose records reach the bus as soon as the outbox keeps them.
    """
    adapters = REGISTER_ADAPTERS
    store = adapters.secret_store()
    # The client app's second copy lives in the coordinators' folder of the store that the
    # exchange reaches, which only coordinators open (D-354, D-677).
    folder = adapters.coordinators_folder(
        CoordinatorFiles(parts.exchange.cloud, parts.exchange.folders)
    )
    annotation = OwnerFile.of(parts.folder, Module.ANNOTATION)
    ports = RegisterPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        cards=CardView(OwnerFile.of(parts.folder, Module.MEDIA)),
        confirmed_times=media_view(parts.folder),
        media=media_view(parts.folder),
        work=AnnotationWork(
            sequences=SequenceView(OwnerFile.of(parts.folder, Module.MEDIA)),
            fields=FieldOfASequenceView(annotation),
            answers=AnswerView(annotation),
            batches=BatchView(annotation),
        ),
        people=parts.people,
        answers=SurveySpecies(parts.own, media_view(parts.folder), AnswerView(annotation)),
        photo_names=media_view(parts.folder),
        epicollect=adapters.epicollect(EpicollectParts(parts.own, store, folder), adapters.address),
        secrets=store,
        coordinators_folder=folder,
        reads=parts.seen.register,
    )

    def folder_now() -> FolderClientApp:
        fixed = FolderList(tuple(parts.exchange.folders.written()))
        return adapters.coordinators_folder(CoordinatorFiles(parts.exchange.cloud, fixed))

    # Every exchange but the closing one may bring another coordinator's replacement or
    # disconnection of the client app (UC-13 V13.2).
    parts.starts.add(
        StartMoment.ARRIVAL, partial(follow_folder_app, store, folder_now, parts.apart)
    )
    return FieldRegister(parts.own, ports)
