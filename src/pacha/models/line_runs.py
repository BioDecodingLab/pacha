"""What the line of inference runs holds in memory of each run, and the proposals that a run gives.

The line itself, which starts, queues and ends the runs, is in ``pacha.models.classification``.
A run that waits or works keeps here its job sheet, its media and the boxes that the worker found
so far, until its end turns them into Proposal records (D-833, D-130).
"""

import dataclasses
import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from pathlib import Path

from pacha.models.ports import RunnableModel
from pacha.models.run_bodies import InferenceRunBody, ModelUseBody, ProposalBody, ProposedBox
from pacha.models.runs import lowest_score_for
from pacha.models.store import ModelFacts
from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    Ended,
    JobKind,
    JobSheet,
    MediumUnread,
)
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
    SurveyId,
    TaskId,
)
from pacha.shared_kernel.work import TaskProgress


@dataclasses.dataclass(frozen=True, slots=True)
class LineDetector:
    """The current detector of a job, as the module's file holds it.

    Attributes:
        job: The field that the detector proposes values for.
        model: The detector.
        untested: Whether the detector is still marked «sin probar» (D-851).
        detection_threshold: The expert's threshold, or None for the model's own floor (D-965).
        mapping: The value of the field that each category of the detector stands for.
    """

    job: ObservationFieldId
    model: ModelId
    untested: bool
    detection_threshold: float | None
    mapping: Mapping[str, FieldValueId]

    @classmethod
    def of(cls, facts: ModelFacts) -> "LineDetector":
        """Give a detector of the module's file as a run reads it.

        Args:
            facts: What the file keeps of the detector.

        Returns:
            The detector.
        """
        return cls(
            job=min(facts.jobs, key=str),
            model=facts.id,
            untested=facts.untested,
            detection_threshold=facts.detection_threshold,
            mapping=facts.mapping,
        )


@dataclasses.dataclass(frozen=True, slots=True)
class LineMedium:
    """A medium that a run sends to the worker.

    Attributes:
        id: The medium.
        sequence: The sequence that holds the medium now.
        path: The medium's copy in the local store.
    """

    id: MediaId
    sequence: SequenceId
    path: Path


@dataclasses.dataclass(slots=True)
# pylint: disable-next=too-many-instance-attributes  # A run keeps what its end record needs.
class LineRun:
    """A run of this computer that waits for the hardware or for the worker's results.

    Attributes:
        latest: The run's latest record, which its next record supersedes.
        body: The body of that record.
        detector: The detector that the worker runs.
        categories: The detector's own categories, in the order of its output.
        author: The person who signs the run's records.
        sheet: The job sheet that the worker gets when the run's turn comes.
        media: The run's media, by the path that each result names.
        task: The run's task in the list of background work, None until the list shows the run.
        progress: The report on that task, None until this launch showed the run in the list.
        boxes: The boxes found so far, by sequence and category.
        read: The sequences with a medium that the worker read.
        done: The media finished so far, read or not.
        unread: The media that the worker could not read.
        stopping: Whether a person cancelled the run while it worked.
        closed: Whether the run's end record is already out.
        ended: The end that the worker gave the run, None while the run holds the worker.
    """

    latest: RecordId
    body: InferenceRunBody
    detector: LineDetector
    categories: tuple[str, ...]
    author: PersonId
    sheet: JobSheet
    media: dict[Path, LineMedium]
    task: TaskId | None = None
    progress: TaskProgress | None = None
    boxes: dict[tuple[SequenceId, int], list[ProposedBox]] = dataclasses.field(
        default_factory=lambda: defaultdict(list)
    )
    read: set[SequenceId] = dataclasses.field(default_factory=set)
    done: int = 0
    unread: int = 0
    stopping: bool = False
    closed: bool = False
    ended: Ended | None = None

    def take_in(self, result: Detected | MediumUnread) -> None:
        """Count one finished medium, and keep the boxes that the detector found in it.

        Args:
            result: The worker's result; one that names no medium of the run changes nothing.
        """
        medium = self.media.get(result.medium)
        if medium is None:
            return
        self.done += 1
        if isinstance(result, MediumUnread):
            self.unread += 1
            return
        self.read.add(medium.sequence)
        for found in result.boxes:
            self.boxes[medium.sequence, found.category].append(_proposed(medium, found))

    def report(self) -> bool:
        """Report the finished media to the list of background work.

        A retried run keeps its task, which already counts the media finished before the cut. A
        journal that a power cut left shorter than that count, or that is gone, gives back fewer
        of them. The task then keeps its count until the run passes it, since a count of finished
        units never falls (D-577).

        Returns:
            False when the person cancelled the task, so the run stops (UC-50 E2). A run that the
            list does not show yet goes on, since nobody could cancel it there.
        """
        if self.progress is None:
            return True
        return self.progress.advance(max(self.done, self.progress.progress.units_done))


