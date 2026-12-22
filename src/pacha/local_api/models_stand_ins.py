"""The stand-ins for the reads of Models and datasets that the views of other modules will serve.

The reads of a dataset version's author, fields, stations, answers and media, and the reads of the
sequences, cards and batches behind a result, and those of the inference runs, wait for the tasks
that build the views of Synchronisation and membership, Annotation, the Field register and Media
(D-1038). Until then each call refuses with NotImplementedError, which the local API answers as an
operation that its task has not built (501, D-1114).
"""

import datetime as dt
from collections.abc import Collection, Mapping, Sequence

from pacha.local_api.stand_ins import not_built
from pacha.models.ports import (
    HeavyRun,
    HeldMediaReading,
    PlanSettings,
    ScopeMedium,
    SequenceFacts,
    ShellRun,
    StationTexts,
    VersionAuthor,
)
from pacha.shared_kernel.dtos import (
    CategoryCount,
    JobKit,
    PrioritisationScope,
    SequenceLabel,
    TrackProposalView,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
)


class ModelsViewsNotBuilt:
    """Serves ``VersionViews`` and ``SequenceViews`` until the views of the owners exist."""

    def places_of(
        self, stations: Collection[StationId], reader: PersonId
    ) -> Mapping[StationId, StationTexts]:
        """Refuse to read the stations, since no view of the Field register serves them yet.

        Args:
            stations: The stations of a dataset version, each of which the Field register holds.
            reader: The person who asks, whose role decides which texts she may read.

        Raises:
            NotImplementedError: Always.
        """
        del stations, reader  # No view reads the stations' codes and places.
        not_built("the stations of a dataset version")

    def author_of(self, person: PersonId, when: dt.datetime) -> VersionAuthor:
        """Refuse to read a person's name and role, since no view serves them yet.

        Args:
            person: The person who generated a version.
            when: The instant at which the version was saved, which fixes the role she held.

        Raises:
            NotImplementedError: Always.
        """
        del person, when  # No view reads a person's name and the role she held.
        not_built("the people who generated dataset versions")

    def field_names(
        self, fields: Collection[ObservationFieldId]
    ) -> Mapping[ObservationFieldId, str]:
        """Refuse to read the names of fields, since no view of Annotation serves them yet.

        Args:
            fields: The fields that a version targets or carries, each of which Annotation holds.

        Raises:
            NotImplementedError: Always.
        """
        del fields  # No view reads the fields' names.
        not_built("the fields of a dataset version")

    def restricted_among(
        self, fields: Collection[ObservationFieldId], since: dt.datetime
    ) -> frozenset[ObservationFieldId]:
        """Refuse to read the fields' marks, since no view of Annotation serves them yet.

        Args:
            fields: The fields that a version holds.
            since: The instant at which the version was saved, so that only a later mark counts.

        Raises:
            NotImplementedError: Always.
        """
        del fields, since  # No view reads when a field was marked restricted.
        not_built("the restricted fields of a dataset version")

    def category_counts(
        self, observations: Collection[ObservationId], fields: Collection[ObservationFieldId]
    ) -> tuple[CategoryCount, ...]:
        """Refuse to count the categories of answers, since no view of Annotation serves them yet.

        Args:
            observations: The answers that a version holds.
            fields: The fields whose values the categories come from.

        Raises:
            NotImplementedError: Always.
        """
        del observations, fields  # No view reads the value of an answer.
        not_built("the answers of a dataset version")

    def held_media(self, held: Mapping[MediaId, StationId]) -> HeldMediaReading:
        """Refuse to read the held media, since no view of Media serves them yet.

        Args:
            held: The media that a version holds, each with the station that it was saved at.

        Raises:
            NotImplementedError: Always.
        """
        del held  # No view reads where the held media stand today.
        not_built("the media of a dataset version")

    def in_scope(self, scope: PrioritisationScope) -> list[SequenceFacts]:
        """Refuse to list the sequences of a scope, since no view of Media serves them yet.

        Args:
            scope: The scope of a request, whose surveys, stations and deployments exist.

        Raises:
            NotImplementedError: Always.
        """
        del scope  # No view lists the sequences of a scope with their cards.
        not_built("the sequences of a scope")

    def of_card(self, card: CardId) -> list[SequenceId]:
        """Refuse to list the sequences of a card, since no view of Media serves them yet.

        Args:
            card: A card that Media holds.

        Raises:
            NotImplementedError: Always.
        """
        del card  # No view lists the sequences of a card.
        not_built("the sequences of a card")

    def holding(self, sequences: Collection[SequenceId]) -> frozenset[BatchId]:
        """Refuse to find the batches of sequences, since no view of Annotation serves them yet.

        Args:
            sequences: The sequences whose batches the caller wants.

        Raises:
            NotImplementedError: Always.
        """
        del sequences  # No view tells which batches hold a sequence.
        not_built("the batches that hold sequences")

    def proposals_of(
        self, runs: Collection[InferenceRunId], sequences: Collection[SequenceId]
    ) -> list[SequenceLabel]:
        """Refuse to read the proposals of runs, since no view of Annotation serves them yet.

        Args:
            runs: The finished inference runs that proposed the labels.
            sequences: The sequences whose proposals the caller wants.

        Raises:
            NotImplementedError: Always.
        """
        del runs, sequences  # No view reads the proposals that a run wrote.
        not_built("the proposals of inference runs")


