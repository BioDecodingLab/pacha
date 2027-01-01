"""What the screens read of the inference runs: their state, the report and the recomputes.

The runs come from Models' file, and the names, the tasks and the proposals from the views of the
modules that own them (D-1038, D-1057). The rules live in ``report_rules``.
"""

from pacha.models.report_rules import (
    GOING_STATES,
    RunFilter,
    StoredRun,
    counting_results,
    failure_reason,
    run_name,
    sequences_not_used,
)
from pacha.models.run_ports import JobKitReader, RunScopes, RunViews, ShellRun
from pacha.models.run_reads import RunReads
from pacha.shared_kernel.dtos import (
    InferenceJobKitOffer,
    InferenceRunRow,
    InferenceRunSummary,
    InferenceScope,
    Period,
    RecomputedProposal,
    RunCoverage,
    RunModelUsed,
    RunProgress,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    MediaInput,
    ModelUseRole,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    InferenceRunId,
    ModelId,
    PersonId,
    SequenceId,
)


class RunReports:
    """Puts together what UC-33, UC-40 and UC-02 V16 read of the inference runs."""

    def __init__(
        self, reads: RunReads, views: RunViews, scopes: RunScopes, kits: JobKitReader
    ) -> None:
        """Keep the reads of Models' file and the views of the other modules.

        Args:
            reads: The reads of the runs in Models' file.
            views: The tasks, names and proposals that other modules hold.
            scopes: The sequences of what a person chose.
            kits: The job kits of the runs sent to an HPC.
        """
        self._reads = reads
        self._views = views
        self._scopes = scopes
        self._kits = kits

    def summary(self, run: InferenceRunId) -> InferenceRunSummary | None:
        """Give one run as a summary.

        Args:
            run: The run.

        Returns:
            The summary, or None when the file holds no such run.
        """
        found = self._reads.run(run)
        return None if found is None else self._summary_of(found)

    def active(self) -> list[InferenceRunSummary]:
        """Give the listed runs that have not ended (UC-33 main.4).

        Returns:
            Their summaries, the one with the earlier latest record first.
        """
        return [self._summary_of(run) for run in self._reads.every_run(GOING_STATES) if run.listed]

    def job_kit_offer(self, member: PersonId) -> InferenceJobKitOffer:
        """Give the job kit of the latest run that a person sent to an HPC (UC-33 V6.2).

        Args:
            member: The person who asked for the kit.

        Returns:
            The run as a summary, and its kit.

        Raises:
            UnknownIdentifierError: When the person has no run out on an HPC, which breaks the
                order of UC-33 V6: the run is recorded before the kit is shown. The local API
                answers 404.
        """
        out = self._reads.every_run({InferenceRunState.OUT_ON_AN_HPC})
        sent = [run for run in out if run.started_by == member]
        if not sent:
            message = "the person has no run out on an HPC (UC-33 V6.1)"
            raise UnknownIdentifierError(message)
        return InferenceJobKitOffer(
            inference_run=self._summary_of(sent[-1]), job_kit=self._kits.kit_of(sent[-1].id)
        )

    # pylint: disable-next=too-many-arguments  # The filter and this computer of UC-40 main.1.
    def rows(
        self,
        this_computer: ComputerKeyId,
        covered: RunCoverage | None,
        model: ModelId | None,
        period: Period | None,
        *,
        failed_included: bool,
    ) -> list[InferenceRunRow]:
        """Give the report on inference runs (UC-40 main.2).

        Args:
            this_computer: The computer that the person works on.
            covered: The card, deployments, survey and batches to narrow to, or None.
            model: A model that each run must use, or None.
            period: The days within which each run was made, or None.
            failed_included: Whether the failed runs join the list (D-215).

        Returns:
            One row for each run that matches, the latest first.
        """
        runs = self._reads.every_run()
        wanted = self._filter(covered, model, period)
        counting = counting_results(runs)
        return [
            self._row(run, this_computer, sequences_not_used(run, counting))
            for run in reversed(runs)
            if run.listed
            and wanted.matches(run)
            and (failed_included or run.state is not InferenceRunState.FAILED)
        ]

    def failed_count(
        self, covered: RunCoverage | None, model: ModelId | None, period: Period | None
    ) -> int:
        """Count the failed runs that the report hides by default (UC-40 E2.1).

        Args:
            covered: The card, deployments, survey and batches to narrow to, or None.
            model: A model that each run must use, or None.
            period: The days within which each run was made, or None.

        Returns:
            The number of listed Failed runs that match.
        """
        wanted = self._filter(covered, model, period)
        failed = self._reads.every_run({InferenceRunState.FAILED})
        return sum(1 for run in failed if run.listed and wanted.matches(run))

    def recomputed(self, annotator: PersonId, sequence: SequenceId) -> list[RecomputedProposal]:
        """Give the proposals that one annotator's recomputes made again (UC-02 V16.2).

        Args:
            annotator: The annotator, the only person who sees them (D-835).
            sequence: The sequence.

        Returns:
            The proposals of the annotator's finished recomputes, the earlier first.
        """
        found: list[RecomputedProposal] = []
        for run in self._reads.every_run():
            if run.usual or run.started_by != annotator or sequence not in run.covered:
                continue
            read = MediaInput.BRIGHTER_COPY if run.brighter_copy else MediaInput.AS_TAKEN
            for use in run.uses:
                # A recompute also sends the classifiers, and only the use of its detector
                # holds a threshold.
                if use.detection_threshold is not None:
                    found.extend(
                        RecomputedProposal(
                            proposal=proposal,
                            detection_threshold=use.detection_threshold,
                            input=read,
                        )
                        for proposal in self._views.track_proposals(run.id, sequence)
                    )
        return found

    def _filter(
        self, covered: RunCoverage | None, model: ModelId | None, period: Period | None
    ) -> RunFilter:
        # A coverage with nothing chosen narrows nothing, as no coverage does (UC-40 main.1).
        if covered is None or not (
            covered.card or covered.deployments or covered.survey or covered.batches
        ):
            return RunFilter(model=model, period=period)
        scope = InferenceScope(
            cards=frozenset() if covered.card is None else frozenset({covered.card}),
            deployments=covered.deployments,
            survey=covered.survey,
            batches=covered.batches,
        )
        sequences = frozenset(
            sequence for part in self._scopes.sequences_in(scope) for sequence in part.sequences
        )
        return RunFilter(covered, sequences, model, period)

    def _summary_of(self, run: StoredRun) -> InferenceRunSummary:
        shell = self._views.shell_run(run.id)
        return InferenceRunSummary(
            inference_run=run.id,
            state=run.state,
            covers=_scope_of(run),
            models=tuple(sorted((use.model for use in run.uses), key=str)),
            estimated_end=None if shell is None else shell.estimated_end,
            stop_reason=run.stop_reason,
            started_by=run.started_by,
            computer=None if shell is None else shell.computer_name,
            queued_behind=None if shell is None else shell.queued_behind,
            waiting_for_room=run.state is InferenceRunState.WAITING_FOR_ROOM,
        )

    def _row(self, run: StoredRun, this_computer: ComputerKeyId, not_used: int) -> InferenceRunRow:
        shell = self._views.shell_run(run.id)
        here = shell is not None and shell.computer == this_computer
        finished = run.state is InferenceRunState.FINISHED
        duration = None
        if finished and run.started_at is not None and run.ended_at is not None:
            duration = run.ended_at - run.started_at
        return InferenceRunRow(
            inference_run=run.id,
            name=self._name_of(run),
            covers=_scope_of(run),
            started_by=None if run.started_by is None else self._views.display_name(run.started_by),
            models=_models_of(run),
            made_on=run.made_on,
            duration=duration,
            progress=_progress_of(run, shell),
            # Only a finished run wrote proposals, so the others ask no view for them (D-570).
            sequences_with_proposals=self._views.proposed_sequence_count(run.id) if finished else 0,
            sequences_not_used=not_used,
            media_not_read=run.media_not_read,
            state=run.state,
            failure_reason=failure_reason(run.state, run.stop_reason),
            retry_offered=run.state is InferenceRunState.INTERRUPTED and here,
            ran_on=None if shell is None or here else shell.computer_name,
        )

    def _name_of(self, run: StoredRun) -> str:
        # Each view is asked only for what the run covers, so a card's run waits for no other.
        views = self._views
        return run_name(
            views.card_names(run.cards) if run.cards else [],
            views.deployment_names(run.deployments) if run.deployments else [],
            None if run.survey is None else views.survey_name(run.survey),
            [] if run.batch is None else views.batch_codes({run.batch}),
        )


