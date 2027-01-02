"""The adapter that gives Media's queries what other modules hold, through their views.

Annotation owns the fields and the batches, Models and datasets the dataset versions and the runs
of the models, the Field register the surveys and the deployments, and Synchronisation and
membership the arrived records. Each module's file is
private to it, so Media reads their data only through the read-only views that the module's design
names (D-1038, D-1057). The name of a run also reads the labels of its cards in Media's own file,
and the state of a card's latest run reads the card's sequences there.
When the owner of a view writes its body, the query that depends on it answers with no change here
(C12 and C13 of D-1066; QR1 in docs/design/media.md).
"""

import datetime as dt

from pacha.media import media_rows
from pacha.shared_kernel.dtos import PartitionRequest, PreparationStage
from pacha.shared_kernel.enumerations import EvaluationLevel, InferenceRunState, ScopeLevel
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import (
    BatchCode,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.views import (
    BatchView,
    BlankingView,
    DatasetVersionView,
    DeploymentView,
    FieldOfASequenceView,
    InferenceRun,
    InferenceRunView,
    MessageView,
    SurveyView,
    deployments_of_scope,
)


class MediaQueryViews:  # pylint: disable=too-many-instance-attributes  # One view per owner.
    """Serves QueryViews: each read goes to the view of the module that owns the data."""

    # pylint: disable-next=too-many-arguments,too-many-positional-arguments  # One view per owner.
    def __init__(  # noqa: PLR0913, PLR0917  # One view for each owner.
        self,
        own: OwnRows,
        fields: FieldOfASequenceView,
        surveys: SurveyView,
        deployments: DeploymentView,
        batches: BatchView,
        versions: DatasetVersionView,
        runs: InferenceRunView,
        messages: MessageView,
        blanking: BlankingView,
    ) -> None:
        """Keep Media's own file and the eight views that answer.

        Args:
            own: Media's own file, which holds the label and the sequences of each card.
            fields: Annotation's view of the fields of a sequence.
            surveys: The Field register's view of the surveys.
            deployments: The Field register's view of the deployments.
            batches: Annotation's view of the batches and of a partition's scope.
            versions: The view of Models and datasets' dataset versions.
            runs: The view of Models and datasets' runs of the models.
            messages: Annotation's view of the messages of the conversations.
            blanking: The view of the acts that blanked answers, which Synchronisation and
                membership holds.
        """
        self._own = own
        self._fields = fields
        self._surveys = surveys
        self._deployments = deployments
        self._batches = batches
        self._versions = versions
        self._runs = runs
        self._messages = messages
        self._blanking = blanking

    def message_erased_at(self, message: MessageId) -> dt.datetime:
        """Give the moment a coordinator erased a message's text, from Annotation's view.

        Args:
            message: The message.

        Returns:
            The time of the earliest erasure.
        """
        return self._messages.get_erasure_time(message)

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
        """Give the sequences of a partition request's scope, each level from its owner's file.

        Annotation's file answers a batches level and a released set, and Media leaves out of the
        set the sequences of a deleted deployment, as the partition does. A level of a survey, of
        stations or of deployments takes its deployments from the Field register's file and its
        sequences from Media's own. The request's period, filters and ``narrowed_to`` narrow
        nothing here (QR1 in docs/design/media.md).

        Args:
            request: The request.

        Returns:
            The sequences of its scope.
        """
        scope = request.scope
        if scope.level is ScopeLevel.BATCHES:
            return self._batches.scope_sequences(scope)
        if scope.level is ScopeLevel.PRIORITISED_SET:
            return self._live_of(self._batches.scope_sequences(scope))
        deployments = deployments_of_scope(scope, self._surveys, self._deployments)
        with self._own.bound():
            return media_rows.sequences_of_deployments(deployments)

    def _live_of(self, sequences: set[SequenceId]) -> set[SequenceId]:
        """Keep the sequences whose deployment nobody deleted.

        A released set keeps every sequence that it listed, and a deployment deleted since then
        stops counting (D-390), so no partition of the set covers its sequences (UC-06 E5.1).
        """
        with self._own.bound():
            places = media_rows.deployments_of_sequences(sequences)
        live = self._deployments.live_among(set(places.values()))
        return {sequence for sequence, deployment in places.items() if deployment in live}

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

        A run that a person starts over deployments, a survey or batches names no card, so the
        view takes the card's sequences, which Media's own file holds (UC-33 main step 1).

        Args:
            card: The card.

        Returns:
            The state, or None when no run covered the card: the view raises LookupError then, as
            its ``classification_of`` does.
        """
        with self._own.bound():
            sequences = media_rows.card_sequences(card)
        try:
            return self._runs.state_after(card, sequences)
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
            The runs' names, each after what its run covered.
        """
        return tuple(
            self._run_name(run)
            for run in self._runs.reading_on_this_computer(set(media), this_computer)
        )

    def get_blanking_time(self, field: ObservationFieldId) -> dt.datetime:
        """Give the time of the last act that blanked answers of a field (UC-43 E8.3)."""
        return self._blanking.get_blanking_time(field)

    def _run_name(self, run: InferenceRun) -> str:
        """Name a run by what it covered, as the report on inference runs does (D-856).

        A run that PACHA made after an import covers a card and takes the card's name. A run that
        a person started takes the names of the deployments, the survey or the batch that the
        person chose (UC-40 main.2). Each view is asked only for what the run covers, so the name
        of a card's run waits for no other module.
        """
        if run.cards:
            with self._own.bound():
                labels = media_rows.card_labels(run.cards)
            return ", ".join(sorted(labels.values()))
        names: list[str] = []
        if run.deployments:
            names.extend(sorted(self._deployments.names_of(set(run.deployments))))
        if run.survey is not None:
            names.append(self._surveys.name_of(run.survey))
        if run.batch is not None:
            names.extend(self._batches.codes_of({run.batch}))
        return ", ".join(names)
