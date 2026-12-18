"""The staging folder, where an export builds its packages before anything reaches the destination.

An export writes each package into a folder of the data folder and validates it there. A task
copies the package to the destination only when its problems are empty, so a package that fails
Camtrap DP validation leaves nothing behind outside PACHA's own folder (UC-11 main.4, E3, E6).
Each export owns a folder that no other export reads, so two exports at once never meet, and the
folder is deleted when the export ends, whatever the end, unless the export asks to keep its
finished files because the destination could not take them (UC-11 E6, D-880).
"""

import contextlib
import logging
import shutil
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.publication.camtrap_dp import write_package
from pacha.publication.checks import Problem, validate_package
from pacha.publication.descriptor import package_name
from pacha.publication.metadata import PackageMetadata
from pacha.publication.package import FilePlan, StagedFiles, stage_files
from pacha.publication.rows import PackageSources
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.errors import InvalidInputError

_LOG: Final = logging.getLogger(__name__)

_REQUEST_INPUT: Final = "request"
"""The input of ``export_package`` that a refused second export names."""

KEPT_FOLDER: Final = "kept"
"""The folder of the staging folder that holds the finished files of an export that the
destination could not take, until a coordinator retries or discards them (UC-11 E6)."""


@dataclass(frozen=True, slots=True)
class FileCopy:
    """What a package needs to copy the files that leave into its folder.

    Attributes:
        plan: The files that leave, which ``package.plan_files`` decided.
        store: Media's local store, which holds each file under its relative path.
        after_each: Called after each file that was copied, so the export can report its progress
            and stop where it is; it raises to stop.
    """

    plan: FilePlan
    store: Path
    after_each: Callable[[], None] | None = None


@dataclass(frozen=True, slots=True)
class StagedPackage:  # pylint: disable=too-many-instance-attributes  # One per fact that the checks and the records of an export read.
    """One package that an export built and validated.

    Attributes:
        name: The package's name, which is also the name of its folder.
        folder: The folder that holds the package's files.
        problems: Where the package breaks Camtrap DP; empty when it validates.
        design: The sampling design that the package holds.
        sources: The rows as the package's tables hold them, with the place of each copied file.
        exact_places: The exact place of each station before the rows lost them, which the scan
            for exact coordinates looks for in the package's files.
        files: What copying the files gave, or None when the package copied none.
    """

    name: str
    folder: Path
    problems: tuple[Problem, ...]
    design: SamplingDesign
    sources: PackageSources
    exact_places: tuple[Position, ...] = ()
    files: StagedFiles | None = None

    @property
    def valid(self) -> bool:
        """Whether the package validates, which is the condition for copying it out."""
        return not self.problems


class StagedExport:
    """The folder of one export, which holds the folder of each package that the export builds."""

    def __init__(self, folder: Path) -> None:
        """Keep the export's folder.

        Args:
            folder: The folder of this export, which exists and is empty.
        """
        self._folder = folder
        self._packages: list[StagedPackage] = []
        self.kept = False

    @property
    def packages(self) -> tuple[StagedPackage, ...]:
        """The packages that this export built, in the order it built them."""
        return tuple(self._packages)

    def add(
        self,
        sources: PackageSources,
        metadata: PackageMetadata,
        *,
        copy: FileCopy | None = None,
        exact_places: Iterable[Position] = (),
    ) -> StagedPackage:
        """Write a package into a folder of its own and validate it.

        Args:
            sources: What the package holds.
            metadata: What no table holds.
            copy: The files to copy into the package before its tables name them, or None for a
                package that copies none.
            exact_places: The exact place of each station, which the scan for exact coordinates
                looks for later.

        Returns:
            The package, with the problems that the validation found.

        Raises:
            FileExistsError: When this export already holds a package of that name, which means
                two packages of one export share a title and a sampling design.
        """
        name = package_name(metadata.title, sources.design)
        folder = self._folder / name
        folder.mkdir()
        # The copy comes first because it gives each row the place of its file, which the tables
        # write, and turns a file that stayed out into a reference that is not public.
        copied = None
        if copy is not None:
            copied = stage_files(sources, copy.plan, copy.store, folder, after_each=copy.after_each)
            sources = copied.sources
        write_package(folder, sources, metadata)
        staged = StagedPackage(
            name,
            folder,
            validate_package(folder),
            sources.design,
            sources,
            tuple(exact_places),
            copied,
        )
        self._packages.append(staged)
        return staged

    def keep(self, kept_folder: Path) -> None:
        """Move the folder of this export out of the staging folder, so it outlives the export.

        The destination may lack room or fail halfway, and the finished files stay on this
        computer in `export-staging/kept/`, beside the copy of the coordinators' folder (UC-11 E6,
        D-880).

        Args:
            kept_folder: The folder to move to, which does not exist and whose parent does.
        """
        shutil.move(self._folder, kept_folder)
        self._folder = kept_folder
        self.kept = True


