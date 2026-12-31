"""Compose the service of Publication and analysis from the parts that the start-up gives it.

Each module's service is composed in a file of its own beside ``core.py``. The parts that only the
export needs, such as the files that DuckDB reads, the staging folder and the destination, live
here and change no other module's composition.
"""

from pathlib import Path
from typing import Final, Protocol

from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.module_starts import ModuleStarts, StartMoment
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.publication.destination import FolderDestination
from pacha.publication.facts import DataFolderFacts
from pacha.publication.ports import ExportPorts, PublicationPorts
from pacha.publication.service import Publication
from pacha.publication.staging import Staging
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import OUTBOX_FILE, RecordOutbox, TrustedClock
from pacha.shared_kernel.views import (
    AnalysisFiles,
    ConsensusRuleView,
    DeploymentView,
    ExchangeLogView,
    FieldView,
    OrganisationView,
    OutboxView,
    OwnerFile,
    PackageView,
    PeopleView,
    RecordFileView,
)
from pacha.shared_kernel.work import BackgroundWork, WorkApart

STAGING_FOLDER: Final = "export-staging"
"""The folder of the data folder where an export builds its packages before they leave."""
_ANALYSED: Final = (Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION, Module.MODELS)
"""The files that an export reads together: the deployments, the media, the answers and, for the
level «models only», the runs that made each proposal."""


class StoreStanding:
    """Reads how this computer stands with the cloud store from Synchronisation's views."""

    def __init__(self, folder: Path) -> None:
        """Keep the views over the module's file and its outbox's file.

        Args:
            folder: PACHA's data folder.
        """
        self._exchanges = ExchangeLogView(OwnerFile.of(folder, Module.SYNCHRONISATION))
        self._outbox = OutboxView(OwnerFile(folder / OUTBOX_FILE))

    def last_exchange_completed(self) -> bool:
        """Tell whether the last exchange of this computer ended without a failure.

        Returns:
            False also before the first exchange.
        """
        return self._exchanges.last_exchange_completed()

    def records_waiting(self) -> int:
        """Count the records that still wait in the outbox.

        Returns:
            The number of records.
        """
        return self._outbox.size()


class PublicationParts(Protocol):
    """The parts of the start-up's composition that Publication's service reads.

    The start-up's ``ComposedModule`` offers them. The protocol names the nine parts that
    Publication reads, so the builder's signature shows what the service needs and none of the
    parts that only the other modules take.
    """

    @property
    def folder(self) -> Path:
        """PACHA's data folder, which holds one file per module."""

    @property
    def outbox(self) -> RecordOutbox:
        """The outbox, where every new record waits until it is sent (D-577)."""

    @property
    def bus(self) -> RecordBus:
        """The bus that hands each record to its subscribers (D-1056)."""

    @property
    def clock(self) -> TrustedClock:
        """The time that PACHA trusts (D-371)."""

    @property
    def key(self) -> ComputerKeyId:
        """This computer's key, which names the author's computer in every record (D-580)."""

    @property
    def work(self) -> BackgroundWork:
        """The Desktop shell's list of background work, where an export shows its progress."""

    @property
    def apart(self) -> WorkApart:
        """The core's runner of long work on threads of its own (D-1059)."""

    @property
    def people(self) -> PeopleView:
        """Who holds which role in force, at the trusted time."""

    @property
    def starts(self) -> ModuleStarts:
        """Where a module adds the work that it owes the running core."""


def publication_wiring(parts: PublicationParts) -> Publication:
    """Make the service of Publication and analysis from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose records reach the bus as soon as the outbox keeps them.
    """
    staging = Staging(parts.folder / STAGING_FOLDER)
    # Only Synchronisation and membership writes the organisation, so Publication reads it from
    # that module's file, opened read-only (D-1057).
    organisations = OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION))
    export = ExportPorts(
        cloud=StoreStanding(parts.folder),
        facts=DataFolderFacts(parts.folder, parts.people, organisations),
        roles=parts.people,
        files=AnalysisFiles(parts.folder, _ANALYSED),
        # Each view reads the file of the module that owns the data, opened read-only (D-1057).
        deployments=DeploymentView(OwnerFile.of(parts.folder, Module.FIELD_REGISTER)),
        fields=FieldView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        packages=PackageView(OwnerFile.of(parts.folder, Module.PUBLICATION)),
        rules=ConsensusRuleView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        record_files=RecordFileView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        staging=staging,
        media_store=parts.folder / MEDIA_STORE_FOLDER,
        destination=FolderDestination(staging),
        work=parts.work,
        apart=parts.apart,
    )
    ports = PublicationPorts(
        # A module that writes a record does not know which modules react to it, so each append
        # hands the records to the bus, as the other modules' appends do (D-1056). Each handler
        # decides what a waiting record changes; the licence handler waits for its arrival (D-370).
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=organisations,
        export=export,
    )
    service = Publication(ports)
    # A power cut leaves a stopped export's files in the clear, so the opening locks them; each
    # call may hold a retry or a dismissal, which no module hears of by itself (UC-11 E6.2).
    parts.starts.add(StartMoment.OPENING, service.stopped.take_up_after_opening)
    parts.starts.add(StartMoment.CALL, service.stopped.take_up_retries)
    return service
