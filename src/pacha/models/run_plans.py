"""What the screens read before an inference run starts: the plan, the room and the old results.

The plan reads the same parts and models as ``start_inference_run`` (D-835). The plan also counts
the media that this computer lacks, which the start leaves out until they arrive (UC-33 E5). The
sizes, the estimate and the settings come from the views of the modules
that own them (D-1038).
"""

import datetime as dt
from collections.abc import Sequence

from pacha.models.errors import NothingLeftToClassify
from pacha.models.ports import StoreRoom
from pacha.models.read_frames import planned_reads
from pacha.models.report_rules import ResultKey, counting_results, parts_needed
from pacha.models.run_ports import PlanSettings, PlanViews, RunScopes, ScopedSequences
from pacha.models.run_reads import RunReads
from pacha.models.runs import OrderedModel, run_detector
from pacha.shared_kernel.dtos import (
    ExistingResult,
    InferencePlan,
    InferenceRequest,
    InferenceScope,
    LeftOutMedium,
    PlannedModel,
    PlannedRun,
    RoomForRun,
)
from pacha.shared_kernel.identifiers import PersonId, SequenceId


class RunPlans:
    """Plans inference runs and reads what they would find (UC-33)."""

    def __init__(
        self, reads: RunReads, views: PlanViews, scopes: RunScopes, room: StoreRoom
    ) -> None:
        """Keep the reads of Models' file and the views of the other modules.

        Args:
            reads: The reads of the runs in Models' file.
            views: The media, settings and estimates that other modules hold.
            scopes: The sequences of what a person chose.
            room: The free room of this computer's store.
        """
        self._reads = reads
        self._views = views
        self._scopes = scopes
        self._room = room

    def plan(
        self,
        member: PersonId,
        planned: Sequence[tuple[ScopedSequences, tuple[OrderedModel, ...]]],
        models: tuple[OrderedModel, ...],
    ) -> InferencePlan:
        """Give the plan of the runs that a start would record (UC-33 main.2).

        A sequence whose every medium is left out has nothing to classify. A part gets no run
        unless a sequence that lacks a usual result has a medium that a run reads (D-956).

        Args:
            member: The person who asks, whose storage account decides whether a kit is offered.
            planned: Each part with the models of its run, each holding the sequences that lack its
                usual result.
            models: The models of the plan.

        Returns:
            The planned runs with their estimates, the hardware and the time limit.

        Raises:
            NothingLeftToClassify: When no run is left to plan (UC-33 E7, E9).
            ModelSpeedUnknownError: When this computer never timed the detector of a run (UC-33
                main.2).
        """
        settings = self._views.settings()
        runs = [
            run
            for part, given in planned
            if (run := self._planned_run(part, given, settings, member)) is not None
        ]
        if not runs:
            raise NothingLeftToClassify
        total = sum((run.estimated_time for run in runs), dt.timedelta())
        return InferencePlan(
            runs=tuple(runs),
            hardware=settings.hardware,
            total_estimated_time=total,
            time_limit=settings.time_limit,
            over_time_limit=total > settings.time_limit,
            can_make_kit=not self._views.opens_restricted_folder(member)
            and not self._reads.any_local_use_only([use.model for use in models]),
        )

    def room(self, scope: InferenceScope) -> RoomForRun:
        """Tell whether this computer has room for the media of a scope (UC-33 E2.1).

        Args:
            scope: The cards, deployments, survey and batches the person chose.

        Returns:
            The size of the media the run reads, the free room and the parts needed.
        """
        media = self._views.media_of(self._sequences_of(scope))
        needed = sum(found.size for found in media if found.left_out is None)
        free = self._room.free_room()
        return RoomForRun(
            media_needed=needed, room_free=free, parts_needed=parts_needed(needed, free)
        )

    def existing(
        self, request: InferenceRequest, models: tuple[OrderedModel, ...]
    ) -> list[ExistingResult]:
        """List the sequences of the request that hold the usual result of a model of the run.

        Args:
            request: What the person chose.
            models: The models of the run.

        Returns:
            One result for each sequence and model, in the order of the sequences and then of the
            models, dated by the run whose result counts (UC-33 E4.1, E9.1, D-835).
        """
        counting = counting_results(self._reads.every_run())
        detector = run_detector((use.model, use.role) for use in models if use.detector)
        # A classifier holds here only what it gave over the boxes of this run's detector.
        return [
            ExistingResult(sequence=sequence, model=use.model, made_at=found.recorded_at)
            for sequence in self._sequences_of(request.scope)
            for use in models
            if (
                found := counting.get(
                    ResultKey(use.model, use.model if use.detector else detector, sequence)
                )
            )
            is not None
        ]

    def _sequences_of(self, scope: InferenceScope) -> list[SequenceId]:
        # A sequence may be both in a batch and on a card of the scope, so it is listed once.
        parts = self._scopes.sequences_in(scope)
        return list(dict.fromkeys(sequence for part in parts for sequence in part.sequences))

    def _planned_run(
        self,
        part: ScopedSequences,
        given: tuple[OrderedModel, ...],
        settings: PlanSettings,
        member: PersonId,
    ) -> PlannedRun | None:
        """Give the planned run of one part, or None when the part has nothing to classify."""
        media = self._views.media_of(part.sequences)
        lacking = {sequence for use in given for sequence in use.sequences}
        usable = [found for found in media if found.left_out is None and found.sequence in lacking]
        if not usable:
            return None
        # The worker runs one detector over its own sequences and those of the classifiers, which
        # read its boxes, so those media take time (UR4 of the design page). A clip takes the time
        # of its read frames, while it still counts as one medium to classify (UC-33 main.2).
        detector = run_detector((use.model, use.role) for use in given if use.detector)
        detected = {
            sequence
            for use in given
            if use.model == detector or not use.detector
            for sequence in use.sequences
        }
        timed = sum(
            planned_reads(found.length, settings.frame_stride)
            for found in usable
            if found.sequence in detected
        )
        return PlannedRun(
            models=tuple(PlannedModel(model=use.model, role=use.role) for use in given),
            # A card and a deployment of one scope may name a sequence twice.
            sequences_chosen=len(set(part.sequences)),
            sequences_to_classify=len({found.sequence for found in usable}),
            media_to_classify=len(usable),
            left_out_media=tuple(
                LeftOutMedium(medium=found.medium, sequence=found.sequence, reason=found.left_out)
                for found in media
                if found.left_out is not None
            ),
            frame_stride=settings.frame_stride,
            estimated_time=self._views.estimated_time(member, detector, timed)
            if detector is not None and timed
            else dt.timedelta(),
            queued_behind=self._views.queue_tail(),
        )
