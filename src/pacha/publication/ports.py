"""The ports of Publication and analysis: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from typing import Protocol

from pacha.publication.domain import ExportDestination
from pacha.shared_kernel.dtos import AnalysisInputFile, ExportedPackage, ExportRequest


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
