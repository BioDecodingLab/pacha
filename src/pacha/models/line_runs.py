"""What the line of inference runs holds in memory of each run, and the proposals that a run gives.

The line itself, which starts, queues and ends the runs, is in ``pacha.models.classification``.
A run that waits or works keeps here its job sheet, its media and the boxes that the detector found
so far, with what each classifier named them. Once every medium of a sequence is read, the run
joins the boxes of the sequence into tracks (pacha.models.found_tracks), and its end turns the
tracks into Proposal records (D-833, D-478). The classifiers of a sheet name the animals in the
detector's boxes (UC-33 V1).
"""

import dataclasses
import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path

from pacha.models.found_tracks import FoundTrack, TrackSettings, tracks_of
from pacha.models.joined_boxes import FoundBox
from pacha.models.ports import RunnableModel
from pacha.models.run_bodies import (
    InferenceRunBody,
    ModelUseBody,
    ProposalBody,
    ProposedMarkBody,
    ProposedTrack,
)
from pacha.models.run_estimates import LineStanding
from pacha.models.runs import lowest_score_for
from pacha.models.store import ModelFacts
from pacha.models.worker_messages import (
    BoxClassifier,
    Detected,
    Ended,
    JobKind,
    JobSheet,
    LearnedField,
    MediumUnread,
)
from pacha.shared_kernel.boxes import Frame
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, TrackKind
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
from pacha.shared_kernel.model_results import DEFAULT_DETECTION_THRESHOLD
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
class LineClassifier:
    """A classifier of a run, which names the animals in the detector's boxes (UC-33 V1).

    Attributes:
        job: The field that the classifier proposes values for.
        model: The classifier.
        mapping: The value of the field that each category of the classifier stands for.
    """

    job: ObservationFieldId
    model: ModelId
    mapping: Mapping[str, FieldValueId]

    @classmethod
    def of(cls, facts: ModelFacts) -> "LineClassifier":
        """Give a classifier of the module's file as a run reads it.

        Args:
            facts: What the file keeps of the classifier.

        Returns:
            The classifier.

        Raises:
            ValueError: When the model serves several fields, whose categories one sheet entry
                would rank together under one field. A model imported from outside serves one
                field (A132).
        """
        if len(facts.jobs) != 1:
            problem = (
                f"classifier {facts.id} serves {len(facts.jobs)} fields, and a sheet names one"
            )
            raise ValueError(problem)
        (job,) = facts.jobs
        return cls(job=job, model=facts.id, mapping=facts.mapping)


def line_classifiers(facts: Iterable[ModelFacts]) -> tuple[LineClassifier, ...]:
    """Give a run's classifiers in the one order in which every sheet of the run lists them.

    A journal keeps each guess by the classifier's position in the sheet, and a retry builds its
    sheet from the stored record, which keeps no order of the plan. The order of the models'
    identifiers is the same from the plan and from the record (UC-33 E10, UC-02 E6).

    Args:
        facts: What the file keeps of each classifier of the run.

    Returns:
        The classifiers, in the order of their identifiers.
    """
    ordered = sorted(facts, key=lambda found: str(found.id))
    return tuple(LineClassifier.of(found) for found in ordered)


