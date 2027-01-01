"""The adapter of ChangeViews: what other modules hold about media that changed after import.

Annotation owns the answers and the batches, Models and datasets the dataset versions, the Field
register the stations and the Desktop shell the tasks, so Media reads each through its owner's
view, opened read-only, and never writes another module's file (D-1038, D-1057). The adapter
keeps a file of its own, since adapters.py nears Pylint's limit of 1,000 lines for one module.
"""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import ArchiveSource, DatasetVersionMark
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
    TaskId,
)
from pacha.shared_kernel.views import (
    BatchView,
    DatasetVersionView,
    ObservationView,
    OwnerFile,
    StationView,
    TaskView,
)


@dataclass(frozen=True)
class OwnersChangeViews:
    """Serves ChangeViews from the views of the modules that own the data.

    Attributes:
        answers: The view of the observations, over Annotation's file.
        batches: The view of the batches, over Annotation's file.
        stations: The view of the stations, over the Field register's file.
        versions: The view of the dataset versions, over the file of Models and datasets.
        tasks: The view of the list of background work, over the shell's file, where that list
            lives (D-1059).
    """

    answers: ObservationView
    batches: BatchView
    stations: StationView
    versions: DatasetVersionView
    tasks: TaskView

    @classmethod
    def over(cls, folder: Path) -> Self:
        """Make the adapter over the owners' files of a data folder.

        Args:
            folder: The data folder, which holds the files of Annotation, the Field register,
                Models and datasets and the shell; the views only read them.

        Returns:
            The adapter.
        """
        annotation = OwnerFile.of(folder, Module.ANNOTATION)
        return cls(
            answers=ObservationView(annotation),
            batches=BatchView(annotation),
            stations=StationView(OwnerFile.of(folder, Module.FIELD_REGISTER)),
            versions=DatasetVersionView(OwnerFile.of(folder, Module.MODELS)),
            tasks=TaskView(OwnerFile.of(folder, Module.DESKTOP_SHELL)),
        )

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Give the people who answered a sequence, except by an answer refused on arrival.

        Args:
            sequence: The sequence.

        Returns:
            The answers' authors; empty when nobody answered it.
        """
        return self.answers.authors_of(sequence)

    def code_of(self, batch: BatchId) -> BatchCode:
        """Give the readable code of a batch.

        Args:
            batch: The batch that holds a sequence.

        Returns:
            The batch's code.

        Raises:
            UnknownIdentifierError: When Annotation's file holds no such batch.
        """
        codes = self.batches.codes_of({batch})
        if not codes:
            message = f"Annotation holds no batch {batch}"
            raise UnknownIdentifierError(message)
        return BatchCode(codes[0])

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Tell whether the station of a deployment is protected (D-949).

        Args:
            deployment: The deployment.

        Returns:
            True when the station has a protection date.

        Raises:
            UnknownIdentifierError: When the Field register holds no such deployment.
        """
        return self.stations.is_protected_at(deployment)

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Give each dataset version that holds one of the media now at another station.

        Args:
            media: The media that a move moved.

        Returns:
            One mark per such version, with its evaluations and those media.
        """
        return tuple(self.versions.marks_for(set(media)))

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Give when the card's latest import on this computer started, its archive's included.

        Args:
            card_label: The card's name, from its folder.

        Returns:
            When the import's task joined the list, by PACHA's trusted time (D-371).

        Raises:
            UnknownIdentifierError: When this computer lists no import of the card.
        """
        return self.tasks.import_started_at(card_label)

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Give the task of the archive's latest import on this computer (UC-50).

        Args:
            source: The archive.

        Returns:
            The task.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the archive.
        """
        return self.tasks.import_task_of(source)
