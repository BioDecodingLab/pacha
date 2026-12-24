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

The same line serves the runs that a person starts in UC-33 and the recompute of one sequence in
UC-02 V16 (``start``), and her cancel and retry (``cancel``, ``retry``). A power cut loses the
boxes that the core holds until the run ends, so the core also appends each result to a journal
file of the run, which only a retry reads: the retried run takes the boxes back from it and scores
the media that its journal lacks (UR7 of docs/design/models-and-datasets.md, QA-4, D-577). The
journal is no record, since a cancelled or failed run discards it (D-570).
"""

import dataclasses
import datetime as dt
import json
import queue
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from pydantic import JsonValue, ValidationError

from pacha.models.ports import ModelFilesPort, Outbox, WorkerPort
from pacha.models.restart_reads import (
    coming_from_other_runs,
    removed_sequences,
    sequences_holding,
    withdrawn_sequences,
)
from pacha.models.run_bodies import (
    RECORD_VERSION,
    InferenceRunBody,
    ModelUseBody,
    ProposalBody,
    ProposedBox,
)
from pacha.models.runs import RunOrder, lowest_score_for, media_to_resume, run_detector
from pacha.models.store import ModelFacts, ModelStore
from pacha.models.worker_messages import (
    FROM_WORKER,
    Detected,
    DetectedBox,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    MediumUnread,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelUseRole,
    StopReason,
    TaskKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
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
from pacha.shared_kernel.paths import joined
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.work import BackgroundWork, HardwareUse, TaskProgress


@dataclasses.dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One port for each outside service of a run.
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
        journals: The folder of the run journals, one file for each run that works on this
            computer (QA-4).
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    work: BackgroundWork
    worker: WorkerPort
    model_files: ModelFilesPort
    media_store: Path
    journals: Path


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
    journal: Path
    boxes: dict[tuple[SequenceId, int], list[ProposedBox]] = dataclasses.field(
        default_factory=lambda: defaultdict(list)
    )
    read: set[SequenceId] = dataclasses.field(default_factory=set)
    done: int = 0
    unread: int = 0
    stopping: bool = False
    closed: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each part of a run's record.
class _Launch:
    """What a run needs to start, from the run after an import or from a person's order."""

    author: PersonId
    detector: _Detector
    media: list[_Medium]
    uses: tuple[ModelUseBody, ...]
    cards: tuple[CardId, ...]
    started_by: PersonId | None = None
    batch: BatchId | None = None
    deployments: tuple[DeploymentId, ...] = ()
    survey: SurveyId | None = None
    recompute: bool = False
    brighter_copy: bool = False
    threshold: float | None = None