@dataclasses.dataclass(frozen=True, slots=True)
class LineMedium:
    """A medium that a run sends to the worker.

    Attributes:
        id: The medium.
        sequence: The sequence that holds the medium now.
        path: The medium's copy in the local store.
        place: Its place among the media of the run in the camera's order, which the joining of
            the boxes follows (D-478).
    """

    id: MediaId
    sequence: SequenceId
    path: Path
    place: int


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
        classifiers: The classifiers that the sheet lists, in its order.
        boxes: The boxes of the sequences that still wait for a medium, by the detector's
            category.
        tracks: The tracks of the sequences whose every medium is read.
        read: The sequences with a medium that the worker read.
        done: The media finished so far, read or not.
        unread: The media that the worker could not read.
        unfinished: The media of each sequence that the worker still has to finish.
        frames: The media of each sequence in the camera's order, in the form of a box's frame.
        sequence_count: The sequences that the run reads.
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
    classifiers: tuple[LineClassifier, ...] = ()
    boxes: dict[SequenceId, dict[str, list[FoundBox]]] = dataclasses.field(default_factory=dict)
    tracks: dict[SequenceId, tuple[FoundTrack, ...]] = dataclasses.field(default_factory=dict)
    read: set[SequenceId] = dataclasses.field(default_factory=set)
    done: int = 0
    unread: int = 0
    stopping: bool = False
    closed: bool = False
    ended: Ended | None = None
    unfinished: dict[SequenceId, set[Path]] = dataclasses.field(init=False)
    frames: dict[SequenceId, list[Frame]] = dataclasses.field(init=False)
    sequence_count: int = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """List the media of each sequence, all still to finish."""
        self.unfinished = defaultdict(set)
        self.frames = defaultdict(list)
        for path, medium in sorted(self.media.items(), key=lambda item: item[1].place):
            self.unfinished[medium.sequence].add(path)
            # The worker opens photos alone, so no frame has an instant yet.
            self.frames[medium.sequence].append((medium.id, None))
        self.sequence_count = len(self.unfinished)

    @property
    def sequences_done(self) -> int:
        """The sequences whose every medium the worker finished (UC-33 main.4)."""
        return self.sequence_count - len(self.unfinished)

    @property
    def threshold(self) -> float:
        """The detection threshold at the run's start, or the recompute's own (D-965, D-835)."""
        chosen = next(use for use in self.body.model_uses if use.model == self.detector.model)
        given = chosen.detection_threshold
        return DEFAULT_DETECTION_THRESHOLD if given is None else given

    def standing(self, *, works: bool) -> LineStanding:
        """Tell where the run stands in the line, for its estimated end.

        Args:
            works: Whether the worker has the run's sheet.

        Returns:
            The run's standing.
        """
        return LineStanding(
            run=self.body.id,
            detector=self.detector.model,
            media=len(self.media),
            done=self.done,
            task=self.task,
            works=works,
            quick=self.sheet.kind is JobKind.RECOMPUTE,
        )

    def take_in(self, result: Detected | MediumUnread) -> None:
        """Count one finished medium, and keep its boxes until its sequence is whole.

        Each box keeps every category that a classifier ranked, and a species model ranks more
        than two thousand. The boxes of a sequence therefore become tracks, with one name each, as
        soon as its last medium is read, so a run over a whole card stays small in memory.

        Args:
            result: The worker's result; one that names no medium of the run changes nothing.
        """
        medium = self.media.get(result.medium)
        if medium is None:
            return
        self.done += 1
        if isinstance(result, MediumUnread):
            self.unread += 1
        else:
            self._keep_boxes(medium, result)
        waiting = self.unfinished.get(medium.sequence)
        if waiting is not None:
            waiting.discard(result.medium)
            if not waiting:
                del self.unfinished[medium.sequence]
                self._join(medium.sequence)

    def join_rest(self) -> None:
        """Join the boxes of each sequence that a job ended without reading whole."""
        for sequence in tuple(self.boxes):
            self._join(sequence)

    def _keep_boxes(self, medium: LineMedium, result: Detected) -> None:
        self.read.add(medium.sequence)
        by_category = self.boxes.setdefault(medium.sequence, {})
        for found in result.boxes:
            known = found.category < len(self.categories)
            name = self.categories[found.category] if known else str(found.category)
            box = found.box
            by_category.setdefault(name, []).append(
                FoundBox(
                    frame=(medium.id, None),
                    rectangle=(box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height),
                    score=found.score,
                    rankings=found.rankings,
                )
            )

    def _join(self, sequence: SequenceId) -> None:
        found = self.boxes.pop(sequence, None)
        if not found:
            return
        self.tracks[sequence] = tracks_of(
            sequence,
            found,
            self.frames[sequence],
            TrackSettings(self.detector.model, self.threshold, self.sheet.classifiers),
        )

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


