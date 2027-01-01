"""What the reports on inference runs read about each run, from the line and the modules' views.

The computer of a run is the one whose key signed its first record, and the design gives a
computer no name, so the report names it by its person (D-1114, reopenable). Only the computer that
runs a run knows its progress, since no record carries it (D-1038).
"""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from pacha.models.run_estimates import forecasts
from pacha.models.run_ports import LineProgress, ShellRun
from pacha.models.timing_store import TimingStore
from pacha.shared_kernel.dtos import TrackProposalView
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    InferenceRunId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import (
    BatchView,
    CardView,
    ComputerView,
    DeploymentView,
    OwnerFile,
    PeopleView,
    ProposalView,
    SurveyView,
    TaskView,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunReportViews:
    """Serves ``RunViews`` over the line of runs and the read-only views of the other modules.

    Attributes:
        folder: The data folder, which holds one file per module.
        own: Models' own file, which keeps each run's first key and the measured speeds.
        line: The line of runs, which knows how far each run of this computer came.
        people: The view of the people.
        key: This computer's key.
        clock: The trusted clock, which the estimated end of a run reads.
    """

    folder: Path
    own: OwnFile
    line: LineProgress
    people: PeopleView
    key: ComputerKeyId
    clock: TrustedClock

    def shell_run(self, run: InferenceRunId) -> ShellRun | None:
        """Give what is known of a run's computer, progress and place in the line.

        Args:
            run: The run.

        Returns:
            The facts, or None for a run whose first record never arrived.
        """
        row = self.own.connection.execute(
            "SELECT first_key FROM inference_run WHERE id = ?", (str(run),)
        ).fetchone()
        if row is None or row[0] is None:
            return None
        computer = ComputerKeyId(str(row[0]))
        name = self._name_of(computer)
        if computer != self.key:
            return ShellRun(computer, name, None, None, None)
        tasks = TaskView(OwnerFile.of(self.folder, Module.DESKTOP_SHELL))
        forecast = forecasts(
            self.line.standings(),
            report_of=tasks.report_of,
            speed_of=TimingStore(self.own).speed_of,
            now=self.clock.now(),
        ).get(run)
        return ShellRun(
            computer,
            name,
            self.line.sequences_done(run),
            None if forecast is None else forecast.estimated_end,
            None if forecast is None else forecast.queued_behind,
        )

    def card_names(self, cards: Collection[CardId]) -> list[str]:
        """Give the labels of cards.

        Args:
            cards: Cards that Media holds.

        Returns:
            One label for each card.
        """
        return CardView(OwnerFile.of(self.folder, Module.MEDIA)).names_of(set(cards))

    def deployment_names(self, deployments: Collection[DeploymentId]) -> list[str]:
        """Give the codes of deployments.

        Args:
            deployments: Deployments that the Field register holds.

        Returns:
            One code for each deployment.
        """
        view = DeploymentView(OwnerFile.of(self.folder, Module.FIELD_REGISTER))
        return view.names_of(set(deployments))

    def survey_name(self, survey: SurveyId) -> str:
        """Give the name of a survey.

        Args:
            survey: A survey that the Field register holds.

        Returns:
            Its name.
        """
        return SurveyView(OwnerFile.of(self.folder, Module.FIELD_REGISTER)).name_of(survey)

    def batch_codes(self, batches: Collection[BatchId]) -> list[str]:
        """Give the codes of batches.

        Args:
            batches: Batches that Annotation holds.

        Returns:
            One code for each batch.
        """
        return BatchView(OwnerFile.of(self.folder, Module.ANNOTATION)).codes_of(set(batches))

    def display_name(self, person: PersonId) -> str:
        """Give the name that PACHA shows beside a person's work.

        Args:
            person: A person whom the organisation holds.

        Returns:
            The person's display name.
        """
        return self.people.display_name_of(person)

    def proposed_sequence_count(self, run: InferenceRunId) -> int:
        """Count the sequences that hold a proposal of a run.

        Args:
            run: A finished run.

        Returns:
            The number of sequences.
        """
        return self._proposals().count_sequences(run)

    def track_proposals(self, run: InferenceRunId, sequence: SequenceId) -> list[TrackProposalView]:
        """List what a run proposed on each track of a sequence.

        Args:
            run: A finished run.
            sequence: A sequence of the run.

        Returns:
            The proposals, in the order of the tracks.
        """
        return self._proposals().track_proposals(run, sequence)

    def _proposals(self) -> ProposalView:
        return ProposalView(OwnerFile.of(self.folder, Module.ANNOTATION))

    def _name_of(self, computer: ComputerKeyId) -> str | None:
        person = ComputerView(OwnerFile.of(self.folder, Module.SYNCHRONISATION)).person_of(computer)
        return None if person is None else self.people.display_name_of(person)