class Staging:
    """The staging folder of one data folder."""

    def __init__(self, folder: Path) -> None:
        """Keep the staging folder, which each export fills with a folder of its own.

        Args:
            folder: The staging folder, such as a folder of the data folder; it need not exist yet.
        """
        self._folder = folder
        self._open: dict[ExportRequest, StagedExport] = {}

    @contextlib.contextmanager
    def export(self) -> Iterator[StagedExport]:
        """Open the folder of a new export and delete it, with every package in it, at the end.

        The folder goes away when the block ends by an error, a cancel or a copy that finished,
        so nothing that an export staged outlives it. A file that the system refuses to delete is
        logged as a warning with its path, and the block still ends as it would have. A task that
        must keep the finished files after a failed copy moves them out before the block ends
        (UC-11 E6).

        Yields:
            The export's folder, which is empty.
        """
        folder = self._folder / uuid.uuid4().hex
        folder.mkdir(parents=True)
        export = StagedExport(folder)
        try:
            yield export
        finally:
            # A folder that cannot be deleted must not hide the error that ended the export, and
            # must not pass unseen when the export ended well: an internal package may hold exact
            # places (UC-11 main.2), so the log names what stayed behind.
            if not export.kept:
                shutil.rmtree(folder, onexc=_log_leftover)

    @contextlib.contextmanager
    def export_for(self, request: ExportRequest) -> Iterator[StagedExport]:
        """Open the folder of the export that a request asks for, and let ``staged`` find it.

        The destination receives only the request (``ExportDestinationPort.write_package``), so
        it reads the packages to copy through this folder, by the request that made them.

        Args:
            request: The export's request.

        Yields:
            The export's folder, which is empty.

        Raises:
            InvalidInputError: When an export of the same request still runs, as after a second
                click on the button. The destination finds the packages by the request alone, so
                two exports of one request would write each other's packages.
        """
        with self.export() as export:
            # One step both tests and claims the request, so two exports of it at once cannot both
            # pass. The refused export's folder goes with its context.
            if self._open.setdefault(request, export) is not export:
                message = "an export of this request is already running"
                raise InvalidInputError(_REQUEST_INPUT, message)
            try:
                yield export
            finally:
                del self._open[request]

    def staged(self, request: ExportRequest) -> StagedExport:
        """Give the export that a request is building now.

        Args:
            request: The export's request.

        Returns:
            The export, with the packages that it built so far.

        Raises:
            LookupError: When no export of that request is open.
        """
        found = self._open.get(request)
        if found is None:
            message = "no export of this request is open in the staging folder"
            raise LookupError(message)
        return found

    def keep(self, export: StagedExport) -> Path:
        """Keep the finished files of an export in the folder of kept exports.

        Args:
            export: An export that this staging opened and that has not ended.

        Returns:
            The folder that holds the export's files now.
        """
        kept = self._folder / KEPT_FOLDER
        kept.mkdir(parents=True, exist_ok=True)
        target = kept / uuid.uuid4().hex
        export.keep(target)
        return target


def _log_leftover(_delete: Callable[..., object], path: str, failure: BaseException) -> None:
    """Log a file or folder of the export that the deletion could not remove."""
    _LOG.warning("a staged export left %s behind: %s", path, type(failure).__name__)
