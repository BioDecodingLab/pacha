"""The staging folder, where an export builds its packages before anything reaches the destination.

An export writes each package into a folder of the data folder and validates it there. A task
copies the package to the destination only when its problems are empty, so a package that fails
Camtrap DP validation leaves nothing behind outside PACHA's own folder (UC-11 main.4, E3, E6).
Each export owns a folder that no other export reads, so two exports at once never meet, and the
folder is deleted when the export ends, whatever the end.
"""

import contextlib
import logging
import shutil
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.publication.camtrap_dp import write_package
from pacha.publication.checks import Problem, validate_package
from pacha.publication.descriptor import package_name
from pacha.publication.metadata import PackageMetadata
from pacha.publication.rows import PackageSources

_LOG: Final = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StagedPackage:
    """One package that an export built and validated.

    Attributes:
        name: The package's name, which is also the name of its folder.
        folder: The folder that holds the package's files.
        problems: Where the package breaks Camtrap DP; empty when it validates.
    """

    name: str
    folder: Path
    problems: tuple[Problem, ...]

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

    def add(self, sources: PackageSources, metadata: PackageMetadata) -> StagedPackage:
        """Write a package into a folder of its own and validate it.

        Args:
            sources: What the package holds.
            metadata: What no table holds.

        Returns:
            The package, with the problems that the validation found.

        Raises:
            FileExistsError: When this export already holds a package of that name, which means
                two packages of one export share a title and a sampling design.
        """
        name = package_name(metadata.title, sources.design)
        folder = self._folder / name
        folder.mkdir()
        write_package(folder, sources, metadata)
        return StagedPackage(name, folder, validate_package(folder))


class Staging:
    """The staging folder of one data folder."""

    def __init__(self, folder: Path) -> None:
        """Keep the staging folder, which each export fills with a folder of its own.

        Args:
            folder: The staging folder, such as a folder of the data folder; it need not exist yet.
        """
        self._folder = folder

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
        try:
            yield StagedExport(folder)
        finally:
            # A folder that cannot be deleted must not hide the error that ended the export, and
            # must not pass unseen when the export ended well: an internal package may hold exact
            # places (UC-11 main.2), so the log names what stayed behind.
            shutil.rmtree(folder, onexc=_log_leftover)


def _log_leftover(_delete: Callable[..., object], path: str, failure: BaseException) -> None:
    """Log a file or folder of the export that the deletion could not remove."""
    _LOG.warning("a staged export left %s behind: %s", path, type(failure).__name__)