def sent_by(
    line: Iterable[LineRun], detector: ModelId, classifiers: frozenset[ModelId]
) -> frozenset[SequenceId]:
    """List the sequences to which runs of the line are to give these models' usual results.

    A lock on the module's file may keep back the row of such a run until the bus hands its record
    again. The reads of the file miss that run, so a second one would give each sequence the same
    proposals twice (D-833, D-835).

    Args:
        line: The runs that work or wait in the line.
        detector: The detector of the run that asks.
        classifiers: The classifiers of the run that asks, each of which the other run must send.

    Returns:
        The sequences.
    """
    return frozenset(
        sequence
        for run in line
        if run.detector.model == detector
        and classifiers <= {found.model for found in run.classifiers}
        and run.body.uses_usual_settings
        and not run.closed
        for sequence in run.body.sent_sequences
    )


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
        classifiers: The classifiers that name the animals in the detector's boxes.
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
    classifiers: tuple[LineClassifier, ...] = ()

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
        classifiers=run.classifiers,
    )


def animal_categories(
    categories: Sequence[str],
    mapping: Mapping[str, FieldValueId],
    animals: Collection[FieldValueId],
) -> tuple[int, ...]:
    """Give the positions of the detector's categories whose value is an animal.

    A species model reads only the boxes of these categories (UC-33 V1). For example, a detector
    that lists «animal» and «person» and maps only the first to an animal gives (0,).

    Args:
        categories: The detector's own categories, in the order of its output.
        mapping: The value that each category stands for.
        animals: The values that stand for an animal.

    Returns:
        The positions, in the order of the detector's categories.
    """
    return tuple(
        position for position, name in enumerate(categories) if mapping.get(name) in animals
    )


def box_classifiers(
    loaded: Sequence[tuple[LineClassifier, RunnableModel]], categories: tuple[int, ...]
) -> list[tuple[Path, BoxClassifier]]:
    """Give each classifier's weights and settings, as a job sheet lists them.

    Args:
        loaded: Each classifier with its files and categories on this computer.
        categories: The positions of the detector's categories whose boxes they read.

    Returns:
        The weights and settings, in the order of the classifiers.
    """
    return [
        (
            model.weights[0],
            BoxClassifier(
                input_size=model.settings.input_size,
                fields=(LearnedField(classifier.job, model.categories),),
                detector_categories=categories,
            ),
        )
        for classifier, model in loaded
    ]


