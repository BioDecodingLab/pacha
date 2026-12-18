"""Compose the service of Publication and analysis from the parts that the start-up gives it.

Each module's service is composed in a file of its own beside ``core.py``. The parts that only the
export needs, such as DuckDB's files, the staging folder and the destination, live here and change
no other module's composition.
"""

from pathlib import Path
from typing import Final, Protocol

from pacha.local_api.handing_outbox import HandingOutbox
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.publication.destination import FolderDestination
from pacha.publication.ports import ExportPorts, PublicationPorts
from pacha.publication.service import Publication
from pacha.publication.staging import Staging
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.views import (
    AnalysisFiles,
    ConsensusRuleView,
    DeploymentView,
    FieldView,
    OrganisationView,
    OwnerFile,
    PackageView,
    RecordFileView,
)
from pacha.shared_kernel.work import BackgroundWork, WorkApart

DUCKDB_EXTENSIONS_FOLDER: Final = "duckdb-extensions"
"""The folder of the data folder that holds DuckDB's sqlite extension, which the installer fills
(task P1-DUCKDB). DuckDB never fetches the extension while PACHA runs (C17 of D-1066)."""
STAGING_FOLDER: Final = "export-staging"
"""The folder of the data folder where an export builds its packages before they leave."""
_ANALYSED: Final = (Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION, Module.MODELS)
"""The files that an export reads together: the deployments, the media, the answers and, for the
level «models only», the runs that made each proposal."""


class PublicationParts(Protocol):
    """The parts of the start-up's composition that Publication's service reads.

    The start-up's ``ComposedModule`` offers them. The protocol names the seven parts that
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


def publication_wiring(parts: PublicationParts) -> Publication:
    """Make the service of Publication and analysis from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose records reach the bus as soon as the outbox keeps them.
    """
    staging = Staging(parts.folder / STAGING_FOLDER)
    export = ExportPorts(
        files=AnalysisFiles(parts.folder, _ANALYSED, parts.folder / DUCKDB_EXTENSIONS_FOLDER),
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
        # Only Synchronisation and membership writes the organisation, so Publication reads it
        # from that module's file, opened read-only (D-1057).
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        export=export,
    )
    return Publication(ports)