class CardClassifications:
    """Starts the runs and turns the worker's results into records (D-833, UC-33, UC-02 V16).

    Every method except ``receive`` runs on the core's thread, the one that opened the module
    files and made the bus. PACHA's start hands ``receive`` to the worker's adapter, calls
    ``start_owed`` once each operation of the local API returns, and calls ``deliver`` whenever
    the worker's results wait (S9 of D-1061). The operations of UC-33 and UC-02 V16 reach the
    line through ``start``, ``cancel`` and ``retry``, which serve the port InferenceLine.
    """

    def __init__(self, own: OwnFile, ports: ClassificationPorts) -> None:
        """Keep the module's file and the services.

        Args:
            own: The module's own file, open for writing.
            ports: The services that the runs use.
        """
        self._own = own
        self._store = ModelStore(own)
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

        A run of this line whose sequences a regrouping removed, here or on another computer,
        starts again first, over the sequences that now hold its media and still need the run
        (UC-14 V3.2, V8.2; D-833, D-835). A sequence withdrawn from annotation is left out, and
        a card left with no sequence gets no run (D-302).

        The run uses the current detector, the only kind of model that the core sends so far.
        Without one, no job has a model to run, and the owed sequences are taken with no run, so
        a later choice of model skips that import (UC-14 main.4). The one exception is an update
        that replaces the module's file while the import's Sequence records still wait: the
        replay owes those sequences again, and the detector current by then runs over them (S2
        of D-1061).

        Returns:
            The runs started or queued: the runs that start again, then the new ones in the order
            of their cards.
        """
        owed = self._owed()
        started = self._restart_regrouped(owed)
        if not owed:
            return started
        facts = self._store.current_detector()
        media = self._media_of(owed) if facts is not None else {}
        self._take(owed)
        if facts is None:
            return started
        detector = _detector_of(facts)
        for card in sorted(media, key=str):
            authors = {owed[medium.sequence] for medium in media[card]}
            author = min(authors, key=str)
            use = ModelUseBody(
                model=detector.model,
                role=ModelUseRole.CURRENT,
                untested_when_run=detector.untested,
                detection_threshold=detector.detection_threshold,
            )
            started.append(self._launch(_Launch(author, detector, media[card], (use,), (card,))))
        return started

    def readable(self, sequences: Sequence[SequenceId]) -> list[SequenceId]:
        """Keep the sequences that have a medium whose copy this computer holds.

        Args:
            sequences: The sequences.

        Returns:
            Those that PACHA can read, in the order given.
        """
        found = {medium.sequence for medium in self._media_for(sequences)}
        return [sequence for sequence in sequences if sequence in found]

    def start(self, order: RunOrder) -> InferenceRunId:
        """Record the run that a person asked for, and send its sheet unless the hardware is held.

        The sheet lists the media of the run's detector only: each model gets the sequences that
        lack its own usual result, and the core sends no other kind of model (UC-33 E4.1, D-835).
        A run whose detector has no sequence has nothing for the worker to do, so it ends at once
        and covers no sequence, which leaves every other model without a usual result.

        Args:
            order: The run, which names its models, their sequences and what it covers.

        Returns:
            The new run.

        Raises:
            ValueError: When no medium of the detector's sequences is on this computer.
        """
        chosen = order.detector
        media = self._media_for(chosen.sequences)
        if chosen.sequences and not media:
            problem = "no medium of the run's sequences is on this computer"
            raise ValueError(problem)
        detector = _detector_of(self._store.facts(chosen.model))
        uses = tuple(
            ModelUseBody(
                model=use.model,
                role=use.role,
                untested_when_run=use.untested,
                detection_threshold=use.detection_threshold,
            )
            for use in order.models
        )
        return self._launch(
            _Launch(
                order.author,
                detector,
                media,
                uses,
                tuple(sorted(order.cards, key=str)),
                started_by=order.started_by,
                batch=order.batch,
                deployments=tuple(sorted(order.deployments, key=str)),
                survey=order.survey,
                recompute=order.recompute,
                brighter_copy=order.brighter_copy,
                threshold=chosen.detection_threshold if order.recompute else None,
            )
        )

    def cancel(self, run: InferenceRunId, member: PersonId) -> None:
        """End a run Failed with the reason cancelled; it writes no proposals (D-570).

        A run that works stops the worker at its next medium, and the next run in the line starts
        once the worker's end arrives. A run that waits leaves the line. A run that this line
        does not hold, such as an interrupted one, only gets its end record.

        Args:
            run: The run.
            member: The person who cancels it, who signs the record of its end.
        """
        if self._end_in_line(run, StopReason.CANCELLED, member):
            return
        latest, body = self._stored(run)
        ended = body.model_copy(
            update={
                "state": InferenceRunState.FAILED,
                "ended_at": self._ports.clock.now(),
                "stop_reason": StopReason.CANCELLED,
                "covered_sequences": (),
            }
        )
        self._ports.outbox.append(
            self._record("InferenceRun", member, ended, superseded=RecordId(latest))
        )
        self._journal_of(run).unlink(missing_ok=True)

    def _end_in_line(self, run: InferenceRunId, reason: StopReason, member: PersonId) -> bool:
        """End a run that works or waits in this line, and tell whether the line held it.

        A working run stops the worker at its next medium, and the line sends the next sheet once
        the worker's end arrives. A waiting run leaves the line.
        """
        working = self._runs.get(str(run))
        if working is not None:
            working.stopping = True
            working.closed = True
            self._ports.outbox.append(
                self._closed(working, InferenceRunState.FAILED, reason, (), member)
            )
            working.progress.stopped()
            self._ports.worker.stop(run)
            working.journal.unlink(missing_ok=True)
            return True
        waiting = next((queued for queued in self._queued if queued.body.id == run), None)
        if waiting is None:
            return False
        self._queued.remove(waiting)
        self._ports.outbox.append(
            self._closed(waiting, InferenceRunState.FAILED, reason, (), member)
        )
        waiting.progress.stopped()
        return True

    def _restart_regrouped(self, owed: dict[SequenceId, PersonId]) -> list[InferenceRunId]:
        """Start again each run of the line that a removal took sequences from.

        The sequences that such a run takes from ``owed`` leave it, so no second run takes them
        (UC-14 V3.2, V8.2; D-833).
        """
        # A run whose task the list shows cancelled or stopped is ending, whether the person
        # cancelled it or a restart ended it, so nothing starts it again (UC-50 V1.2).
        line = [
            run
            for run in [*self._runs.values(), *self._queued]
            if not self._ports.work.is_cancelled(run.progress.task)
        ]
        removed = removed_sequences(self._own.connection) if line else frozenset()
        restarted = [
            self._restart(run, removed, owed)
            for run in line
            if removed.intersection(run.body.sent_sequences)
        ]
        return [run for run in restarted if run is not None]

    def _restart(
        self,
        run: _Run,
        removed: frozenset[SequenceId],
        owed: dict[SequenceId, PersonId],
    ) -> InferenceRunId | None:
        """End one run over removed sequences and start the run that continues it.

        The new run keeps the person, models and scope of the old one. It runs over the
        sequences that now hold the old run's media, whatever scope the person chose, since a
        recompute or a run over batches records no card to search. A withdrawn sequence is left
        out (D-302). A run with no media left on this computer fails for that reason, and no run
        continues it.

        A run with the usual settings also leaves out each sequence that holds the usual result
        of its detector (D-835), and each new one that another run is to give that result
        (``coming_from_other_runs``).
        """
        connection = self._own.connection
        held = sequences_holding(connection, [medium.id for medium in run.media.values()])
        holding = held - removed - withdrawn_sequences(connection)
        media = self._media_for(holding)
        if not media:
            self._end_in_line(run.body.id, StopReason.MEDIA_MISSING_OR_CHANGED, run.author)
            return None
        if run.body.uses_usual_settings:
            detector = run.detector.model
            coming = coming_from_other_runs(connection, detector, run.body.sent_sequences)
            served = self._store.usual_results(detector) | coming
            media = [medium for medium in media if medium.sequence not in served]
        self._end_in_line(run.body.id, StopReason.CONTINUED_BY_NEW_RUN, run.author)
        if not media:
            return None
        # A recompute or a run of another model leaves the new sequences owed, so the current
        # detector still gives them their usual proposals (D-833, UC-02 V16).
        if self._gives_the_usual_proposals(run):
            taken = [sequence for sequence in holding if sequence in owed]
            self._take(taken)
            for sequence in taken:
                owed.pop(sequence)
        return self._launch(_again(run, media))

    def _gives_the_usual_proposals(self, run: _Run) -> bool:
        current = self._store.current_detector()
        return (
            run.body.uses_usual_settings
            and current is not None
            and current.id == run.detector.model
        )

    def retry(self, run: InferenceRunId, member: PersonId) -> None:
        """Continue an Interrupted run with the media that its journal lacks (QA-4, D-577).

        The run takes the boxes of the media it finished back from its journal, and the worker
        scores only the other media, so a medium that an import added since the cut is scored
        and a finished one never twice. A run that finds another run holding the hardware waits
        Queued behind it (D-255).

        Args:
            run: The Interrupted run.
            member: The person who retries it, who signs the record of its new start.

        Raises:
            ValueError: When the run used no current or named detector, which the worker runs.
        """
        latest, stored = self._stored(run)
        detector = self._detector_of_stored(run, stored)
        model = self._ports.model_files.runnable(detector.model)
        media = self._media_for(stored.sent_sequences)
        kept = self._finished_media(run, media)
        paths = media_to_resume([medium.path for medium in media], kept)
        waits = bool(self._runs or self._queued)
        body = stored.model_copy(
            update={
                "state": InferenceRunState.QUEUED if waits else InferenceRunState.RUNNING,
                "started_at": None if waits else self._ports.clock.now(),
                "ended_at": None,
                "stop_reason": None,
                "covered_sequences": (),
                "media_not_read": sum(
                    isinstance(message, MediumUnread) for message in kept.values()
                ),
            }
        )
        record = self._record("InferenceRun", member, body, superseded=RecordId(latest))
        self._ports.outbox.append(record)
        started = _Run(
            latest=record,
            body=body,
            detector=detector,
            categories=model.categories,
            author=member,
            progress=self._ports.work.start(
                TaskKind.INFERENCE, member, len(media), HardwareUse.LONG_RUN
            ),
            sheet=JobSheet.create(
                JobKind.RESUME,
                str(run),
                list(model.weights),
                paths,
                dataclasses.replace(model.settings, brighter_copy=stored.uses_brighter_copy),
            ),
            media={medium.path: medium for medium in media},
            journal=self._journal_of(run),
        )
        self._keep_task(run, started.progress.task)
        for message in kept.values():
            if isinstance(message, Detected):
                self._detected(started, message)
            else:
                self._advance(started, message.medium, read=False)
        if waits:
            self._queued.append(started)
        else:
            self._send(started)

    def _detector_of_stored(self, run: InferenceRunId, stored: InferenceRunBody) -> _Detector:
        """Give the detector that a stored run ran, picked as the run picked it at its start."""
        facts = {use.model: self._store.facts(use.model) for use in stored.model_uses}
        chosen = run_detector(
            (use.model, use.role) for use in stored.model_uses if facts[use.model].detector
        )
        if chosen is None:
            problem = f"run {run} used no current or named detector, the kind that the core sends"
            raise ValueError(problem)
        return _detector_of(facts[chosen])

    def _finished_media(
        self, run: InferenceRunId, media: Sequence[_Medium]
    ) -> dict[Path, Detected | MediumUnread]:
        """Give the first journal result of each medium of the run that the journal holds."""
        # The set is built once, since a run over a survey holds 100,000 media and as many lines.
        listed = {medium.path for medium in media}
        kept: dict[Path, Detected | MediumUnread] = {}
        for message in self._journalled(run):
            if message.medium in listed:
                kept.setdefault(message.medium, message)
        return kept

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
            if isinstance(message, Ended):
                del self._runs[message.subject]
                # A cancelled run wrote its end when the person cancelled it (D-570).
                if not run.closed:
                    self._end(run, message)
                self._send_next()
            elif run.closed:
                continue
            elif isinstance(message, Detected):
                self._journal(run, message)
                self._detected(run, message)
            elif isinstance(message, MediumUnread):
                self._journal(run, message)
                self._advance(run, message.medium, read=False)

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

    def _keep_task(self, run: InferenceRunId, task: TaskId) -> None:
        # No record carries the shell's task of a run, so this file keeps it (UC-14 main.4).
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO run_task VALUES (?, ?)", (str(run), str(task))
            )

    def _take(self, owed: Iterable[SequenceId]) -> None:
        # The sequences are taken before their run's record goes out, so a cut between the two
        # leaves them without a result rather than with two runs; an annotator's computer then
        # finds their proposals when she opens them (D-255).
        with self._own.transaction() as connection:
            connection.executemany(
                "UPDATE classification_owed SET taken = 1 WHERE sequence = ?",
                [(str(sequence),) for sequence in owed],
            )

    def _media_of(self, owed: Mapping[SequenceId, PersonId]) -> dict[CardId, list[_Medium]]:
        found: dict[CardId, list[_Medium]] = defaultdict(list)
        for medium, card in self._media_with_cards(owed):
            found[card].append(medium)
        return found

    def _media_for(self, sequences: Iterable[SequenceId]) -> list[_Medium]:
        return [medium for medium, _ in self._media_with_cards(sequences)]

    def _media_with_cards(self, sequences: Iterable[SequenceId]) -> list[tuple[_Medium, CardId]]:
        # The media come in the order of their paths whatever the order of the sequences, so every
        # sheet of a run lists them in one fixed order and the worker scores them the same way each
        # time (UR5 of docs/design/models-and-datasets.md).
        found: list[tuple[_Medium, CardId]] = []
        for sequence in sequences:
            rows = self._own.connection.execute(
                "SELECT id, card, store_path FROM imported_medium WHERE sequence = ?"
                " ORDER BY store_path",
                (str(sequence),),
            ).fetchall()
            for medium, card, store_path in rows:
                path = joined(self._ports.media_store, str(store_path))
                # A cancelled import removes the copies of the files it took back, so only the
                # media whose copy stays in the store are sent (UC-14 V15).
                if path.is_file():
                    found.append(
                        (
                            _Medium(MediaId(uuid.UUID(str(medium))), sequence, path),
                            CardId(uuid.UUID(str(card))),
                        )
                    )
        return sorted(found, key=lambda item: str(item[0].path))

    def _launch(self, launch: _Launch) -> InferenceRunId:
        if not launch.media:
            return self._end_unrun(launch)
        model = self._ports.model_files.runnable(launch.detector.model)
        run = InferenceRunId(uuid.uuid4())
        # A recompute is a quick request: the worker takes it ahead of a long run, which keeps
        # its place, so it never waits for the hardware (S7 of D-1061).
        hardware = HardwareUse.QUICK_REQUEST if launch.recompute else HardwareUse.LONG_RUN
        progress = self._ports.work.start(
            TaskKind.INFERENCE, launch.author, len(launch.media), hardware
        )
        self._keep_task(run, progress.task)
        # The list shows the task Queued while another long run holds the hardware, so the run
        # waits too, and its sheet goes out when that run ends (UC-33 E8, D-394, D-1079).
        waits = not launch.recompute and bool(self._runs or self._queued)
        body = self._new_body(
            launch,
            run,
            state=InferenceRunState.QUEUED if waits else InferenceRunState.RUNNING,
            started_at=None if waits else self._ports.clock.now(),
        )
        record = self._record("InferenceRun", launch.author, body)
        self._ports.outbox.append(record)
        settings = dataclasses.replace(
            model.settings,
            lowest_score=lowest_score_for(model.settings.lowest_score, launch.threshold),
            brighter_copy=launch.brighter_copy,
        )
        sheet = JobSheet.create(
            JobKind.RECOMPUTE if launch.recompute else JobKind.INFERENCE,
            str(run),
            list(model.weights),
            [medium.path for medium in launch.media],
            settings,
        )
        started = _Run(
            latest=record,
            body=body,
            detector=launch.detector,
            categories=model.categories,
            author=launch.author,
            progress=progress,
            sheet=sheet,
            media={medium.path: medium for medium in launch.media},
            journal=self._journal_of(run),
        )
        if waits:
            self._queued.append(started)
        else:
            self._send(started)
        return run

    def _end_unrun(self, launch: _Launch) -> InferenceRunId:
        """Record a run that has no medium for the worker as Finished at once, covering nothing.

        The core sends the worker no classifier yet, so a run whose detector holds a result
        for every sequence has nothing to do, although a species model of the run still lacks
        its result. The run holds neither the hardware nor a task, and it covers no sequence,
        so no model gains a usual result and a later run finds those sequences again (UR4 of
        docs/design/models-and-datasets.md, D-835).
        """
        run = InferenceRunId(uuid.uuid4())
        now = self._ports.clock.now()
        body = self._new_body(
            launch, run, state=InferenceRunState.FINISHED, started_at=now, ended_at=now
        )
        self._ports.outbox.append(self._record("InferenceRun", launch.author, body))
        return run

    def _new_body(
        self,
        launch: _Launch,
        run: InferenceRunId,
        *,
        state: InferenceRunState,
        started_at: dt.datetime | None,
        ended_at: dt.datetime | None = None,
    ) -> InferenceRunBody:
        """Give the body of a new run's first record, which covers no sequence yet."""
        return InferenceRunBody(
            id=run,
            state=state,
            started_at=started_at,
            ended_at=ended_at,
            stop_reason=None,
            media_not_read=0,
            cards=launch.cards,
            sent_sequences=tuple(sorted({medium.sequence for medium in launch.media}, key=str)),
            covered_sequences=(),
            started_by=launch.started_by,
            model_uses=launch.uses,
            batch=launch.batch,
            deployments=launch.deployments,
            survey=launch.survey,
            uses_usual_settings=not launch.recompute,
            uses_brighter_copy=launch.brighter_copy,
        )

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
            # the worker sees its sheet, and keeps no unit (UC-50 V1.2, D-570). A retried run
            # keeps the units that its journal gave back.
            if not run.progress.advance(run.done):
                self._ports.outbox.append(
                    self._closed(run, InferenceRunState.FAILED, StopReason.CANCELLED, ())
                )
                run.progress.stopped()
                run.journal.unlink(missing_ok=True)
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

    def _journal(self, run: _Run, message: Detected | MediumUnread) -> None:
        """Append one result to the run's journal, so a power cut loses no finished medium."""
        run.journal.parent.mkdir(parents=True, exist_ok=True)
        with run.journal.open("a", encoding="utf-8") as journal:
            journal.write(message.model_dump_json() + "\n")

    def _journalled(self, run: InferenceRunId) -> list[Detected | MediumUnread]:
        """Read the results that a run's journal holds, in the order the worker sent them.

        A line that cannot be read ends the list: a power cut may leave the last line half
        written, and the worker then scores that medium again (D-577).
        """
        journal = self._journal_of(run)
        if not journal.is_file():
            return []
        found: list[Detected | MediumUnread] = []
        for line in journal.read_text(encoding="utf-8").splitlines():
            try:
                message = FROM_WORKER.validate_json(line)
            except ValidationError:
                break
            if isinstance(message, Detected | MediumUnread):
                found.append(message)
        return found

    def _end(self, run: _Run, ended: Ended) -> None:
        now = self._ports.clock.now()
        run.journal.unlink(missing_ok=True)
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
        author: PersonId | None = None,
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
            "InferenceRun",
            run.author if author is None else author,
            body,
            superseded=RecordId(run.latest.identifier),
        )

    def _stored(self, run: InferenceRunId) -> tuple[uuid.UUID, InferenceRunBody]:
        """Read a run's latest record from the module's file, as its body and its identifier."""
        row = self._own.connection.execute(
            "SELECT state, period, stop_reason, uses_usual_settings, uses_brighter_copy,"
            " media_not_read, batch, deployments, survey, cards, covered_sequences, started_by,"
            " record FROM inference_run WHERE id = ?",
            (str(run),),
        ).fetchone()
        if row is None:
            # The caller chose the run from the runs listed (P2), so the local API answers 404.
            message = f"no inference run {run}"
            raise UnknownIdentifierError(message)
        uses = self._own.connection.execute(
            "SELECT model, role, untested_when_run, detection_threshold FROM model_use"
            " WHERE inference_run = ? ORDER BY model",
            (str(run),),
        ).fetchall()
        sent = self._own.connection.execute(
            "SELECT sequence FROM run_sequence WHERE inference_run = ? ORDER BY sequence",
            (str(run),),
        ).fetchall()
        period = None if row[1] is None else json.loads(str(row[1]))
        body = InferenceRunBody(
            id=run,
            state=InferenceRunState(str(row[0])),
            started_at=None if period is None else dt.datetime.fromisoformat(period["start"]),
            ended_at=None
            if period is None or period["end"] is None
            else dt.datetime.fromisoformat(period["end"]),
            stop_reason=None if row[2] is None else StopReason(str(row[2])),
            media_not_read=int(row[5]),
            cards=tuple(CardId(uuid.UUID(card)) for card in json.loads(str(row[9]))),
            sent_sequences=tuple(SequenceId(uuid.UUID(str(seq[0]))) for seq in sent),
            covered_sequences=tuple(SequenceId(uuid.UUID(seq)) for seq in json.loads(str(row[10]))),
            started_by=None if row[11] is None else PersonId(uuid.UUID(str(row[11]))),
            model_uses=tuple(
                ModelUseBody(
                    model=ModelId(uuid.UUID(str(model))),
                    role=ModelUseRole(str(role)),
                    untested_when_run=bool(untested),
                    detection_threshold=None if threshold is None else float(threshold),
                )
                for model, role, untested, threshold in uses
            ),
            batch=None if row[6] is None else BatchId(uuid.UUID(str(row[6]))),
            deployments=tuple(DeploymentId(uuid.UUID(d)) for d in json.loads(str(row[7]))),
            survey=None if row[8] is None else SurveyId(uuid.UUID(str(row[8]))),
            uses_usual_settings=bool(row[3]),
            uses_brighter_copy=bool(row[4]),
        )
        return uuid.UUID(str(row[12])), body

    def _journal_of(self, run: InferenceRunId) -> Path:
        return self._ports.journals / f"{run}.jsonl"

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


def _again(run: _Run, media: list[_Medium]) -> _Launch:
    """Give the launch of a run that starts again over other media, with the rest as it was."""
    body = run.body
    recompute = not body.uses_usual_settings
    # A recompute lists its boxes down to the threshold that its person chose, which the run's
    # use of the detector keeps (UC-02 V16).
    chosen = next(use for use in body.model_uses if use.model == run.detector.model)
    return _Launch(
        run.author,
        run.detector,
        media,
        body.model_uses,
        body.cards,
        started_by=body.started_by,
        batch=body.batch,
        deployments=body.deployments,
        survey=body.survey,
        recompute=recompute,
        brighter_copy=body.uses_brighter_copy,
        threshold=chosen.detection_threshold if recompute else None,
    )


def _detector_of(facts: ModelFacts) -> _Detector:
    """Give a detector of the module's file as a run reads it."""
    return _Detector(
        job=min(facts.jobs, key=str),
        model=facts.id,
        untested=facts.untested,
        detection_threshold=facts.detection_threshold,
        mapping=facts.mapping,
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
