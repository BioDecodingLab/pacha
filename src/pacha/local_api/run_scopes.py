"""The sequences of what a person chose to run the models on, over the views of their owners.

Annotation holds the batches, Media the cards and the sequences of a deployment, and the Field
register the deployments of a survey, so the adapter reads each through its view (D-1038).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.models.run_ports import ScopedSequences
from pacha.shared_kernel.dtos import InferenceScope
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.views import BatchView, OwnerFile, SequenceView, SurveyView


@dataclass(frozen=True, slots=True)
class ViewRunScopes:
    """Serves ``RunScopes`` over the views of Annotation, Media and the Field register.

    Attributes:
        batches: Annotation's batches.
        sequences: Media's sequences.
        surveys: The Field register's surveys.
    """

    batches: BatchView
    sequences: SequenceView
    surveys: SurveyView

    @classmethod
    def in_folder(cls, folder: Path) -> Self:
        """Read the views over the module files of a data folder.

        Args:
            folder: The data folder, which holds one file per module.

        Returns:
            The adapter, which reads the files when a query asks.
        """
        return cls(
            BatchView(OwnerFile.of(folder, Module.ANNOTATION)),
            SequenceView(OwnerFile.of(folder, Module.MEDIA)),
            SurveyView(OwnerFile.of(folder, Module.FIELD_REGISTER)),
        )

    def sequences_in(self, scope: InferenceScope) -> list[ScopedSequences]:
        """List the sequences of what the person chose, one part for each batch.

        A complete batch holds no sequence any more, so a part lists every sequence that its batch
        ever held (UC-33 V2.1). One part with no batch holds the sequences of the cards, the
        deployments and the survey.

        Args:
            scope: The cards, deployments, survey and batches that the person chose.

        Returns:
            One part for each batch, in the order of the batches' identifiers, then one part with
            no batch, when the person chose a card, a deployment or a survey.
        """
        parts = [
            ScopedSequences(batch, _ordered(self.batches.sequences_ever_in(batch)))
            for batch in sorted(scope.batches, key=str)
        ]
        if scope.cards or scope.deployments or scope.survey is not None:
            deployments = set(scope.deployments)
            if scope.survey is not None:
                deployments |= self.surveys.get_deployments(scope.survey)
            chosen = self.sequences.of_cards(set(scope.cards)) | self.sequences.of_deployments(
                deployments
            )
            parts.append(ScopedSequences(None, _ordered(chosen)))
        return parts


def _ordered(sequences: set[SequenceId]) -> tuple[SequenceId, ...]:
    return tuple(sorted(sequences, key=str))