# pylint: disable-next=too-many-arguments,too-many-positional-arguments  # One per sheet part.
def sheet_of(  # noqa: PLR0913, PLR0917  # One per sheet part.
    kind: JobKind,
    body: InferenceRunBody,
    detector: LineDetector,
    model: RunnableModel,
    paths: list[Path],
    classifiers: Sequence[tuple[Path, BoxClassifier]] = (),
) -> JobSheet:
    """Give the job sheet of a run over some media, with the settings that its record keeps.

    Args:
        kind: Whether the run starts, resumes or recomputes.
        body: The body of the run's record.
        detector: The detector that the worker runs.
        model: The detector's files and settings on this computer.
        paths: The media, in the order that the worker reads them.
        classifiers: The classifiers that name the animals in the detector's boxes.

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
    sheet = JobSheet.create(kind, str(body.id), list(model.weights), paths, settings)
    return sheet.with_classifiers(list(classifiers))


def proposals_of(
    run: LineRun, now: dt.datetime, kinds: Mapping[FieldValueId, TrackKind]
) -> list[ProposalBody]:
    """Give one proposal per track of the run, model and field, in a fixed order.

    The detector's proposal of a track comes first, then one of each classifier, which names the
    track from its crops (UC-33 V1, D-460). Each keeps its model, so the guesses of the current
    and the comparison model stay apart (UC-02 E6).

    Args:
        run: The finished run.
        now: When the run finished, by the trusted clock (D-371).
        kinds: What each value of the detector's mapping stands for. A category without a value
            there gives an animal, as a track that a person draws starts as one (D-288).

    Returns:
        The bodies of the Proposal records.
    """
    run.join_rest()
    proposals: list[ProposalBody] = []
    for sequence in sorted(run.tracks, key=str):
        for found in run.tracks[sequence]:
            value = run.detector.mapping.get(found.category)
            kind = TrackKind.ANIMAL if value is None else kinds.get(value, TrackKind.ANIMAL)
            track = ProposedTrack(
                id=found.id, number=found.number, kind=kind, detector=run.detector.model
            )
            guesses = [
                (
                    run.detector.model,
                    run.detector.job,
                    value,
                    found.category,
                    found.boxes[0].score,
                ),
                *(
                    (
                        run.classifiers[name.classifier].model,
                        name.field,
                        run.classifiers[name.classifier].mapping.get(name.category),
                        name.category,
                        name.probability,
                    )
                    for name in found.names
                ),
            ]
            proposals += [
                ProposalBody(
                    # One proposal per run, model, field and track, so its identifier follows
                    # from the four and a repeated end writes the same proposal.
                    id=ObservationId(uuid.uuid5(run.body.id, f"{model}/{field}/{found.id}")),
                    sequence=sequence,
                    track=track,
                    field=field,
                    value=proposed,
                    model_category=category,
                    classification_probability=probability,
                    classification_timestamp=now,
                    proposed_by=model,
                    inference_run=run.body.id,
                    boxes=found.boxes,
                    names_sensitive_species=0,
                )
                for model, field, proposed, category, probability in guesses
            ]
    return proposals


def marks_of(proposals: Iterable[ProposalBody], threshold: float) -> list[ProposedMarkBody]:
    """Give the mark not public of each medium on which a person or a vehicle shows (D-966).

    Args:
        proposals: The proposals that the run records, so a mark never names one that it left out.
        threshold: The run's detection threshold. A box under it marks nothing (D-965).

    Returns:
        One mark for each medium, set by the detector's first proposal that shows one there.
    """
    marks: dict[MediaId, ProposedMarkBody] = {}
    for found in proposals:
        # A classifier reads animals alone, so a track of another kind has the detector's proposal.
        if found.track.kind is TrackKind.ANIMAL:
            continue
        for box in found.boxes:
            if box.score >= threshold and box.medium not in marks:
                marks[box.medium] = ProposedMarkBody(
                    medium=box.medium, set_by=found.id, inference_run=found.inference_run
                )
    return list(marks.values())


def unheld(proposals: Sequence[ProposalBody], uses: Sequence[ModelUseBody]) -> list[ProposalBody]:
    """Leave out what a run read again for another model.

    A sheet lists every medium for every model of the run, so a model reads again the sequences
    that only another model lacks, and it keeps the result that it held (D-835). A result that
    another run gave a model since this run started is not left out, so the later one stays in
    the history (D-926).

    Args:
        proposals: The proposals of a run.
        uses: Each model of the run, with the sequences that it reads only for another model.

    Returns:
        The proposals to record, in the order given.
    """
    again = {use.model: frozenset(use.read_again) for use in uses}
    return [found for found in proposals if found.sequence not in again.get(found.proposed_by, ())]


def flagged(
    proposals: Sequence[ProposalBody], sensitive: Collection[FieldValueId]
) -> list[ProposalBody]:
    """Mark each proposal that names a sensitive species, which protects its station (D-949).

    Args:
        proposals: The proposals of a run.
        sensitive: The values that name a species which the rule in force marks as sensitive.

    Returns:
        The same proposals, each with 1 as its mark when its value is sensitive.
    """
    return [
        found.model_copy(update={"names_sensitive_species": 1})
        if found.value in sensitive
        else found
        for found in proposals
    ]
