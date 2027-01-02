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
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.field_use_views import FieldUseViews
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.media_views import media_view
from pacha.local_api.photo_files import DecodedPhotoFiles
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
    # The service judges a field with the experts that the subscriber reads, so both judge it
    # alike. While no expert is on hand, a flagged field asks annotators, and a waiting undoing
    # waives the expert (D-273, D-947).
    experts = ExpertsInForceView(parts.people)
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
        species_read=parts.seen.species,
        people=parts.people,
        experts=experts,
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
        # A photo that does not open refuses the expert's whole act, and Media's decoder, which
        # later makes the kept copy, reads it (UC-49 E5, E7).
        photo_files=DecodedPhotoFiles(),
        # The offer and the take count a batch's places as the subscriber does when a take
        # arrives, so a screen offers no place that the arrival would refuse at that moment. Two
        # people may still see the last place, and the first take to arrive wins it (UC-01 E8,
        # D-370, D-901).
        limits=ConsensusLimits(parts.own, experts),
        # A specialist's escalation takes the days of her role grant while it is in force, which
        # Synchronisation's file holds and the trusted clock dates (D-270, D-278, D-1038).
        time_limits=TimeLimitView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION), parts.clock),
    )
