"""The adapter that gives Media's queries what other modules hold, through their views.

Annotation owns the fields and the batches, Models and datasets the dataset versions and the runs
of the models, and the Field register the surveys. Each module's file is private to it, so Media
reads their data only through the read-only views that the module's design names (D-1038, D-1057).
The adapter keeps each read one call to one view: when the owner of a view writes its body, the
query that depends on it answers with no change here (C12 and C13 of D-1066; QR1 in
docs/design/media.md).
"""

from pacha.shared_kernel.dtos import PartitionRequest, PreparationStage
from pacha.shared_kernel.enumerations import EvaluationLevel, InferenceRunState
from pacha.shared_kernel.identifiers import (
    BatchCode,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.views import (
    BatchView,
    DatasetVersionView,
    FieldOfASequenceView,
    InferenceRun,
    InferenceRunView,
    SurveyView,
)


def run_name(run: InferenceRun) -> str:
    """Name a run by its state and the sequences it covers, since the view gives it no name.

    A run has no label of its own: the design names the run after an import by its card and the
    others by what they covered (D-856). The window words the name in Spanish.

    Args:
        run: The run, as the view of Models and datasets gives it.

    Returns:
        The name, such as «Running over 5870 sequences».
    """
    return f"{run.state.value} over {len(run.covered_sequences)} sequences"


class MediaQueryViews:
    """Serves QueryViews: each read goes to the view of the module that owns the data."""

    def __init__(
        self,
        fields: FieldOfASequenceView,
        surveys: SurveyView,
        batches: BatchView,
        versions: DatasetVersionView,
        runs: InferenceRunView,
    ) -> None:
        """Keep the five views that answer.

        Args:
            fields: Annotation's view of the fields of a sequence.
            surveys: The Field register's view of the surveys.
            batches: Annotation's view of the batches and of a partition's scope.
            versions: The view of Models and datasets' dataset versions.
            runs: The view of Models and datasets' runs of the models.
        """
        self._fields = fields
        self._surveys = surveys
        self._batches = batches
        self._versions = versions
        self._runs = runs

    def sequence_of_field(self, field: FieldOfASequenceId) -> SequenceId:
        """Give the sequence of a field, from Annotation's file.

        Args:
            field: The field.

        Returns:
            Its sequence.
        """
        return self._fields.get_sequence(field)

    def deployments_of_survey(self, survey: SurveyId) -> set[DeploymentId]:
        """Give the deployments of a survey, from the Field register's file.

        Args:
            survey: The survey.

        Returns:
            The deployments that it groups.
        """
        return self._surveys.get_deployments(survey)

    def sequences_in(self, request: PartitionRequest) -> set[SequenceId]:
        """Give the sequences of a partition request's scope, from Annotation's file.

        The view reads the scope alone, so the request's period and filters narrow nothing here
        (QR1 in docs/design/media.md).

        Args:
            request: The request.

        Returns:
            The sequences of its scope.
        """
        return self._batches.scope_sequences(request.scope)

    def media_of_version(
        self, version: DatasetVersionId, level: EvaluationLevel | None
    ) -> set[MediaId]:
        """Give a dataset version's media at a level, from Models and datasets' file.

        Args:
            version: The dataset version.
            level: The evaluation level, or None for the media of a training run.

        Returns:
            The media.
        """
        return self._versions.media_for_level(version, level)

    def stages_of(self, sequence: SequenceId) -> tuple[PreparationStage, ...]:
        """Give the stages that prepare a sequence, from Models and datasets' file.

        Args:
            sequence: The sequence.

        Returns:
            The stages, in the order the models run.
        """
        return tuple(self._runs.stages_of(sequence))

    def run_state_after(self, card: CardId) -> InferenceRunState | None:
        """Give the state of the latest run over a card, from Models and datasets' file.

        Args:
            card: The card.

        Returns:
            The state, or None when no run covered the card: the view raises LookupError then, as
            its ``classification_of`` does.
        """
        try:
            return self._runs.state_after(card)
        except LookupError:
            return None

    def batches_needing_here(
        self, media: frozenset[MediaId], coordinator: PersonId
    ) -> tuple[BatchCode, ...]:
        """Give the codes of the coordinator's open batches that need some files.

        Args:
            media: The media whose local files a freeing would remove.
            coordinator: The coordinator, whose own batches count and nobody else's (D-976).

        Returns:
            The batches' codes.
        """
        return tuple(self._batches.open_batches_needing_here(set(media), coordinator))

    def versions_referencing(self, media: frozenset[MediaId]) -> tuple[str, ...]:
        """Give the names of the dataset versions that hold some files.

        Args:
            media: The media whose local files a freeing would remove.

        Returns:
            The versions' names.
        """
        return tuple(version.name for version in self._versions.referencing(set(media)))

    def runs_reading_here(
        self, media: frozenset[MediaId], this_computer: ComputerKeyId
    ) -> tuple[str, ...]:
        """Give the names of the runs on this computer that read some files.

        Args:
            media: The media whose local files a freeing would remove.
            this_computer: The computer.

        Returns:
            The runs' names, from ``run_name``.
        """
        return tuple(
            run_name(run) for run in self._runs.reading_on_this_computer(set(media), this_computer)
        )