@dataclasses.dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each part of a run's record.
class Launch:
    """What a run needs to start, from the run after an import or from a person's order.

    Attributes:
        author: The person who signs the run's records.
        detector: The detector that the worker runs.
        media: The media that the worker reads.
        uses: Each model of the run with its role.
        cards: The cards that the run covers.
        started_by: The person who started the run, or None for the run after an import.
        batch: The batch that the run covers, or None.
        deployments: The deployments that the run covers.
        survey: The survey that the run covers, or None.
        recompute: Whether the run recomputes the proposals of one sequence (UC-02 V16).
        brighter_copy: Whether the worker reads a brighter copy of each photo.
    """

    author: PersonId
    detector: LineDetector
    media: list[LineMedium]
    uses: tuple[ModelUseBody, ...]
    cards: tuple[CardId, ...]
    started_by: PersonId | None = None
    batch: BatchId | None = None
    deployments: tuple[DeploymentId, ...] = ()
    survey: SurveyId | None = None
    recompute: bool = False
    brighter_copy: bool = False

    def first_body(
        self,
        run: InferenceRunId,
        *,
        state: InferenceRunState,
        started_at: dt.datetime | None,
        ended_at: dt.datetime | None = None,
    ) -> InferenceRunBody:
        """Give the body of the run's first record, which covers no sequence yet.

        Args:
            run: The new run.
            state: Queued while the run waits, Running once it works, or Finished for a run that
                has nothing for the worker.
            started_at: When the run started, or None while it waits.
            ended_at: When the run ended, or None before its end.

        Returns:
            The body.
        """
        return InferenceRunBody(
            id=run,
            state=state,
            started_at=started_at,
            ended_at=ended_at,
            stop_reason=None,
            media_not_read=0,
            cards=self.cards,
            sent_sequences=tuple(sorted({medium.sequence for medium in self.media}, key=str)),
            covered_sequences=(),
            started_by=self.started_by,
            model_uses=self.uses,
            batch=self.batch,
            deployments=self.deployments,
            survey=self.survey,
            uses_usual_settings=not self.recompute,
            uses_brighter_copy=self.brighter_copy,
        )


def launch_over(run: LineRun, media: list[LineMedium], current: Collection[ModelId]) -> Launch:
    """Give the launch that repeats a run over other media, with the rest as it was.

    Each model keeps its role, except one that was current when the old run started and is current
    for no job now. The new run names that model, as a person names a model in place of the current
    one, so the run after an import still gives the sequences to the detector now current (IR18 and
    CH11 of docs/design/models-and-datasets.md, D-833).

    Args:
        run: The run that ended because a regrouping removed its sequences.
        media: The media of the new run.
        current: The model now current for each job that has one.

    Returns:
        The launch.
    """
    body = run.body
    uses = tuple(
        use.model_copy(update={"role": ModelUseRole.NAMED})
        if use.role is ModelUseRole.CURRENT and use.model not in current
        else use
        for use in body.model_uses
    )
    return Launch(
        run.author,
        run.detector,
        media,
        uses,
        body.cards,
        started_by=body.started_by,
        batch=body.batch,
        deployments=body.deployments,
        survey=body.survey,
        recompute=not body.uses_usual_settings,
        brighter_copy=body.uses_brighter_copy,
    )


def sheet_of(
    kind: JobKind,
    body: InferenceRunBody,
    detector: LineDetector,
    model: RunnableModel,
    paths: list[Path],
) -> JobSheet:
    """Give the job sheet of a run over some media, with the settings that its record keeps.

    Args:
        kind: Whether the run starts, resumes or recomputes.
        body: The body of the run's record.
        detector: The detector that the worker runs.
        model: The detector's files and settings on this computer.
        paths: The media, in the order that the worker reads them.

    Returns:
        The sheet.
    """
    # A recompute asks for every box down to the threshold of its person, which its use of the
    # detector keeps, so a retry after a power cut finds the same boxes (UC-02 V16).
    chosen = next(use for use in body.model_uses if use.model == detector.model)
    threshold = None if body.uses_usual_settings else chosen.detection_threshold
    settings = dataclasses.replace(
        model.settings,
        lowest_score=lowest_score_for(model.settings.lowest_score, threshold),
        brighter_copy=body.uses_brighter_copy,
    )
    return JobSheet.create(kind, str(body.id), list(model.weights), paths, settings)


def proposals_of(run: LineRun, now: dt.datetime) -> list[ProposalBody]:
    """Give one proposal per sequence and category that the detector found, in a fixed order.

    Args:
        run: The finished run.
        now: When the run finished, by the trusted clock (D-371).

    Returns:
        The bodies of the Proposal records.
    """
    proposals: list[ProposalBody] = []
    for (sequence, category), boxes in sorted(
        run.boxes.items(), key=lambda item: (str(item[0][0]), item[0][1])
    ):
        name = run.categories[category] if category < len(run.categories) else str(category)
        ordered = tuple(sorted(boxes, key=lambda box: (-box.score, str(box.medium))))
        proposals.append(
            ProposalBody(
                # One proposal per run, sequence and category, so its identifier follows from
                # the three and a repeated end writes the same proposal.
                id=ObservationId(uuid.uuid5(run.body.id, f"{sequence}/{category}")),
                sequence=sequence,
                field=run.detector.job,
                value=run.detector.mapping.get(name),
                model_category=name,
                classification_probability=ordered[0].score,
                classification_timestamp=now,
                proposed_by=run.detector.model,
                inference_run=run.body.id,
                boxes=ordered,
                names_sensitive_species=0,
            )
        )
    return proposals


def _proposed(medium: LineMedium, found: DetectedBox) -> ProposedBox:
    return ProposedBox(medium=medium.id, box=found.box, score=found.score)
