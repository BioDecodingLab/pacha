"""The world of the scenarios of UC-11, Export the dataset: three modules over one data folder.

Publication, Annotation and Media each keep a file of their own in the data folder (D-1057), and
a coordinator's export screen asks all three. The world opens the real services of Publication,
Annotation and Media over that one folder, with the invented season of
tests/support/publication_season.py in the files of the Field register, Media and Annotation, and
lets a flow of the use case arrange more rows beside it. Media keeps its file in the sub-folder
``media`` of its world, so the data folder of the other two is that sub-folder.
"""

import contextlib
import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Final, Self

from pacha.annotation.service import Annotation
from pacha.publication.destination import FolderDestination
from pacha.publication.ports import ExportDestinationPort
from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import ExportRequest, ExportScope
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.work import WorkApart
from tests.support.annotation import PartitionWorld
from tests.support.coordinators import FakeCoordinators
from tests.support.export_fakes import FailingApart, FillingDrive
from tests.support.export_scope import EAST, SURVEY, WEST, arrange_scope_state, media_view
from tests.support.media_world import MediaWorld
from tests.support.module_files import ModuleFiles
from tests.support.publication import PublicationWorld
from tests.support.publication_season import OFFSET, Season

SEASON_MEDIA_PATHS: Final = tuple(
    PurePosixPath("cards") / name
    for name in (
        "IMG_0001.JPG",
        "IMG_0002.JPG",
        "IMG_0004.JPG",
        "IMG_0005.JPG",
        "ST09_0001.JPG",
    )
)
"""Where the local store keeps the files of the season's five media that a package may name."""


@dataclass
class ExportWorld:  # pylint: disable=too-many-instance-attributes  # One per part that a flow reads.
    """One scenario's computer: the three services of the export's screen and the files beneath.

    Attributes:
        publication: Publication's world, which founds the organisation and holds its coordinator.
        media: Media's world, whose file and store the other two read.
        annotation: Annotation's world, wired to Media's real view.
        files: The helper that writes rows into the data folder's files.
        season: The season's identifiers.
        coordinator: The coordinator of the organisation, whom the scenarios call Greta.
        scope: The scope that the scenario's coordinator chose.
        request: The export request that the scenario's coordinator is making, once given.
        failure: The refusal that the last export raised, or None.
        saved: The default licences that the scenario's coordinator saved, or None.
        notes: What a step keeps for the steps after it, by name.
        stack: Closes with the world what a step opens later.
    """

    publication: PublicationWorld
    media: MediaWorld
    annotation: PartitionWorld
    files: ModuleFiles
    season: Season
    coordinator: PersonId
    scope: ExportScope
    request: ExportRequest | None = None
    failure: Exception | None = None
    stack: contextlib.ExitStack = field(default_factory=contextlib.ExitStack)
    saved: tuple[str, str] | None = None
    notes: dict[str, object] = field(default_factory=dict)

    @classmethod
    @contextlib.contextmanager
    def open(
        cls,
        folder: Path,
        *,
        destination: Callable[[Staging], ExportDestinationPort] = FolderDestination,
        apart: WorkApart | None = None,
    ) -> Iterator[Self]:
        """Open the three worlds over one data folder, arrange the season, and close at the end.

        Args:
            folder: A folder of the scenario's own.
            destination: Makes the destination from the staging folder; a folder of the disk by
                default, and a drive that fills up in the flow whose export stops.
            apart: The runner of the export's long work; one that runs it at once by default.

        Yields:
            The world.
        """
        with contextlib.ExitStack() as stack:
            media = stack.enter_context(MediaWorld.open(folder))
            data = folder / "media"
            publication = stack.enter_context(
                PublicationWorld.open(data, accepting=True, destination=destination, apart=apart)
            )
            coordinators = FakeCoordinators()
            annotation = stack.enter_context(PartitionWorld.open(data, coordinators=coordinators))
            files = ModuleFiles(data)
            season = arrange_scope_state(files)
            publication.arrange_export()
            media.reads.scope_offsets = {EAST: OFFSET, WEST: OFFSET}
            for path in SEASON_MEDIA_PATHS:
                media.store.copies[path] = b"a photo"
            media.people.give(media.coordinator, Role.COORDINATOR)
            annotation.people.give(publication.coordinator, Role.COORDINATOR)
            coordinators.coordinators.add(publication.coordinator)
            scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None)
            world = cls(
                publication, media, annotation, files, season, publication.coordinator, scope
            )
            world.notes["apart"] = apart
            world.stack = stack
            yield world

    @property
    def drive(self) -> FillingDrive:
        """The drive that the world of E6 was opened with, which its first example fills up."""
        destination = self.publication.destination
        assert isinstance(destination, FillingDrive)  # The world of E6 opens with it.
        return destination

    def open_until_the_end[T](self, opened: contextlib.AbstractContextManager[T]) -> T:
        """Open what a step needs, and close it with the world.

        Args:
            opened: The context to enter.

        Returns:
            What the context gives.
        """
        return self.stack.enter_context(opened)

    @property
    def apart(self) -> FailingApart:
        """The runner that the world of E6 was opened with, which stops its export halfway."""
        apart = self.notes["apart"]
        assert isinstance(apart, FailingApart)  # The world of E6 opens with it.
        return apart

    @property
    def annotation_service(self) -> Annotation:
        """Annotation's service, wired to Media's real view of the data folder."""
        return self.annotation.wired(media_view(self.files.folder))

    def asked(self, **changes: object) -> ExportRequest:
        """Make the request of an internal package of the scope, and keep it as the current one.

        Args:
            **changes: The fields of the request that the scenario is about.

        Returns:
            The request, which names the world's destination folder.
        """
        self.request = self.publication.request(scope=self.scope, **changes)
        return self.request

    def snapshot(self) -> bytes:
        """Digest what a step that only reads must leave as it found it."""
        digest = hashlib.sha256(self.publication.snapshot())
        digest.update(self.media.snapshot(with_list=False))
        digest.update(str(database_digest(self.annotation.own.connection)).encode())
        digest.update(str(sorted(self.files.folder.glob("destination/*"))).encode())
        return digest.digest()
