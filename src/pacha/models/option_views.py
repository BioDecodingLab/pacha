"""The adapter that reads what a run may cover, through the views of the modules that own it.

The cards are Media's, the deployments the Field register's, and the batches and the fields
Annotation's. Each file is private to its module, so Models and datasets reads it only through a
read-only view (D-1038, D-1057). The adapter reads each list with one statement, so a season of
cards costs as many statements as one card.
"""

from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Self

from pacha.models.run_options import HeldBatchOption
from pacha.shared_kernel.dtos import BatchOption, CardOption, DeploymentOption
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import FieldNameReading
from pacha.shared_kernel.views import (
    BatchView,
    CardView,
    DeploymentView,
    FieldView,
    OwnerFile,
    SequenceView,
)


class RunOptionViews:
    """Serves OptionViews from the read-only views of Media, the Field register and Annotation."""

    def __init__(self, media: OwnerFile, register: OwnerFile, annotation: OwnerFile) -> None:
        """Open the views over the three owners' files.

        Args:
            media: Media's file.
            register: The Field register's file.
            annotation: Annotation's file.
        """
        self._cards = CardView(media)
        self._sequences = SequenceView(media)
        self._deployments = DeploymentView(register)
        self._batches = BatchView(annotation)
        self._fields = FieldView(annotation)

    @classmethod
    def in_folder(cls, folder: Path) -> Self:
        """Open the views over the owners' files in PACHA's data folder.

        Args:
            folder: The data folder, which holds one file per module.

        Returns:
            The adapter, which reads the files when a query asks.
        """
        return cls(
            OwnerFile.of(folder, Module.MEDIA),
            OwnerFile.of(folder, Module.FIELD_REGISTER),
            OwnerFile.of(folder, Module.ANNOTATION),
        )

    def imported_cards(self) -> list[CardOption]:
        """List every imported card, from Media."""
        return self._cards.imported_cards()

    def live_deployments(self) -> list[DeploymentOption]:
        """List every deployment that nobody deleted, from the Field register."""
        return self._deployments.live_deployments()

    def annotation_batches(self) -> list[HeldBatchOption]:
        """List every annotation batch that nobody deleted, with the cards of its sequences.

        Annotation knows which sequences a batch held and Media which card each came from, so
        the adapter joins the two readings (D-1057).
        """
        batches = self._batches.annotation_batches()
        card_of = self._sequences.cards_of(
            {sequence for batch in batches for sequence in batch.sequences}
        )
        return [
            HeldBatchOption(
                BatchOption(
                    batch=batch.batch,
                    code=batch.code,
                    # A sequence that a regrouping replaced has no media left, so no card.
                    cards=frozenset(card_of[each] for each in batch.sequences if each in card_of),
                ),
                coordinators_only=batch.coordinators_only,
            )
            for batch in batches
        ]

    def fields_named(self, fields: AbstractSet[ObservationFieldId]) -> list[FieldNameReading]:
        """Name the fields, with who may read each, from Annotation."""
        return self._fields.names_and_readers_of(fields)
