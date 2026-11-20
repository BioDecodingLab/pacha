"""The run of the models in use over the sequences that a card's import grouped (D-833).

Right after a card's import, PACHA runs the current detector over the card's sequences on the
computer that imported it. The coordinator who imported the card follows the run as a task in
the list of background work and may cancel it there (UC-14 main.4). The subscriber of the
module marks each sequence that this computer grouped as owed a run, and
``CardClassifications.start_owed`` starts one run per card once the import's act has returned
(pacha.models.subscriber). The worker sends its results from its own thread, so ``receive``
only queues them, and ``deliver`` turns them into signed records on the core's thread, because
the outbox, the bus and the module files serve only that thread (S10 of D-1061,
pacha.shared_kernel.bus).

One long run holds the hardware at a time, so a second card's run waits Queued with its job
sheet kept here. When the run that holds the hardware ends, this module sends the sheet of the
run that waited longest, since it runs every heavy run of the computer (D-394, S7 of D-1061).
The queue lives in memory until the shell's ``TaskView`` gives the next run, as D-1079 asks.
After a restart, a waiting run therefore stays Queued and a running run stays Running, until the
operations of UC-33 rebuild the queue through that view and retry an Interrupted run (UC-33 E10).

A run writes its proposals only once the worker has finished every medium, because a cancelled
task is discarded whole (D-570). Without a tracker, a sequence gets one proposal for each
category that the detector found in it, with every box of that category and the best score as
its probability (D-130).
"""

import dataclasses
import datetime as dt
import json
import queue
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Annotated, Final

from pydantic import Field, JsonValue

from pacha.models.ports import ModelFilesPort, Outbox, WorkerPort
from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    MediumUnread,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelUseRole,
    StopReason,
    TaskKind,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.work import BackgroundWork, HardwareUse, TaskProgress

RECORD_VERSION: Final = 1
"""The version of the InferenceRun and Proposal records that this module writes (D-1093)."""

type Flag = Annotated[int, Field(ge=0, le=1)]
"""A flag as a record's body keeps it, 1 for true and 0 for false, which the Field register reads.

The Field register reads a Proposal's ``names_sensitive_species`` in this form, so a JSON true or
false would make it refuse the record (pacha.field_register.reactions, D-949).
"""


@dataclasses.dataclass(frozen=True, slots=True)
class ClassificationPorts:
    """The services that the run after an import uses (C12 of D-1066).

    Attributes:
        outbox: The outbox of Synchronisation and membership, which hands records to the bus.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint (D-580).
        work: The list of background work, where the run shows as a task (D-1059, QA-9).
        worker: The models worker (D-1058).
        model_files: The weights, settings and categories of each stored model.
        media_store: The folder of Media's local store, which holds one folder per card (TC-11).
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    work: BackgroundWork
    worker: WorkerPort
    model_files: ModelFilesPort
    media_store: Path


class ModelUseBody(FrozenModel):
    """One model as the run used it, which ModelUse keeps (A18).

    Attributes:
        model: The model.
        role: Current for its job, since the run after an import uses the models in use.
        untested_when_run: Whether the model was still marked «sin probar» (D-851).
        detection_threshold: A detector's threshold at the run's start (D-965).
    """

    model: ModelId
    role: ModelUseRole
    untested_when_run: bool
    detection_threshold: float | None


class InferenceRunBody(FrozenModel):
    """The body of an InferenceRun record: the run's row, its model uses and its sequences.

    A run writes a record when it starts and one, superseding it, when it ends. A run that waits
    for the hardware first writes a Queued record, which the record of its start supersedes.

    Attributes:
        id: The run.
        state: Queued or Running at the start; Finished or Failed at the end.
        started_at: When the worker received the run, or None while it waits Queued.
        ended_at: When the run ended, or None while it runs.
        stop_reason: Why a Failed run stopped, such as Cancelled; the queries of UC-33 and
            UC-40 read it as this enumeration (C8 of D-1066).
        media_not_read: The media that the worker could not read.
        cards: The card whose import the run follows (A139).
        sent_sequences: The sequences whose media the job sheet lists.
        covered_sequences: The sequences with a medium that the worker read, once it finished
            (A140).
        started_by: Always None: PACHA starts the run after an import, not a person (D-856).
        model_uses: The models that the run used.
    """

    id: InferenceRunId
    state: InferenceRunState
    started_at: dt.datetime | None
    ended_at: dt.datetime | None
    stop_reason: StopReason | None
    media_not_read: int
    cards: tuple[CardId, ...]
    sent_sequences: tuple[SequenceId, ...]
    covered_sequences: tuple[SequenceId, ...]
    started_by: PersonId | None
    model_uses: tuple[ModelUseBody, ...]


class ProposedBox(FrozenModel):
    """One box of a proposal on one medium, with the detector's score.

    Attributes:
        medium: The medium.
        box: The rectangle relative to the medium.
        score: The detector's score, at or above the lowest kept score (D-255).
    """

    medium: MediaId
    box: Box
    score: float


class ProposalBody(FrozenModel):
    """The body of a Proposal record: one value that a model proposes for one field of a sequence.

    Annotation keeps the proposal as an observation of the sequence (concept C113), and the Field
    register reads ``sequence`` and ``names_sensitive_species`` to protect stations (D-949).

    Attributes:
        id: The proposal, as Annotation's observation.
        sequence: The sequence.
        field: The model's job, the field it proposes a value for.
        value: The field's value that the model's mapping gives the category, or None.
        model_category: The category as the model names it.
        classification_probability: The best score of the category's boxes (D-130).
        classification_timestamp: When the run wrote the proposal.
        proposed_by: The model.
        inference_run: The run.
        boxes: Every box of the category in the sequence's media, best score first.
        names_sensitive_species: Always 0 for a detector, which names no species.
    """

    id: ObservationId
    sequence: SequenceId
    field: ObservationFieldId
    value: FieldValueId | None
    model_category: str
    classification_probability: float
    classification_timestamp: dt.datetime
    proposed_by: ModelId
    inference_run: InferenceRunId
    boxes: tuple[ProposedBox, ...]
    names_sensitive_species: Flag


@dataclasses.dataclass(frozen=True, slots=True)
class _Detector:
    """The current detector of a job, as the module's file holds it."""

    job: ObservationFieldId
    model: ModelId
    untested: bool
    detection_threshold: float | None
    mapping: Mapping[str, FieldValueId]


