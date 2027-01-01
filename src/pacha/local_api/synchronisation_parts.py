"""Compose the service of Synchronisation and membership from the parts that the start-up gives.

Synchronisation's composition keeps a file of its own, as every module's does (C13 of D-1066; the
arbiter's ruling of 17 December 2026 under D-1114). A task that wires Synchronisation and
membership changes this file alone, so ``core.py`` stays under Pylint's limit of 1,000 lines.
"""

from pathlib import Path
from typing import Final

from pacha.annotation.answer_records import ANSWER_RECORD_TYPES
from pacha.field_register.records import at_protected_position
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.exchange_announcements import AnnouncedExchange, exchange_announcer
from pacha.local_api.media_views import media_view
from pacha.local_api.person_assignments import PersonAssignments
from pacha.media.shared_copies import shared_copy_of
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import (
    AnswerView,
    BackupView,
    ComputerView,
    DeploymentView,
    EpicollectEntryView,
    FieldView,
    ModelsView,
    OwnerFile,
    PeopleView,
    StationView,
)
from pacha.synchronisation.activity_views import PersonActivityViews
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.blankings import StationTexts
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import ExchangeParts, FoundedExchange
from pacha.synchronisation.key_trust import TrustedKeys
from pacha.synchronisation.media_upload import UploadParts
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.unsent_answers import UnsentAnswerParts, UnsentAnswers
from pacha.synchronisation.waiting_records import ThisComputersWaiting

OUTGOING_FOLDER: Final = "outgoing"
"""The folder of PACHA's data folder where a packed record file waits until the store holds it."""


def synchronisation_wiring(parts: ComposedModule) -> Synchronisation:
    """Make the service of Synchronisation and membership from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose founding and exchange reach one cloud store and whose exchanges every
        window hears of.
    """
    adapters = SYNCHRONISATION_ADAPTERS
    secrets = parts.secrets
    # The founding and the exchange reach one cloud store, so the files that a founding writes
    # are the ones that the exchange lists (D-263, D-583).
    exchange = FoundedExchange(
        ExchangeParts(
            own=parts.own,
            outbox=parts.outbox,
            bus=parts.bus,
            work=parts.work,
            clock=parts.clock,
            secrets=secrets,
            services=parts.exchange,
            outgoing=parts.folder / OUTGOING_FOLDER,
            # The third folder follows only an act that Annotation counts, so the exchange reads
            # Annotation's judgement from its file, opened read-only (D-955, D-1057).
            fields=FieldView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            notices=parts.notices,
            # The Field register says which stations are protected and writes the coarser body, so
            # one rule gives the position at about 11 km (D-998, D-1057, C14 of D-1066).
            stations=StationTexts(
                stations=StationView(OwnerFile.of(parts.folder, Module.FIELD_REGISTER)),
                coarser=at_protected_position,
            ),
            # The upload reads the card files through Media's view and writes a GPS photo's
            # shared copy with Media's own function, so both modules make the same bytes
            # (D-881, C14 of D-1066). It sends on a thread of its own (D-1059).
            uploads=UploadParts(
                media=media_view(parts.folder), shared_copy_of=shared_copy_of, apart=parts.apart
            ),
        )
    )
    # Every exchange is named to the window at its start and at its end, so the pill reads its
    # standing again however the exchange ends (UC-10, D-1114).
    announced = AnnouncedExchange(exchange, exchange_announcer(parts.changes))
    collaborators = Collaborators(
        storage=parts.storage,
        secrets=secrets,
        clock=parts.clock,
        settings=LocalSettings(adapters.interface_locale()),
        outbox=parts.outbox,
        bus=parts.bus,
        assignments=PersonAssignments(OwnerFile.of(parts.folder, Module.ANNOTATION), parts.people),
        disk_lock=OsDiskLock(parts.folder),
        exchange=announced,
        activity=person_activity(parts.folder, parts.people),
        waiting=ThisComputersWaiting(parts.own, parts.outbox, parts.exchange.folders),
        # Annotation knows the answers that arrived and do not count. The list of late acts reads
        # them from its file, opened read-only (CE-7, D-1057).
        annotation=AnswerView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        people_read=parts.seen.people,
        fields=FieldView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
    )
    return Synchronisation(parts.own, collaborators)


def person_activity(folder: Path, people: PeopleView) -> PersonActivityViews:
    """Make the reads of a person's work and of the backups that may hold her files.

    Args:
        folder: PACHA's data folder, which holds one file per module.
        people: The view of the people, which tells when a person's files were erased.

    Returns:
        The adapter over the views of Media, the Field register and Models and datasets.
    """
    # Each count lies in the file of the module that owns the rows, opened read-only (D-1057).
    register = OwnerFile.of(folder, Module.FIELD_REGISTER)
    return PersonActivityViews(
        backups=BackupView(OwnerFile.of(folder, Module.MEDIA), people, DeploymentView(register)),
        media=media_view(folder),
        entries=EpicollectEntryView(register),
        models=ModelsView(OwnerFile.of(folder, Module.MODELS)),
    )


def unsent_answers_of(parts: ComposedModule) -> UnsentAnswers:
    """Make what saves a person's unsent answers once she loses her access (D-769, D-929).

    Args:
        parts: What the start-up gives Synchronisation and membership.

    Returns:
        The writer of the file, over the outbox, the module's own file and Annotation's fields.
    """
    return UnsentAnswers(
        UnsentAnswerParts(
            own=parts.own,
            outbox=parts.outbox,
            secrets=parts.secrets,
            access=ComputerView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
            answer_types=ANSWER_RECORD_TYPES,
            fields=FieldView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            keys=TrustedKeys(parts.own, parts.exchange.extra_keys),
            clock=parts.clock,
            documents=SYNCHRONISATION_ADAPTERS.documents_folder(),
        )
    )
