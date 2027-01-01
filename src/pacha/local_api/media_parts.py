"""Compose the service of Media from the parts that the start-up gives.

Media's composition keeps a file of its own, as every module's does (C13 of D-1066; the arbiter's
ruling of 17 December 2026 under D-1114). A task that wires Media changes this file alone, so
``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from functools import partial
from pathlib import Path

from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.kept_work import AnnotationKeptWork
from pacha.local_api.media_stores import SignedInBackupPlaces, SignedInMediaCloud
from pacha.local_api.module_starts import StartMoment
from pacha.local_api.store_check_start import store_check_start
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import (
    MEDIA_STORE_FOLDER,
    AnnotationAssignments,
    RegisterViews,
    recorded_paths,
)
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.erased_files import ErasedFiles
from pacha.media.local_copy import LocalCopy, stored_paths
from pacha.media.ports import MediaPorts
from pacha.media.query_views import MediaQueryViews
from pacha.media.recycle_bin import RecycleBin
from pacha.media.retained_files import RetainedFiles
from pacha.media.service import MediaService
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.views import (
    AssignmentView,
    BatchView,
    BlankingView,
    ComputerView,
    DatasetVersionView,
    DeploymentView,
    FieldOfASequenceView,
    InferenceRunView,
    MessageView,
    OrganisationView,
    OwnerFile,
    RecordView,
    SurveyView,
)
from pacha.synchronisation.held_files import HELD_FILE, HeldCopyReader


def record_files(folder: Path) -> tuple[RecordView, HeldCopyReader]:
    """Make the list of the record files that this computer holds, and the reader of their bytes.

    Args:
        folder: PACHA's data folder, which holds the files of every module.

    Returns:
        The list and the reader, over the files of Synchronisation and membership.
    """
    # Synchronisation keeps the bytes of the accepted files in a file beside its rows, which no
    # update rebuilds (D-267). Media opens both read-only (D-1057).
    held_file = OwnerFile(folder / HELD_FILE)
    rows = OwnerFile.of(folder, Module.SYNCHRONISATION)
    return RecordView(rows, held_file), HeldCopyReader(rows, held_file)


def media_wiring(parts: ComposedModule) -> MediaService:
    """Make the service of Media from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service. The core's starts receive the work that no call of the window runs: the
        erasure of a lost access and of erased files, the media of the takes, the brought photos,
        the check of the cloud store and the emptying of «Papelera».
    """
    organisations = OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION))
    register = OwnerFile.of(parts.folder, Module.FIELD_REGISTER)
    # The local store also keeps the photos brought here, which no import recorded; the cloud
    # store holds those by their identifiers alone (UC-49 main-create.2, D-227).
    store = MEDIA_ADAPTERS.media_store(parts.folder / MEDIA_STORE_FOLDER, stored_paths(parts.own))
    cloud = SignedInMediaCloud(parts.rclone, parts.exchange.folders, recorded_paths(parts.own))
    held_copies, held_copy_bytes = record_files(parts.folder)
    ports = MediaPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        source=MEDIA_ADAPTERS.source_folder(),
        store=store,
        work=parts.work,
        visits=MEDIA_ADAPTERS.card_visits(RegisterViews.over(register), organisations),
        cloud=cloud,
        organisations=organisations,
        destination=SignedInBackupPlaces(parts.rclone, parts.exchange.folders, parts.folder),
        # Models and the shell own a card's run and import task; Media reads their views (D-1057).
        card_work=MEDIA_ADAPTERS.card_work(parts.folder),
        # Annotation decides when a take counts and when its assignment ends, so Media reads
        # both through Annotation's views, opened read-only (D-1057; UC-01 main.4).
        assignments=AnnotationAssignments(
            AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            BatchView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        ),
        # Annotation owns the answers and the batches, the register the stations, Models and
        # datasets the dataset versions and the shell the import tasks, so Media reads what they
        # hold on changed media through their views, opened read-only (D-1057; UC-14 V1, V3.2,
        # V9.4, V12.3, E12.1).
        changes=MEDIA_ADAPTERS.changes(parts.folder),
        # Synchronisation registers each computer's key with its person, so Media reads whose
        # computer this is through its view, opened read-only (D-1057; UC-07 main.4).
        computers=ComputerView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        people=parts.people,
        # Media's own rows say which media lie in the store, from the CardUpload records that
        # every computer receives, so a coordinator can ask about another person's card
        # (UC-10 V3.2, UC-36 V10.1; D-1114).
        in_store=MEDIA_ADAPTERS.in_store(parts.own),
        held_copies=held_copies,
        held_copy_bytes=held_copy_bytes,
        # The unsaved work of a computer is Annotation's own, so a repair keeps or drops it there.
        local_work=AnnotationKeptWork(
            parts.unsaved_work, AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION))
        ),
        # The queries on media join Media's rows with what other modules hold: a field's sequence
        # and a partition's scope from Annotation, surveys and deployments from the Field register,
        # and the dataset versions and runs from Models and datasets. Each read goes to the view
        # of its owner, opened read-only, so a view that its task builds later answers with no
        # change here (D-1057; C13 of D-1066).
        queries=MediaQueryViews(
            parts.own,
            FieldOfASequenceView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            SurveyView(register),
            DeploymentView(register),
            BatchView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            DatasetVersionView(OwnerFile.of(parts.folder, Module.MODELS)),
            InferenceRunView(OwnerFile.of(parts.folder, Module.MODELS)),
            MessageView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            BlankingView(
                OwnerFile.of(parts.folder, Module.SYNCHRONISATION),
                OwnerFile(parts.folder / OUTBOX_FILE),
            ),
        ),
    )
    service = MediaService(parts.own, ports)
    _add_starts(parts, ports, cloud, service)
    return service


def _add_starts(
    parts: ComposedModule, ports: MediaPorts, cloud: SignedInMediaCloud, service: MediaService
) -> None:
    """Add the work of Media that the core runs by itself, over the service's own ports."""
    assignment_media = AssignmentMedia(parts.own, ports, MEDIA_ADAPTERS.in_store(parts.own))
    local_copy = LocalCopy(parts.own, ports)
    erased = ErasedFiles(parts.own, ports)
    retained = RetainedFiles(parts.own, ports)
    # Each start first does its work on this computer and then asks for the cloud store. A store
    # without rclone's names is out of reach, as before a sign-in, so after a silent store the
    # starts end there (UC-10 V1).
    out_of_reach = SignedInMediaCloud(None, parts.exchange.folders, recorded_paths(parts.own))
    for moment, reach in (
        (StartMoment.ARRIVAL, cloud),
        (StartMoment.SILENT_STORE, out_of_reach),
    ):
        # An erased file leaves this computer first, so no later start of the moment reads it.
        parts.starts.add(moment, partial(erased.start, parts.apart, reach.listing_now))
        parts.starts.add(moment, partial(retained.start, parts.apart, reach, reach.listing_now))
        parts.starts.add(moment, partial(assignment_media.start, parts.apart, reach))
        parts.starts.add(moment, partial(local_copy.start, parts.apart, reach))
    # A removal reached this computer in an earlier run of PACHA, and D-769 erases at the start,
    # before a call could open the copy. The exchange at the opening may bring the removal too.
    parts.starts.add(StartMoment.BEFORE_CALLS, local_copy.erase_if_access_lost)
    parts.starts.add(StartMoment.OPENING, local_copy.erase_if_access_lost)
    check = store_check_start(parts.own, ports, cloud, parts.apart, parts.notices)
    parts.starts.add(StartMoment.COMPLETED_EXCHANGE, check)
    recycle_bin = RecycleBin(parts.own, ports, service.change_file_state)
    parts.starts.add(StartMoment.COMPLETED_EXCHANGE, recycle_bin.erase_due)