class RunViewsNotBuilt:
    """Serves ``RunViews``, ``PlanViews`` and ``JobKitReader`` until their adapters exist.

    The views of the shell, Media, the Field register, Annotation and Synchronisation give what the
    queries on inference runs read, and a later task writes the job kits (D-477, D-1038). A query
    that reads none of them, such as the list of active runs of an empty file, still answers.
    """

    def shell_run(self, run: InferenceRunId) -> ShellRun | None:
        """Refuse to read a run's task, since no view of the shell serves it yet.

        Args:
            run: The run.

        Raises:
            NotImplementedError: Always.
        """
        del run  # No view serves this read yet.
        not_built("the tasks of inference runs")

    def card_names(self, cards: Collection[CardId]) -> list[str]:
        """Refuse to name cards, since no view of Media serves it yet.

        Args:
            cards: The cards.

        Raises:
            NotImplementedError: Always.
        """
        del cards  # No view serves this read yet.
        not_built("the names of cards")

    def deployment_names(self, deployments: Collection[DeploymentId]) -> list[str]:
        """Refuse to name deployments, since no view of the Field register serves it yet.

        Args:
            deployments: The deployments.

        Raises:
            NotImplementedError: Always.
        """
        del deployments  # No view serves this read yet.
        not_built("the names of deployments")

    def survey_name(self, survey: SurveyId) -> str:
        """Refuse to name a survey, since no view of the Field register serves it yet.

        Args:
            survey: The survey.

        Raises:
            NotImplementedError: Always.
        """
        del survey  # No view serves this read yet.
        not_built("the names of surveys")

    def batch_codes(self, batches: Collection[BatchId]) -> list[str]:
        """Refuse to give batch codes, since no view of Annotation serves it yet.

        Args:
            batches: The batches.

        Raises:
            NotImplementedError: Always.
        """
        del batches  # No view serves this read yet.
        not_built("the codes of batches")

    def display_name(self, person: PersonId) -> str:
        """Refuse to name a person, since the reports' views wait for one adapter.

        Args:
            person: The person.

        Raises:
            NotImplementedError: Always.
        """
        del person  # No view serves this read yet.
        not_built("the names beside inference runs")

    def proposed_sequences(self, run: InferenceRunId) -> frozenset[SequenceId]:
        """Refuse to read a run's proposals, since no view of Annotation serves them.

        Args:
            run: The run.

        Raises:
            NotImplementedError: Always.
        """
        del run  # No view serves this read yet.
        not_built("the proposals of inference runs")

    def track_proposals(self, run: InferenceRunId, sequence: SequenceId) -> list[TrackProposalView]:
        """Refuse to read a run's proposals on a sequence, since no view serves them.

        Args:
            run: The run.
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del run, sequence  # No view serves this read yet.
        not_built("the proposals of inference runs")

    def settings(self) -> PlanSettings:
        """Refuse to read the settings of runs, since no view serves them yet.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the settings of inference runs")

    def media_of(self, sequences: Sequence[SequenceId]) -> list[ScopeMedium]:
        """Refuse to read media, since no view of Media serves their sizes yet.

        Args:
            sequences: The sequences.

        Raises:
            NotImplementedError: Always.
        """
        del sequences  # No view serves this read yet.
        not_built("the media of a run's scope")

    def estimated_time(self, detector: ModelId, media: int) -> dt.timedelta:
        """Refuse to estimate a run, since no view of the shell's times serves it yet.

        Args:
            detector: The detector.
            media: The number of media.

        Raises:
            NotImplementedError: Always.
        """
        del detector, media  # No view serves this read yet.
        not_built("the estimate of a run")

    def queue_tail(self) -> HeavyRun | None:
        """Refuse to read the queue, since no view of the shell serves it yet.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the queue of heavy tasks")

    def opens_restricted_folder(self, member: PersonId) -> bool:
        """Refuse to read a storage account's folders, since no view serves them yet.

        Args:
            member: The person.

        Raises:
            NotImplementedError: Always.
        """
        del member  # No view serves this read yet.
        not_built("the folders of storage accounts")

    def kit_of(self, run: InferenceRunId) -> JobKit:
        """Refuse to give a job kit, since no adapter writes one yet.

        Args:
            run: The run.

        Raises:
            NotImplementedError: Always.
        """
        del run  # No view serves this read yet.
        not_built("the job kit of a run")
