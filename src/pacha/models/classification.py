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

The line lives in memory, so the first start of each launch of PACHA takes up the runs that the
last launch left. The run that it finds Running gets an Interrupted record and waits for a
person's retry, and the Queued runs return to the line in the order of their records (UC-33 E10,
D-577, D-1022). One task of the list of background work shows a run through its whole life, so a
retry from the report and one from the list continue the same task (UC-50 V2). ``RunTasks`` keeps
that task in step with the run's records (pacha.models.run_tasks).

A run writes its proposals only once the worker has finished every medium, because a cancelled
task is discarded whole (D-570). Without a tracker, a sequence gets one proposal for each
category that the detector found on its photos, with every box of that category there and the
best score as its probability (D-130). The species model, the models of turned-on fields and the
comparison model read the detector's animal boxes and give their proposals the same way (UC-33
V1).

The same line serves the runs that a person starts in UC-33 and the recompute of one sequence in
UC-02 V16 (``start``), and their cancel and retry (``cancel``, ``retry``). ``RunJournals`` keeps
each result of a run for a retry after a power cut, and ``RunRecords`` saves the records of the
runs and reads back the latest one of each (UR7 and IR24 of docs/design/models-and-datasets.md,
QA-4, D-577).
"""

import dataclasses
import json
import logging
import queue
import uuid
from collections import deque
from collections.abc import Callable, Collection, Sequence
from functools import partial
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.models.errors import InferenceRunNotCancellable
from pacha.models.line_runs import (
    Launch,
    LineDetector,
    LineRun,
    launch_over,
    line_classifiers,
    sent_by,
    sheet_of,
)
from pacha.models.owed_work import TakenMarks, WaitLog
from pacha.models.ports import ModelFilesPort, Outbox, RunnableModel, WorkerPort
from pacha.models.restart_reads import (
    coming_from_other_runs,
    lost_a_sequence,
    removed_sequences,
    sequences_holding,
    withdrawn_sequences,
)
from pacha.models.resumed_runs import ResumeSources, resumed_run
from pacha.models.run_bodies import RECORD_VERSION, ModelUseBody
from pacha.models.run_estimates import LineStanding
from pacha.models.run_fields import RunFields
from pacha.models.run_journal import RunJournals
from pacha.models.run_models import (
    model_use,
    planned_models,
    recorded_proposals,
    sheet_classifiers,
    with_read_again,
)
from pacha.models.run_progress import JournalledProgress
from pacha.models.run_tasks import (
    FILES_UNUSABLE,
    RUN_ENDED,
    RUN_NOT_FOUND,
    RUN_NOT_RECORDED,
    WORKER_NOT_STARTED,
    RunTasks,
    TaskEnd,
    failed,
    finished,
    stopped,
)
from pacha.models.runs import ENDED_RUN_STATES, RunOrder
from pacha.models.store import ModelStore
from pacha.models.stored_runs import RunRecords, run_of_task, task_of_run, unfinished_runs
from pacha.models.timing_store import TimingStore
from pacha.models.waiting_sequences import (
    LineMedia,
    a_sequence_waits,
    owed_sequences,
    served_sequences,
    take_sequences,
)
from pacha.models.worker_messages import (
    Detected,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    MediumUnread,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelUseRole,
    StopReason,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    InferenceRunId,
    MediaId,
    ModelId,
    PersonId,
    RecordId,
    SequenceId,
    TaskId,
)
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.work import BackgroundWork

_LOG: Final = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One port for each outside service of a run.
class ClassificationPorts:
    """The services that the run after an import uses (C12 of D-1066).

    Attributes:
        outbox: The outbox of Synchronisation and membership, which hands records to the bus.
        clock: The trusted clock, which dates each record (D-371).
        key: Gives this computer's key in force, by its full fingerprint. The line outlives a
            change of the key, so it reads the key at each record (D-580).
        person_of: Gives the person of a key, who signs the runs that a restart takes up; None
            while Synchronisation and membership knows of none.
        work: The list of background work, where the run shows as a task (D-1059, QA-9).
        worker: The models worker (D-1058).
        model_files: The weights, settings and categories of each stored model.
        media_store: The folder of Media's local store, which holds one folder per card (TC-11).
        left_out: The media of some sequences that no run reads (D-956).
        journals: The folder of the run journals, one file for each run that works on this
            computer (QA-4).
        fields: The fields whose models run and the values that Annotation knows (D-1038).
        frame_stride: Gives the organisation's stride for clips, None while none is set (D-252).
    """

    outbox: Outbox
    clock: TrustedClock
    key: Callable[[], ComputerKeyId]
    person_of: Callable[[ComputerKeyId], PersonId | None]
    work: BackgroundWork
    worker: WorkerPort
    model_files: ModelFilesPort
    media_store: Path
    left_out: Callable[[Sequence[SequenceId]], Collection[MediaId]]
    journals: Path
    fields: RunFields
    frame_stride: Callable[[], int | None]


# pylint: disable-next=too-many-instance-attributes  # One per service and per part of the line.
class CardClassifications:
    """Starts the runs and turns the worker's results into records (D-833, UC-33, UC-02 V16).

    Every method except ``receive`` runs on the core's thread, the one that opened the module
    files and made the bus. The core makes one line for its whole life
    (pacha.local_api.model_lines). The core gives each result of the worker to ``receive``, and
    calls ``deliver`` whenever results wait. ``start_owed`` runs when PACHA opens, after records
    arrive and after each call of the window (S9 of D-1061, D-1114). The operations of UC-33 and
    UC-02 V16 reach the line through ``start``, ``cancel`` and ``retry``, which serve the port
    InferenceLine.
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
        self._journals = RunJournals(ports.journals)
        self._journalled = JournalledProgress(
            own, self._journals, ports.media_store, ports.left_out
        )
        self._timings = TimingStore(own)
        self._records = RunRecords(own, ports.outbox)
        self._tasks = RunTasks(own, ports.work)
        self._media = LineMedia(own, ports.media_store, ports.left_out)
        self._runs: dict[str, LineRun] = {}
        self._queued: deque[LineRun] = deque()
        self._last_launch_taken_up = False
        self._taken = TakenMarks[SequenceId](partial(take_sequences, own))
        self._waits = WaitLog[ModelId](_LOG)

    def receive(self, message: FromWorker) -> None:
        """Queue one result of the worker; safe to call from the worker's thread.

        Args:
            message: The result.
        """
        self._inbox.put(message)

    def start_owed(self) -> list[InferenceRunId]:
        """Start one run for each card with sequences that this computer grouped and no run took.

        The first look of a launch takes up the runs that the last launch left, and every look
        continues the runs that a person retried in the list of background work (D-1022, UC-50
        V2). A look that finds nothing owed reads by index alone, because one follows every call
        of the window (D-1114). Every look ends by moving the line on, so no failure of an
        earlier step leaves a run waiting behind a free worker (UC-33 E8).

        A run of this line whose sequences a regrouping removed, here or on another computer,
        starts again first, over the sequences that now hold its media and still need the run
        (UC-14 V3.2, V8.2; D-833, D-835). A sequence withdrawn from annotation is left out, and
        a card left with no sequence gets no run (D-302).

        The run uses the current detector and the classifiers that the plan of a run lists, which
        name the animals in its boxes (D-852, D-980). Without a detector, no job has a box to
        read, and the owed sequences are taken with no run, so a later choice of model skips that
        import (UC-14 main.4). The one exception is an update that replaces the module's file
        while the import's Sequence records still wait: the replay owes those sequences again,
        and the detector current by then runs over them (S2 of D-1061). While the files of a
        model of the run are not whole on this computer, the sequences stay owed, so a card
        imported before the weights arrive still gets its run (D-833).

        Returns:
            The runs that start again, then the new ones in the order of their cards.
        """
        try:
            self._take_up_last_launch()
            self._continue_retried()
            return [*self._restart_regrouped(), *self._start_cards()]
        finally:
            self._go_on()

    def _start_cards(self) -> list[InferenceRunId]:
        """Start one run of the current detector and its classifiers for each card owed.

        The models' files come before the owed rows. The weights may take days to arrive, a
        season's cards may wait for them, and each call of the window waits for this look (QA-6).
        """
        self._taken.repeat_refused()
        if not a_sequence_waits(self._own.connection):
            return []
        facts = self._store.current_detector()
        if facts is None:
            self._taken.take(owed_sequences(self._own.connection))
            return []
        classifiers = [
            model
            for model in planned_models(self._store, self._ports.fields, None)
            if not model.detector
        ]
        ran = frozenset(use.model for use in classifiers)
        if not self._holds_files_of(facts.id, *ran):
            return []
        owed = owed_sequences(self._own.connection)
        served = served_sequences(self._own.connection, facts.id, ran) | sent_by(
            [*self._runs.values(), *self._queued], facts.id, ran
        )
        media = self._media.by_card(owed.keys() - served)
        sent = {card: {medium.sequence for medium in media[card]} for card in media}
        # A run already serves each of the others, this computer holds no copy of its media, or
        # no run reads them, such as media in «Papelera» (D-956).
        self._taken.take(owed.keys() - set().union(*sent.values()))
        detector = LineDetector.of(facts)
        uses = (
            ModelUseBody(
                model=detector.model,
                role=ModelUseRole.CURRENT,
                untested_when_run=detector.untested,
                detection_threshold=detector.detection_threshold,
            ),
            *(model_use(use, names_boxes=True) for use in classifiers),
        )
        named = line_classifiers(self._store.facts(use.model) for use in classifiers)
        started: list[InferenceRunId] = []
        for card in sorted(media, key=str):
            author = min((owed[sequence] for sequence in sent[card]), key=str)
            launch = Launch(author, detector, media[card], uses, (card,), classifiers=named)
            started.append(self._launch(launch))
            self._taken.take(sent[card])
        return started

    def _holds_files_of(self, *models: ModelId) -> bool:
        """Tell whether the worker could run each model, and log once while one could not."""
        for model in models:
            try:
                self._runnable(model)
            except UnknownIdentifierError as refusal:
                self._waits.waits(model, logging.INFO, "The runs wait for a model: %s", refusal)
                return False
            self._waits.ended(model)
        return True

    def _runnable(self, model: ModelId) -> RunnableModel:
        """Give what the worker needs to run a model, or refuse the act that asks for the run.

        A computer that did not import the model lacks its files until the cloud store's copy
        arrives, whole or half copied at first. The contracts name no exception for that state,
        so the local API answers it as a model that this computer does not know (UR20 of
        docs/design/models-and-datasets.md, D-1114).

        Raises:
            UnknownIdentifierError: When the model's files are missing or damaged here.
        """
        try:
            return self._ports.model_files.runnable(model)
        except (FileNotFoundError, ValueError) as problem:
            message = f"the files of model {model} are not whole on this computer: {problem}"
            raise UnknownIdentifierError(message) from problem

    def _take_up_last_launch(self) -> None:
        """Take up, once per launch, the runs of this computer that the last launch left.

        A run found Running was cut, so it gets one Interrupted record and keeps its journal for
        a person's retry (UC-33 E10). The Queued runs return to the line in the order of their
        records, and the end of the look starts the first one (D-1022).
        """
        if self._last_launch_taken_up:
            return
        key = self._ports.key()
        person = self._ports.person_of(key)
        # An Interrupted record needs its signatory, so a later look takes the runs up when the
        # record that registers this computer has not reached it yet (D-580).
        if person is None:
            return
        # A run that cannot be taken up yet, such as one whose record a full disk refuses, waits
        # for the next look and keeps no other run and no card from this one (D-833).
        all_taken_up = True
        for run, state in unfinished_runs(self._own.connection, key):
            # This launch already moved such a run on, whatever its row still says.
            if self._held(run) is not None or self._records.are_ahead_of_file(run):
                continue
            take_up = self._interrupt if state is InferenceRunState.RUNNING else self._queue_again
            if not self._on_its_own("A run of the last launch", partial(take_up, run, person)):
                all_taken_up = False
        self._last_launch_taken_up = all_taken_up

    def _interrupt(self, run: InferenceRunId, person: PersonId) -> None:
        latest, body = self._records.latest(run)
        interrupted = body.model_copy(
            update={
                "state": InferenceRunState.INTERRUPTED,
                "stop_reason": StopReason.CRASH_OR_SHUTDOWN,
            }
        )
        self._records.save(self._record("InferenceRun", person, interrupted, superseded=latest))

    def _queue_again(self, run: InferenceRunId, person: PersonId) -> None:
        """Put a Queued run of the last launch back at the end of the line, or end it."""
        task = task_of_run(self._own.connection, run)
        # A person may have cancelled the waiting run in the list just before the cut (UC-50 V1.2).
        if task is not None and self._ports.work.is_cancelled(task):
            self._end_left(run, StopReason.CANCELLED, person)
            return
        latest, body = self._records.latest(run)
        try:
            rebuilt = resumed_run(latest, body, person, self._resume_sources())
        except UnknownIdentifierError:
            # The files were here when the run joined the line, so a removal or a damage took
            # them, and the worker would fail the run in its turn (UC-33 E3).
            self._end_left(run, StopReason.CANNOT_CONTINUE, person)
            return
        self._queued.append(rebuilt)
        self._tasks.show(rebuilt)

    def _continue_retried(self) -> None:
        """Continue each run whose task a person retried in the list (UC-50 V2).

        The list tells no module of a retry, so the look after that call finds the task. A retry
        that a refused write stops keeps its mark in the list, so the next look finds it again.
        """
        # Until the take-up a run that the power cut stopped still reads Running, and its retry
        # would tell the person that the run ended.
        if not self._last_launch_taken_up:
            return
        # A timing's retry is the timings' own, which this line would end as a run not found.
        retried = [task for task in self._tasks.retried() if self._timings.timing_of(task) is None]
        person = self._ports.person_of(self._ports.key()) if retried else None
        if person is None:
            return
        for task in retried:
            self._on_its_own("The retry of a run", partial(self._answer_retry, task, person))

    def _answer_retry(self, task: TaskId, person: PersonId) -> None:
        """Continue the run of a retried task, or end the task as its run stands."""
        run = run_of_task(self._own.connection, task)
        # The retry's record is out while the list has not taken the run's new state yet.
        if run is not None and self._held(run) is not None:
            return
        end = self._retry_or_end(run, person)
        if end is not None:
            self._tasks.end_left(task, run, end)

    def _retry_or_end(self, run: InferenceRunId | None, person: PersonId) -> TaskEnd | None:
        """Continue the run of a retried task, or give the end of the task when it cannot go on."""
        if run is None:
            return failed(RUN_NOT_FOUND)
        try:
            _, body = self._records.latest(run)
        except UnknownIdentifierError:
            return failed(RUN_NOT_RECORDED)
        if body.state is InferenceRunState.FINISHED:
            # A cut came before the list took the run's end, so the task shows it now.
            return finished
        if body.state is not InferenceRunState.INTERRUPTED:
            return failed(RUN_ENDED)
        try:
            self.retry(run, person)
        except UnknownIdentifierError:
            return failed(FILES_UNUSABLE)
        return None

    def _held(self, run: InferenceRunId) -> LineRun | None:
        """Give a run that works or waits in this line, or None when the line does not hold it."""
        working = self._runs.get(str(run))
        waiting = (queued for queued in self._queued if queued.body.id == run)
        return next(waiting, None) if working is None else working

    def standings(self) -> list[LineStanding]:
        """Give the runs that work or wait in this line, those at work first (S7 of D-1061)."""
        working = [run.standing(works=True) for run in self._runs.values() if run.ended is None]
        return working + [run.standing(works=False) for run in self._queued]

    def sequences_done(self, run: InferenceRunId) -> int:
        """Count the sequences that a run of this computer finished (UC-33 main.4, UC-40).

        Args:
            run: A run of this computer.

        Returns:
            The finished sequences: of a run that works or waits, as the worker finished them; of
            any other run, as its journal holds them, and 0 for one without a journal.
        """
        held = self._held(run)
        if held is not None:
            return held.sequences_done
        return self._journalled.sequences_done(
            run, lambda: self._records.latest(run)[1].sent_sequences
        )

    def readable(self, sequences: Sequence[SequenceId]) -> list[SequenceId]:
        """Keep the sequences that have a medium whose copy this computer holds.

        Args:
            sequences: The sequences.

        Returns:
            Those that PACHA can read, in the order given.
        """
        found = {medium.sequence for medium in self._media.of(sequences)}
        return [sequence for sequence in sequences if sequence in found]

    def start(self, order: RunOrder) -> InferenceRunId:
        """Record the run that a person asked for, and send its sheet unless the hardware is held.

        Each model gets the sequences that lack its own usual result (UC-33 E4.1, D-835). The
        sheet lists the media of those sequences for the detector and for each classifier, since a
        classifier reads only the boxes that the detector finds again. A run that sends no medium,
        such as one where only a comparison detector lacks a result, ends at once and covers no
        sequence (UR14 of docs/design/models-and-datasets.md).

        Args:
            order: The run, which names its models, their sequences and what it covers.

        Returns:
            The new run.

        Raises:
            ValueError: When no medium of the models' sequences is on this computer, or a
                classifier serves several fields.
            UnknownIdentifierError: When a model's files are missing or damaged here.
        """
        chosen = order.detector
        sent = [use for use in order.models if not use.detector and use.sequences]
        read = set(chosen.sequences).union(*(use.sequences for use in sent))
        media = self._media.of(read)
        if read and not media:
            problem = "no medium of the run's sequences is on this computer"
            raise ValueError(problem)
        detector = LineDetector.of(self._store.facts(chosen.model))
        uses = tuple(model_use(use, names_boxes=use in sent) for use in order.models)
        return self._launch(
            Launch(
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
                classifiers=line_classifiers(self._store.facts(use.model) for use in sent),
            )
        )

    def cancel(self, run: InferenceRunId, member: PersonId) -> None:
        """End a run Failed with the reason cancelled; it writes no proposals (D-570).

        A run that works stops the worker at its next photo or read frame, and the next run in the
        line starts once the worker's end arrives. A run that waits leaves the line. A run that
        this line does not hold, such as an interrupted one, only gets its end record.

        Args:
            run: The run.
            member: The person who cancels it, who signs the record of its end.

        Raises:
            InferenceRunNotCancellable: When the run ended, although its row does not show it yet.
        """
        held = self._held(run)
        if held is not None and not held.closed:
            self._end_in_line(held, StopReason.CANCELLED, member)
            return
        _, body = self._records.latest(run)
        # A second end would show a finished run Failed and as covering no sequence (D-835).
        if body.state in ENDED_RUN_STATES:
            raise InferenceRunNotCancellable
        self._end_left(run, StopReason.CANCELLED, member)

    def _end_left(self, run: InferenceRunId, reason: StopReason, member: PersonId) -> None:
        """End a run that this line does not hold, with the task that lists it here, if any."""
        latest, body = self._records.latest(run)
        ended = body.model_copy(
            update={
                "state": InferenceRunState.FAILED,
                "ended_at": self._ports.clock.now(),
                "stop_reason": reason,
                "covered_sequences": (),
            }
        )
        self._records.save(self._record("InferenceRun", member, ended, superseded=latest))
        task = task_of_run(self._own.connection, run)
        if task is not None:
            end = stopped if reason is StopReason.CANCELLED else failed(FILES_UNUSABLE)
            self._tasks.end_left(task, run, end)
        self._journals.discard(run)

    def _end_in_line(self, run: LineRun, reason: StopReason, member: PersonId) -> None:
        """End a run that works or waits in this line, once the record of its end is saved."""
        self._records.save(self._closed(run, InferenceRunState.FAILED, reason, (), member))
        self._let_go(run)

    def _let_go(self, run: LineRun) -> None:
        """Take out of the line a run whose end is recorded.

        A working run stops the worker at its next photo or read frame, and the line sends the
        next sheet once the worker's end arrives. A waiting run leaves the line at once.
        """
        if str(run.body.id) in self._runs:
            run.stopping = True
            run.closed = True
            self._ports.worker.stop(run.body.id)
        else:
            self._queued.remove(run)
        self._tasks.end(run, stopped)
        # A retried run keeps the journal of its earlier work while it waits too (UR7).
        self._journals.discard(run.body.id)

    def _restart_regrouped(self) -> list[InferenceRunId]:
        """Start again each run of the line that a removal took sequences from.

        The new run's record lists the new sequences, so ``_start_cards`` starts no second run
        over them (UC-14 V3.2, V8.2; D-833).

        A run with a model that lost its files on this computer goes on as it is, since no run
        could take its place. The new sequences then stay owed, and a later look starts the run
        again or gives them a run of the current detector once the files are back (D-833).
        """
        # Each run asks for its own sequences by index, because a look follows every call of the
        # window while a long run works (D-1114). A run that the line closed, or whose task the
        # list shows cancelled, is ending, so nothing starts it again (UC-50 V1.2).
        regrouped = [
            run
            for run in [*self._runs.values(), *self._queued]
            if lost_a_sequence(self._own.connection, run.body.id)
            and not run.closed
            and not self._tasks.is_cancelled(run)
            and self._holds_files_of(run.detector.model, *(c.model for c in run.classifiers))
        ]
        restarted: list[InferenceRunId] = []
        for run in regrouped:
            new = self._restart(run)
            if new is not None:
                restarted.append(new)
        return restarted

    def _restart(self, run: LineRun) -> InferenceRunId | None:
        """End one run over removed sequences and start the run that continues it.

        The new run keeps the person, models and scope of the old one. It runs over the
        sequences that now hold the old run's media, whatever scope the person chose, since a
        recompute or a run over batches records no card to search. A withdrawn sequence is left
        out (D-302). A run with no media left on this computer fails for that reason, and no run
        continues it.

        A run with the usual settings also leaves out each sequence that holds the usual result
        of its detector and of each classifier (D-835), and each new one whose results another run
        is to give to all of them (``coming_from_other_runs``, ``sent_by``).

        When another detector became the current one since the old run started, the new sequences
        stay owed to it, and the same look starts its run over them too (``launch_over``).
        """
        connection = self._own.connection
        held = sequences_holding(connection, [medium.id for medium in run.media.values()])
        holding = held - removed_sequences(connection) - withdrawn_sequences(connection)
        media = self._media.of(holding)
        if not media:
            self._end_in_line(run, StopReason.MEDIA_MISSING_OR_CHANGED, run.author)
            return None
        if run.body.uses_usual_settings:
            detector = run.detector.model
            classifiers = frozenset(found.model for found in run.classifiers)
            sent = run.body.sent_sequences
            coming = coming_from_other_runs(connection, detector, classifiers, sent)
            line = [*self._runs.values(), *self._queued]
            coming |= sent_by(line, detector, classifiers).difference(sent)
            served = {medium.sequence for medium in media}
            for model in (detector, *classifiers):
                served &= self._store.usual_results_among(model, detector, served)
            served |= coming
            media = [medium for medium in media if medium.sequence not in served]
        if not media:
            self._end_in_line(run, StopReason.CONTINUED_BY_NEW_RUN, run.author)
            return None
        choices = self._store.job_choices()
        current = {choice.current for choice in choices if choice.current is not None}
        return self._launch(launch_over(run, media, current), continues=run)

    def retry(self, run: InferenceRunId, member: PersonId) -> None:
        """Continue an Interrupted run with the media that its journal lacks (QA-4, D-577).

        The run takes the boxes of the media it finished back from its journal, and the worker
        scores only the other media, so a medium that an import added since the cut is scored
        and a finished one never twice. A run that finds another run holding the hardware waits
        Queued behind it (D-255). A second press of «Reintentar» changes nothing once the run's
        latest record says that it goes on or ended, whatever its row still shows (D-833).

        Args:
            run: The Interrupted run.
            member: The person who retries it, who signs the record of its new start.

        Raises:
            UnknownIdentifierError: When a model was removed, or its files are missing or
                damaged on this computer. The run then stays Interrupted for a later retry.
        """
        latest, stored = self._records.latest(run)
        if stored.state is not InferenceRunState.INTERRUPTED:
            return
        now = self._ports.clock.now()
        waits = self._is_held()
        continued = resumed_run(latest, stored, member, self._resume_sources())
        continued.body = stored.model_copy(
            update={
                "state": InferenceRunState.QUEUED if waits else InferenceRunState.RUNNING,
                "started_at": None if waits else now,
                "ended_at": None,
                "stop_reason": None,
                "covered_sequences": (),
                "media_not_read": continued.unread,
            }
        )
        record = self._record("InferenceRun", member, continued.body, superseded=latest)
        # Read before the record goes out, as _send asks of its callers (UC-33 E8).
        stride = self._ports.frame_stride()
        # The record goes out before the list resumes the task, because the resume takes away the
        # mark of the person's retry. A refused save thus leaves the mark for the next look.
        self._records.save(record)
        continued.latest = RecordId(record.identifier)
        self._join(continued, stride)

    def _resume_sources(self) -> ResumeSources:
        return ResumeSources(
            store=self._store,
            fields=self._ports.fields,
            runnable=self._runnable,
            media=self._media,
            journals=self._journals,
            tasks=self._tasks,
        )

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
                run.ended = message
                self._go_on()
            elif run.closed:
                continue
            elif isinstance(message, Detected | MediumUnread):
                self._take_result(run, message)

    def _launch(self, launch: Launch, continues: LineRun | None = None) -> InferenceRunId:
        """Record a new run, then send its sheet or let it wait for its turn.

        Args:
            launch: What the run needs.
            continues: The run of this line that the new one takes the place of, or None.

        Returns:
            The new run.
        """
        if not launch.media:
            return self._end_unrun(launch)
        now = self._ports.clock.now()
        # Every model loads and the stride is read before the record goes out, so a missing or a
        # locked file leaves no run behind.
        model = self._runnable(launch.detector.model)
        boxes = sheet_classifiers(
            self._ports.fields,
            launch.detector,
            model.categories,
            launch.classifiers,
            self._runnable,
        )
        stride = self._ports.frame_stride()
        run = InferenceRunId(uuid.uuid4())
        launch = with_read_again(launch, self._store)
        # A long run waits while another one holds the hardware, and its sheet goes out when that
        # run ends (UC-33 E8, D-394, D-1079). A recompute is a quick request: the worker takes it
        # ahead of a long run, which keeps its place, so it never waits (S7 of D-1061).
        waits = not launch.recompute and self._is_held()
        body = launch.first_body(
            run,
            state=InferenceRunState.QUEUED if waits else InferenceRunState.RUNNING,
            started_at=None if waits else now,
        )
        record = self._record("InferenceRun", launch.author, body)
        if continues is None:
            self._records.save(record)
        else:
            # One act writes both records, so a refused save leaves the old run at its work and
            # never ends it with no run in its place (UC-14 V3.2, D-833).
            reason = StopReason.CONTINUED_BY_NEW_RUN
            self._records.save(
                self._closed(continues, InferenceRunState.FAILED, reason, ()), record
            )
        self._join(
            LineRun(
                latest=RecordId(record.identifier),
                body=body,
                detector=launch.detector,
                categories=model.categories,
                author=launch.author,
                sheet=sheet_of(
                    JobKind.RECOMPUTE if launch.recompute else JobKind.INFERENCE,
                    body,
                    launch.detector,
                    model,
                    [medium.path for medium in launch.media],
                    boxes,
                ),
                media={medium.path: medium for medium in launch.media},
                classifiers=launch.classifiers,
            ),
            stride,
        )
        if continues is not None:
            self._let_go(continues)
        return run

    def _join(self, run: LineRun, stride: int | None) -> None:
        """Let a run whose record is out wait for its turn, or send its sheet at once."""
        if run.body.state is InferenceRunState.QUEUED:
            self._queued.append(run)
            self._tasks.show(run)
        else:
            self._send(run, stride)

    def _end_unrun(self, launch: Launch) -> InferenceRunId:
        """Record a run that has no medium for the worker as Finished at once, covering nothing.

        An order gives at least one model a sequence, so here only a comparison detector lacks a
        result, and the worker never runs it (UR14 of docs/design/models-and-datasets.md). The run
        holds neither the hardware nor a task, and it covers no sequence, so no model gains a
        usual result from it (UR12, D-835).
        """
        run = InferenceRunId(uuid.uuid4())
        now = self._ports.clock.now()
        body = launch.first_body(
            run, state=InferenceRunState.FINISHED, started_at=now, ended_at=now
        )
        self._records.save(self._record("InferenceRun", launch.author, body))
        return run

    def _is_held(self) -> bool:
        """Tell whether a new long run waits, for the run at work or for its turn in the line."""
        return self._is_working() or bool(self._queued)

    def _is_working(self) -> bool:
        return any(run.ended is None for run in self._runs.values())

    def _send(self, run: LineRun, stride: int | None) -> None:
        """Send the sheet of a run that its record already shows Running.

        A worker whose program cannot start gives no end, so the run ends here at once with its
        reason, and the runs behind it wait for no one (UC-33 E3).

        Args:
            run: The run.
            stride: The organisation's stride in frames, or None while none is set. The caller
                reads it before it saves the run's record. A read that failed here would leave a
                run Running without a sheet, which holds the line until PACHA starts again
                (UC-33 E8).
        """
        self._runs[str(run.body.id)] = run
        self._tasks.show(run)
        # A run that waited, or that a retry continues, reads its clips at the stride that holds
        # when its sheet goes out, not when the run was first recorded (D-1114).
        sheet = run.sheet.with_frame_stride(stride)
        try:
            self._ports.worker.submit(sheet)
        except OSError as problem:
            _LOG.warning("The models worker did not start: %s", type(problem).__name__)
            run.ended = Ended(
                subject=run.sheet.subject, outcome=JobOutcome.FAILED, reason=WORKER_NOT_STARTED
            )
            self._on_its_own("The end of a run", partial(self._record_end, run))

    def _go_on(self) -> None:
        """Record each end that the worker gave, then send the next run, whatever failed before.

        The worker is free once it gave a run's end. An end that cannot be saved yet, such as on
        a full disk, therefore keeps no other run waiting, and the next look records it. The same
        look repeats what the list of background work refused.
        """
        for run in list(self._runs.values()):
            self._on_its_own("The end of a run", partial(self._record_end, run))
        self._tasks.repeat_refused()
        self._send_next()

    @staticmethod
    def _on_its_own(what: str, step: Callable[[], None]) -> bool:
        """Run a step for one run, so its failure keeps no other run from its own step.

        Args:
            what: What the step does, as the log names it.
            step: The step, which the next look takes again after a failure.

        Returns:
            Whether the step was taken.
        """
        try:
            step()
        # pylint: disable-next=broad-exception-caught  # The next look takes any failed step again.
        except Exception as failure:  # noqa: BLE001  # The next look takes any failed step again.
            _LOG.warning("%s waits for a later look: %s", what, type(failure).__name__)
            return False
        return True

    def _record_end(self, run: LineRun) -> None:
        """Take a run out of the line once the worker ended it and its records say so."""
        if run.ended is None:
            return
        # A cancelled run wrote its end when the person cancelled it (D-570).
        if not run.closed:
            self._end(run, run.ended)
        del self._runs[str(run.body.id)]
        # Only now, because a run whose end was never saved needs its journal after a restart.
        self._journals.discard(run.body.id)

    def _send_next(self) -> None:
        """Send the sheet of the run that waited longest, once no run holds the hardware.

        Long runs keep their order of arrival in the queue of heavy tasks (S7 of D-1061). A run
        leaves the queue only once its record is saved, so a refused save loses no run.
        """
        while self._queued and not self._is_working():
            run = self._queued[0]
            # A person may cancel a waiting run in the list. Its run then ends at once, before
            # the worker sees its sheet, and keeps no unit (UC-50 V1.2, D-570).
            if self._tasks.is_cancelled(run):
                self._end_in_line(run, StopReason.CANCELLED, run.author)
                continue
            running = run.body.model_copy(
                update={"state": InferenceRunState.RUNNING, "started_at": self._ports.clock.now()}
            )
            record = self._record("InferenceRun", run.author, running, superseded=run.latest)
            # A refused read leaves the run Queued for a later look (UC-33 E8).
            stride = self._ports.frame_stride()
            self._records.save(record)
            self._queued.popleft()
            # The run's end record copies this body, so the report keeps when it started (UC-40).
            run.body = running
            run.latest = RecordId(record.identifier)
            self._send(run, stride)

    def _take_result(self, run: LineRun, result: Detected | MediumUnread) -> None:
        run.take_in(result)
        # The run keeps the result first, since a full disk may refuse the journal's line, and a
        # retry after a cut then only scores that medium again (QA-4).
        self._journals.append(run.body.id, result)
        # A person may cancel the task in the list, which the line learns with the next result. The
        # worker then stops at its next photo or read frame, and the run writes no proposal (UC-50
        # E2, D-570).
        if not run.report() and not run.stopping:
            run.stopping = True
            self._ports.worker.stop(run.body.id)

    def _end(self, run: LineRun, ended: Ended) -> None:
        now = self._ports.clock.now()
        if ended.outcome is JobOutcome.FINISHED and not run.stopping:
            proposals = [
                self._record("Proposal", run.author, body)
                for body in recorded_proposals(self._ports.fields, run, now)
            ]
            covered = tuple(sorted(run.read, key=str))
            closing = self._closed(run, InferenceRunState.FINISHED, None, covered)
            self._records.save(*proposals, closing)
            self._tasks.end(run, finished)
            return
        # The record keeps the enumeration's value, which the queries of UC-33 and UC-40 read
        # back. A job that fails after its start cannot continue (UC-33 E3), and the list keeps
        # the worker's own words, where a person reads why (C8 of D-1066).
        reason = StopReason.CANCELLED if run.stopping else StopReason.CANNOT_CONTINUE
        self._records.save(self._closed(run, InferenceRunState.FAILED, reason, ()))
        end = stopped if run.stopping else failed(ended.reason or str(ended.outcome))
        self._tasks.end(run, end)

    def _closed(
        self,
        run: LineRun,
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
            superseded=run.latest,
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
            key=self._ports.key(),
            body=_json_body(body),
            superseded_record=superseded,
        )


def _json_body(body: FrozenModel) -> dict[str, JsonValue]:
    """Give a body's JSON form, which a record carries and a reading model reads back."""
    written: dict[str, JsonValue] = json.loads(body.model_dump_json())
    return written