def _scope_of(run: StoredRun) -> InferenceScope:
    """Give what a run covers: its cards, deployments and survey, or its one batch (A10)."""
    return InferenceScope(
        cards=run.cards,
        deployments=run.deployments,
        survey=run.survey,
        batches=frozenset() if run.batch is None else frozenset({run.batch}),
    )


def _models_of(run: StoredRun) -> tuple[RunModelUsed, ...]:
    """Give the models of a row, by job, with each comparison model after the one in use."""
    ordered = sorted(
        run.uses,
        key=lambda use: (str(use.job), use.role is ModelUseRole.COMPARISON, use.name),
    )
    return tuple(
        RunModelUsed(
            job=use.job,
            role=use.role,
            model_name=use.name,
            model_version=use.version,
            untested_when_run=use.untested_when_run,
            detection_threshold=use.detection_threshold,
        )
        for use in ordered
    )


def _progress_of(run: StoredRun, shell: ShellRun | None) -> RunProgress | None:
    """Give the progress of a run still going on this computer.

    An interrupted run has no estimated end, and the report still shows how far it came (UC-40
    main.2). A run of another computer shows no progress, since no record carries it (D-1114).
    """
    if run.state not in GOING_STATES or shell is None or shell.sequences_done is None:
        return None
    return RunProgress(
        sequences_done=shell.sequences_done,
        sequences_to_run=len(run.sent),
        estimated_end=shell.estimated_end,
    )
