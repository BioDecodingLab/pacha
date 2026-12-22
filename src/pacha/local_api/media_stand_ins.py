"""The stand-in that serves each part of Media's service that a later task builds.

Each call raises NotImplementedError through ``not_built`` of ``stand_ins.py``, which the local
API answers as an operation that its task has not built (501, D-1114). Media's stand-in keeps a
file of its own, because beside the other modules' stand-ins it once went over Pylint's limit of
1,000 lines for one module.
"""

import datetime as dt

from pacha.local_api.stand_ins import not_built
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    DatasetVersionMark,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
    TaskId,
)


class MediaPartsNotBuilt:
    """Serves ChangeViews, the one port of Media that no adapter serves yet.

    ChangeViews reads what other modules hold about media that changed after their import: the
    answers, the batches, the dataset versions, the stations and the tasks. It waits for its
    adapter over the owners' views (D-1038). Until then each call raises NotImplementedError,
    which the local API answers as an operation that its task has not built (501).
    """

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Refuse to name a sequence's authors, since no adapter reads Annotation's view.

        Args:
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del sequence  # No adapter reads the answers.
        not_built("the authors of a sequence's answers")

    def code_of(self, batch: BatchId) -> BatchCode:
        """Refuse to name a batch's code, since no adapter reads Annotation's view.

        Args:
            batch: The batch.

        Raises:
            NotImplementedError: Always.
        """
        del batch  # No adapter reads the batches.
        not_built("the code of a batch")

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Refuse to tell a station's protection, since no view of the Field register gives it yet.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No view of the Field register gives a station's protection.
        not_built("the protection of a station")

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Refuse to mark dataset versions, since no adapter reads Models and datasets.

        Args:
            media: The moved media.

        Raises:
            NotImplementedError: Always.
        """
        del media  # No adapter reads the dataset versions.
        not_built("the dataset versions of moved media")

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Refuse to date a card's latest import, since no adapter reads the shell's tasks.

        Args:
            card_label: The card's label.

        Raises:
            NotImplementedError: Always.
        """
        del card_label  # No adapter reads the tasks.
        not_built("the start of a card's import")

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Refuse to name an archive's import task, since no adapter reads the shell's tasks.

        Args:
            source: The archive.

        Raises:
            NotImplementedError: Always.
        """
        del source  # No adapter reads the tasks.
        not_built("the import task of an archive")
