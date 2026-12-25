"""The ports of Publication and analysis: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pacha.publication.destination import PackageLock
from pacha.publication.domain import ExportDestination
from pacha.publication.facts import FactsReading
from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import (
    AnalysisInputFile,
    DefaultLicences,
    ExportedPackage,
    ExportRequest,
    ReleaseRecord,
)
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import (
    AnalysisFiles,
    ConsensusRuleView,
    DeploymentView,
    FieldView,
    PackageView,
    RecordFileView,
)
from pacha.shared_kernel.work import BackgroundWork, WorkApart


class ExportDestinationPort(Protocol):
    """Hides the export destination behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); QA-7.
    """

    def write_package(
        self, request: ExportRequest, locks: Sequence[PackageLock] | None = None
    ) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: export_package 5.

        Args:
            request: The export's request.
            locks: What locks each package of a locked export, or None to make them from the
                request's password.
        """

    def lock_package(self, request: ExportRequest) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: export_package 6.
        """

    def packages_at(self, destination: ExportDestination) -> list[ExportedPackage]:
        """Asks this service for data and changes nothing.

        Steps that call it: list_exported_packages 2.
        """

    def analysis_files_at(self, destination: ExportDestination) -> list[AnalysisInputFile]:
        """Asks this service for data and changes nothing.

        Steps that call it: get_analysis_inputs 2.
        """

    def release_record_at(self, destination: ExportDestination) -> ReleaseRecord | None:
        """Asks this service for the signed record beside the analysis files, and changes nothing.

        Steps that call it: get_analysis_inputs 2.

        Returns:
            The record, or None when the destination holds no analysis input file of this computer.
        """


class CloudStanding(Protocol):
    """Tells how this computer stands with the cloud store (UC-11 E7, D-370).

    Synchronisation and membership keeps the log of exchanges and the outbox; a package for
    publication reads both before it writes, after the window synchronised.
    """

    def last_exchange_completed(self) -> bool:
        """Tell whether the last exchange of this computer ended without a failure.

        Returns:
            False also before the first exchange.
        """

    def records_waiting(self) -> int:
        """Count the records that still wait in the outbox.

        Returns:
            The number of records.
        """


class Roles(Protocol):
    """Synchronisation and membership's view of the roles that people hold in force."""

    def roles_in_force(self, person: PersonId) -> AbstractSet[Role]:
        """Give the roles that a person holds at the trusted time.

        Args:
            person: The person.

        Returns:
            The roles.
        """


class Outbox(Protocol):
    """The outbox of Synchronisation and membership, where each act's records wait to be sent.

    A command ends by appending its records here. PACHA's start wraps the kernel's RecordOutbox so
    that each append also hands the records to the bus, so the rows that a record gives change
    only when the subscriber of the module that owns them takes the record (D-1056, D-1057).
    """

    def append(self, *records: Record) -> None:
        """Keep the records of one act, in the order they were made.

        Args:
            *records: The records.
        """


class Organisations(Protocol):
    """Synchronisation and membership's view of the organisation, which only that module writes.

    Design source: D-1038 (a module reads another's data through its views); D-1057.
    """

    def default_licences(self) -> DefaultLicences:
        """Give the licences that every export starts with.

        Steps that call it: set_default_licences 2.

        Returns:
            Both licences, each an empty text while the organisation has set none.
        """

    def allows_clip_sound(self) -> bool:
        """Tell whether a clip may leave a package for publication with its sound (D-1006).

        Steps that call it: export_package.

        Returns:
            Whether a coordinator's signed choice allows it; False while none does.
        """

    def includes_people_media(self) -> bool:
        """Tell whether the files of media showing people may enter a package (D-961).

        Steps that call it: export_package.

        Returns:
            Whether a coordinator's signed choice allows them; False while none does.
        """


@dataclass(frozen=True, kw_only=True)
class ExportPorts:  # pylint: disable=too-many-instance-attributes  # One per outside part that an export reads or writes.
    """What an export needs beyond the outbox: the files it reads and the places it writes.

    Attributes:
        files: The files of the Field register, Media and Annotation, and Models and datasets for
            the level «models only», which DuckDB reads together and never writes (D-1050, D-1057).
        deployments: The Field register's view of deployments, which groups the surveys of a
            scope by sampling design (D-766).
        fields: Annotation's view of observation fields, which names the fields that a package
            carries as tags.
        packages: Publication's own view of its packages, which numbers the next version.
        rules: Annotation's view of the consensus rule in force.
        record_files: Synchronisation and membership's view of the record files that count.
        staging: The folder where an export builds and checks its packages before they leave.
        media_store: Media's local store, which holds each file under its relative path.
        destination: The only door to the folder where a package is written.
        work: The Desktop shell's list of background work, where a long export shows its progress
            (D-1055, D-1059).
        apart: The core's way to run the long part of an export on a thread of its own, so the
            core's thread keeps answering the window while the export runs (D-1055, D-1059).
        cloud: How this computer stands with the cloud store, which publication needs
            (UC-11 E7).
        facts: What a retry compares before it goes on (UC-11 E6.2).
        roles: Who holds which role in force, since a retry asks for a coordinator again.
    """

    files: AnalysisFiles
    deployments: DeploymentView
    fields: FieldView
    packages: PackageView
    rules: ConsensusRuleView
    record_files: RecordFileView
    staging: Staging
    media_store: Path
    destination: ExportDestinationPort
    work: BackgroundWork
    apart: WorkApart
    cloud: CloudStanding
    facts: FactsReading
    roles: Roles


@dataclass(frozen=True, kw_only=True)
class PublicationPorts:
    """What the service of Publication and analysis needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        organisations: Synchronisation and membership's view of the organisation.
        export: What an export reads and writes beyond the outbox.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    organisations: Organisations
    export: ExportPorts
