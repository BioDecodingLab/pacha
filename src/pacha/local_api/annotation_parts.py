"""Compose the service of Annotation from the parts that the start-up gives it.

Annotation's composition keeps a file of its own, as every module's does (C13 of D-1066; the
arbiter's ruling of 17 December 2026 under D-1114). A task that wires Annotation changes this file
alone, so ``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from pacha.annotation.adapters import ADAPTERS as ANNOTATION_ADAPTERS
from pacha.annotation.adapters import (
    ConsultViews,
    ExpertsInForceView,
    OwnerViews,
    PartitionViews,
)
from pacha.annotation.field_use_views import FieldUseViews
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.media_parts import media_view
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import ModelsView, OwnerFile, StationView, TimeLimitView
from pacha.synchronisation.adapters.lock_marks import LockMarkFiles


def annotation_wiring(parts: ComposedModule) -> Annotation:
    """Make the service of Annotation from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose records reach the bus as soon as the outbox keeps them.
    """
    return Annotation(
        parts.own,
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        reads=PartitionViews(parts.own, OwnerViews.in_folder(parts.folder)),
        consult=ConsultViews(parts.own, OwnerViews.in_folder(parts.folder)),
        # UC-43's warnings read the current models and the dataset versions from Models' file and
        # the packages from Publication's, each opened read-only (D-1038, D-1057).
        field_uses=FieldUseViews.in_folder(parts.folder),
        # A lock's marks live in the coordinators' folder of the store that the exchange reaches
        # (D-904, D-354), so a computer of no organisation answers that the store is unavailable.
        heartbeats=LockMarkFiles(parts.exchange.cloud, parts.exchange.folders),
        # The unsaved work lives in Annotation's own file, where no replay clears it (D-1050).
        work=LocalWorkTables(parts.own),
        fields_read=parts.seen.fields,
        people=parts.people,
        # A read of a waiting undoing waives an absent expert with the same experts as the
        # subscriber, so both judge a field alike (D-273, D-947).
        experts=ExpertsInForceView(parts.people),
        media=media_view(parts.folder),
        # The take measures the folder that Media's store makes when the core opens, so the take
        # and Media's MediaStore.free_space measure one disk (UC-01 E5, D-593).
        store=ANNOTATION_ADAPTERS.local_store(parts.folder / MEDIA_STORE_FOLDER, parts.own),
        # Media lists the backups that still hold an erased text from the erasure's own row
        # (UC-45 V7.3, D-958).
        backups=ANNOTATION_ADAPTERS.backups(parts.own),
        # The ranking reads the current models and their stored results from Models' own file,
        # opened read-only (D-868, D-1057).
        models=ModelsView(OwnerFile.of(parts.folder, Module.MODELS)),
        # The preview of a rule's effect names the stations that a species would protect, which the
        # Field register's file holds, opened read-only (UC-37 main.2, D-1038, D-1057).
        stations=StationView(OwnerFile.of(parts.folder, Module.FIELD_REGISTER)),
        # The consensus rule gives a batch's limit, and the tasks that derive the state of a
        # field serve it. Until then no limit is known, so no take is refused for one (D-901).
        limits=None,
        # A specialist's escalation takes the days of her role grant while it is in force, which
        # Synchronisation's file holds and the trusted clock dates (D-270, D-278, D-1038).
        time_limits=TimeLimitView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION), parts.clock),
    )
