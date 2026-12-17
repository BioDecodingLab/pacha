"""The ports of Publication and analysis: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from dataclasses import dataclass
from typing import Protocol

from pacha.publication.domain import ExportDestination
from pacha.shared_kernel.dtos import (
    AnalysisInputFile,
    DefaultLicences,
    ExportedPackage,
    ExportRequest,
)
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock


class ExportDestinationPort(Protocol):
    """Hides the export destination behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); QA-7.
    """

    def write_package(self, request: ExportRequest) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: export_package 5.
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
class PublicationPorts:
    """What the service of Publication and analysis needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        organisations: Synchronisation and membership's view of the organisation.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    organisations: Organisations
