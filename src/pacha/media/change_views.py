"""The adapter of ChangeViews: what other modules hold about media that changed after import.

Annotation owns the answers and the batches, Models and datasets the dataset versions, the Field
register the stations and the Desktop shell the tasks, so Media reads each through its owner's
view, opened read-only, and never writes another module's file (D-1038, D-1057). The adapter
keeps a file of its own, since adapters.py nears Pylint's limit of 1,000 lines for one module.
"""

import datetime as dt
from pathlib import Path
from typing import NoReturn

from pacha.shared_kernel.dtos import ArchiveSource, DatasetVersionMark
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
from pacha.shared_kernel.views import OwnerFile, TaskView


def _no_view(read: str) -> NoReturn:
    """Refuse a read that no owner's view serves yet; the local API answers 501 (D-1114)."""
    message = f"no view gives Media {read} yet"
    raise NotImplementedError(message)


class OwnersChangeViews:
    """Serves ChangeViews from the views of the modules that own the data.

    The two reads of the import tasks go through the shell's TaskView, since the list of
    background work lives in the shell's file (D-1059). Each of the other four reads raises
    NotImplementedError until a task gives it its owner's view.
    """

    def __init__(self, tasks: TaskView) -> None:
        """Keep the view that the reads of the import tasks go through.

        Args:
            tasks: The view of the list of background work, over the shell's file.
        """
        self._tasks = tasks

    @classmethod
    def over(cls, folder: Path) -> "OwnersChangeViews":
        """Open the owners' views over their files in a data folder.

        Args:
            folder: The data folder, which holds the shell's file; the views only read it.

        Returns:
            The adapter.
        """
        return cls(TaskView(OwnerFile.of(folder, Module.DESKTOP_SHELL)))

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Refuse to name a sequence's authors, since no view of Annotation's answers serves Media.

        Args:
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del sequence  # No view reads the answers.
        _no_view("the authors of a sequence's answers")

    def code_of(self, batch: BatchId) -> BatchCode:
        """Refuse to name a batch's code, since no view of Annotation's batches serves Media.

        Args:
            batch: The batch.

        Raises:
            NotImplementedError: Always.
        """
        del batch  # No view reads the batches' codes.
        _no_view("the code of a batch")

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Refuse to tell a station's protection, since no view of the Field register gives it.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No view reads a station's protection.
        _no_view("the protection of a station")

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Refuse to mark dataset versions, since no view of Models and datasets serves Media.

        Args:
            media: The moved media.

        Raises:
            NotImplementedError: Always.
        """
        del media  # No view reads the dataset versions.
        _no_view("the dataset versions of moved media")

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Give when the card's latest import on this computer started, its archive's included.

        Args:
            card_label: The card's name, from its folder.

        Returns:
            When the import's task joined the list, by PACHA's trusted time (D-371).

        Raises:
            UnknownIdentifierError: When this computer lists no import of the card.
        """
        return self._tasks.import_started_at(card_label)

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Give the task of the archive's latest import on this computer (UC-50).

        Args:
            source: The archive.

        Returns:
            The task.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the archive.
        """
        return self._tasks.import_task_of(source)