@dataclasses.dataclass(frozen=True, slots=True)
class _Medium:
    """A medium that a run sends to the worker."""

    id: MediaId
    sequence: SequenceId
    path: Path


@dataclasses.dataclass(slots=True)
# pylint: disable-next=too-many-instance-attributes  # A run keeps what its end record needs.
class _Run:
    """A run of this computer that waits for the hardware or for the worker's results."""

    latest: Record
    body: InferenceRunBody
    detector: _Detector
    categories: tuple[str, ...]
    author: PersonId
    progress: TaskProgress
    sheet: JobSheet
    media: dict[Path, _Medium]
    boxes: dict[tuple[SequenceId, int], list[ProposedBox]] = dataclasses.field(
        default_factory=lambda: defaultdict(list)
    )
    read: set[SequenceId] = dataclasses.field(default_factory=set)
    done: int = 0
    unread: int = 0
    stopping: bool = False


class CardClassifications:
    """Starts the run after each import and turns the worker's results into records (D-833).

    Every method except ``receive`` runs on the core's thread, the one that opened the module
    files and made the bus. PACHA's start hands ``receive`` to the worker's adapter, calls
    ``start_owed`` once each operation of the local API returns, and calls ``deliver`` whenever
    the worker's results wait (S9 of D-1061).
    """

    def __init__(self, own: OwnFile, ports: ClassificationPorts) -> None:
        """Keep the module's file and the services.

        Args:
            own: The module's own file, open for writing.
            ports: The services that the runs use.
        """
        self._own = own
        self._ports = ports
        self._inbox: queue.SimpleQueue[FromWorker] = queue.SimpleQueue()
        self._runs: dict[str, _Run] = {}
        self._queued: deque[_Run] = deque()

    def receive(self, message: FromWorker) -> None:
        """Queue one result of the worker; safe to call from the worker's thread.

        Args:
            message: The result.
        """
        self._inbox.put(message)

    def start_owed(self) -> list[InferenceRunId]:
        """Start one run for each card with sequences that this computer grouped and no run took.

        A sequence withdrawn from annotation is left out, and a card left with no sequence gets
        no run (D-302).

        The run uses the current detector, the only kind of model that the worker runs so far.
        Without one, no job has a model to run, and the owed sequences are taken with no run, so
        a later choice of model skips that import (UC-14 main.4). The one exception is an update
        that replaces the module's file while the import's Sequence records still wait: the
        replay owes those sequences again, and the detector current by then runs over them (S2
        of D-1061).

        Returns:
            The runs started or queued, in the order of their cards.
        """
        owed = self._owed()
        if not owed:
            return []
        detector = self._current_detector()
        media = self._media_of(owed) if detector is not None else {}
        self._take(owed)
        if detector is None:
            return []
        started: list[InferenceRunId] = []
        for card in sorted(media, key=str):
            authors = {owed[medium.sequence] for medium in media[card]}
            author = min(authors, key=str)
            started.append(self._start(card, media[card], detector, author))
        return started

    def deliver(self) -> None:
        """Turn every queued result of the worker into progress, and each end into records."""
        while True:
            try:
                message = self._inbox.get_nowait()
            except queue.Empty:
                return
            run = self._runs.get(message.subject)
            # Results of other subjects, such as a timing, belong to other operations.
            if run is None:
                continue
            if isinstance(message, Detected):
                self._detected(run, message)
            elif isinstance(message, MediumUnread):
                self._advance(run, message.medium, read=False)
            elif isinstance(message, Ended):
                del self._runs[message.subject]
                self._end(run, message)
                self._send_next()

    def _owed(self) -> dict[SequenceId, PersonId]:
        # An update that changes the module's tables replaces its file, which loses the taken
        # marks; the replay then marks the sequences that still wait as owed again (S2 of
        # D-1061). The replayed InferenceRun records list each sequence that a run took, so a
        # sequence sent to a run never runs twice (D-833, C52 of D-1079). A sequence withdrawn
        # from annotation is owed no run, whichever record came first (D-302).
        rows = self._own.connection.execute(
            "SELECT sequence, grouped_by FROM classification_owed WHERE taken = 0"
            " AND sequence NOT IN (SELECT sequence FROM run_sequence)"
            " AND sequence NOT IN (SELECT sequence FROM withdrawn_sequence)"
        ).fetchall()
        return {
            SequenceId(uuid.UUID(str(sequence))): PersonId(uuid.UUID(str(author)))
            for sequence, author in rows
        }

    def _take(self, owed: Iterable[SequenceId]) -> None:
        # The sequences are taken before their run's record goes out, so a cut between the two
        # leaves them without a result rather than with two runs; an annotator's computer then
        # finds their proposals when she opens them (D-255).
        with self._own.transaction() as connection:
            connection.executemany(
                "UPDATE classification_owed SET taken = 1 WHERE sequence = ?",
                [(str(sequence),) for sequence in owed],
            )

    def _current_detector(self) -> _Detector | None:
        row = self._own.connection.execute(
            "SELECT job_setting.job, model.id, model.untested, detector.detection_threshold,"
            " model.mapped_value FROM job_setting"
            " JOIN model ON model.id = job_setting.current_model"
            " JOIN detector ON detector.id = model.id"
            " ORDER BY job_setting.job LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        job, model, untested, threshold, mapping = row
        values = json.loads(str(mapping))
        return _Detector(
            job=ObservationFieldId(uuid.UUID(str(job))),
            model=ModelId(uuid.UUID(str(model))),
            untested=bool(untested),
            detection_threshold=None if threshold is None else float(threshold),
            mapping={
                str(name): FieldValueId(uuid.UUID(str(value))) for name, value in values.items()
            },
        )

    def _media_of(self, owed: Mapping[SequenceId, PersonId]) -> dict[CardId, list[_Medium]]:
        found: dict[CardId, list[_Medium]] = defaultdict(list)
        for sequence in owed:
            rows = self._own.connection.execute(
                "SELECT id, card, store_path FROM imported_medium WHERE sequence = ?"
                " ORDER BY store_path",
                (str(sequence),),
            ).fetchall()
            for medium, card, store_path in rows:
                path = self._ports.media_store / PurePosixPath(str(store_path))
                # A cancelled import removes the copies of the files it took back, so only the
                # media whose copy stays in the store are sent (UC-14 V15).
                if path.is_file():
                    found[CardId(uuid.UUID(str(card)))].append(
                        _Medium(MediaId(uuid.UUID(str(medium))), sequence, path)
                    )
        return found

    def _start(
        self, card: CardId, media: list[_Medium], detector: _Detector, author: PersonId
    ) -> InferenceRunId:
        model = self._ports.model_files.runnable(detector.model)
        run = InferenceRunId(uuid.uuid4())
        progress = self._ports.work.start(
            TaskKind.INFERENCE, author, len(media), HardwareUse.LONG_RUN
        )
        # The list shows the task Queued while another long run holds the hardware, so the run
        # waits too, and its sheet goes out when that run ends (UC-33 E8, D-394, D-1079).
        waits = bool(self._runs or self._queued)
        body = InferenceRunBody(
            id=run,
            state=InferenceRunState.QUEUED if waits else InferenceRunState.RUNNING,
            started_at=None if waits else self._ports.clock.now(),
            ended_at=None,
            stop_reason=None,
            media_not_read=0,
            cards=(card,),
            sent_sequences=tuple(sorted({medium.sequence for medium in media}, key=str)),
            covered_sequences=(),
            started_by=None,
            model_uses=(
                ModelUseBody(
                    model=detector.model,
                    role=ModelUseRole.CURRENT,
                    untested_when_run=detector.untested,
                    detection_threshold=detector.detection_threshold,
                ),
            ),
        )
        record = self._record("InferenceRun", author, body)
        self._ports.outbox.append(record)
        sheet = JobSheet.create(
            JobKind.INFERENCE,
            str(run),
            list(model.weights),
            [medium.path for medium in media],
            model.settings,
        )
        started = _Run(
            latest=record,
            body=body,
            detector=detector,
            categories=model.categories,
            author=author,
            progress=progress,
            sheet=sheet,
            media={medium.path: medium for medium in media},
        )
        if waits:
            self._queued.append(started)
        else:
            self._send(started)
        return run

    def _send(self, run: _Run) -> None:
        self._runs[str(run.body.id)] = run
        self._ports.worker.submit(run.sheet)

    def _send_next(self) -> None:
        """Send the sheet of the run that waited longest, once no run holds the hardware.

        Long runs keep their order of arrival in the queue of heavy tasks (S7 of D-1061).
        """
        while self._queued and not self._runs:
            run = self._queued.popleft()
            run.progress = self._ports.work.resume(run.progress.task)
            # A person may cancel a waiting run in the list. Its run then ends at once, before
            # the worker sees its sheet, and keeps no unit (UC-50 V1.2, D-570).
            if not run.progress.advance(0):
                self._ports.outbox.append(
                    self._closed(run, InferenceRunState.FAILED, StopReason.CANCELLED, ())
                )
                run.progress.stopped()
                continue
            run.body = run.body.model_copy(
                update={"state": InferenceRunState.RUNNING, "started_at": self._ports.clock.now()}
            )
            run.latest = self._record(
                "InferenceRun", run.author, run.body, superseded=RecordId(run.latest.identifier)
            )
            self._ports.outbox.append(run.latest)
            self._send(run)

    def _detected(self, run: _Run, message: Detected) -> None:
        medium = run.media.get(message.medium)
        if medium is not None:
            for found in message.boxes:
                run.boxes[medium.sequence, found.category].append(_proposed(medium, found))
        self._advance(run, message.medium, read=True)

    def _advance(self, run: _Run, path: Path, *, read: bool) -> None:
        medium = run.media.get(path)
        if medium is None:
            return
        run.done += 1
        if read:
            run.read.add(medium.sequence)
        else:
            run.unread += 1
        # A person may cancel the task in the list; the worker then stops at its next medium,
        # and the run writes no proposal (UC-50 E2, D-570).
        if not run.progress.advance(run.done) and not run.stopping:
            run.stopping = True
            self._ports.worker.stop(run.body.id)

    def _end(self, run: _Run, ended: Ended) -> None:
        now = self._ports.clock.now()
        if ended.outcome is JobOutcome.FINISHED and not run.stopping:
            proposals = [
                self._record("Proposal", run.author, body) for body in _proposals(run, now)
            ]
            covered = tuple(sorted(run.read, key=str))
            closing = self._closed(run, InferenceRunState.FINISHED, None, covered)
            self._ports.outbox.append(*proposals, closing)
            run.progress.finish()
            return
        # The record keeps the enumeration's value, which the queries of UC-33 and UC-40 read
        # back. A job that fails after its start cannot continue (UC-33 E3), and the list keeps
        # the worker's own words, where a person reads why (C8 of D-1066).
        reason = StopReason.CANCELLED if run.stopping else StopReason.CANNOT_CONTINUE
        self._ports.outbox.append(self._closed(run, InferenceRunState.FAILED, reason, ()))
        if run.stopping:
            run.progress.stopped()
        else:
            run.progress.fail(ended.reason or str(ended.outcome))

    def _closed(
        self,
        run: _Run,
        state: InferenceRunState,
        reason: StopReason | None,
        covered: tuple[SequenceId, ...],
    ) -> Record:
        """Give the record that ends a run, which supersedes the run's latest record."""
        body = run.body.model_copy(
            update={
                "state": state,
                "ended_at": self._ports.clock.now(),
                "stop_reason": reason,
                "media_not_read": run.unread,
                "covered_sequences": covered,
            }
        )
        return self._record(
            "InferenceRun", run.author, body, superseded=RecordId(run.latest.identifier)
        )

    def _record(
        self,
        record_type: str,
        author: PersonId,
        body: FrozenModel,
        superseded: RecordId | None = None,
    ) -> Record:
        return make_record(
            self._ports.clock,
            record_type=record_type,
            version=RECORD_VERSION,
            author=author,
            key=self._ports.key,
            body=_json_body(body),
            superseded_record=superseded,
        )


def _json_body(body: FrozenModel) -> dict[str, JsonValue]:
    """Give a body's JSON form, which a record carries and a reading model reads back."""
    written: dict[str, JsonValue] = json.loads(body.model_dump_json())
    return written


def _proposed(medium: _Medium, found: DetectedBox) -> ProposedBox:
    return ProposedBox(medium=medium.id, box=found.box, score=found.score)


def _proposals(run: _Run, now: dt.datetime) -> list[ProposalBody]:
    """Give one proposal per sequence and category that the detector found, in a fixed order."""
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
