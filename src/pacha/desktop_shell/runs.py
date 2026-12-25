"""The shell's reactions that list the heavy runs of Models and datasets as background work.

Models and datasets writes a record each time a training run, an evaluation or an inference run
starts, changes state or is withdrawn (D-265). The shell lists each run of this computer as one
task, which joins the queue of heavy tasks and shows its progress and time left (D-1059, QA-9).
UC-50 lists only the work of this computer, so a run that another computer runs lists nothing.

The shell keeps every record of a run in ``run_record`` and derives the run's task from them: the
latest record by its time gives the state, and the first gives the person who started the run. A
record lists its run as soon as it joins the outbox, within the second that QA-9 allows. A record
that arrives and does not count leaves the table, and the task follows the records that remain
(D-370). A replay or a second handing therefore leaves the same task (C52 of D-1079).

A run that needs PyTorch, on a computer without the training pack, also lists the pack's download
as a task that the shell starts itself, so no replay clears it (S5 of D-1061, D-1096).
"""

import datetime as dt
import itertools
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import Field

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import CANCELLED_RUN_REASON, ENDED, KeptUnits, TaskSource
from pacha.desktop_shell.notice_board import Reading, read_body
from pacha.desktop_shell.ports import TrainingPackSource
from pacha.shared_kernel.bus import RecordHandler
from pacha.shared_kernel.enumerations import (
    EvaluationState,
    InferenceRunState,
    TaskKind,
    TaskState,
    TrainingRunState,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.services import KeyMemory
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.work import HardwareUse

# Every computer names a run's task alike from the run, so each record of one run, a replay and
# Models and datasets find the same task (D-1091).
_RUN_TASKS: Final = uuid.UUID("2c7e9b14-5f3a-4d86-b1e0-8a4c6d2f9e73")

# This computer downloads the training pack once, so one task lists the download, and a later
# run that needs the pack after a failed download starts that task again (D-1096).
PACK_DOWNLOAD: Final = TaskId(uuid.uuid5(_RUN_TASKS, "training pack"))

# A retried run queues behind the runs that wait, so its place starts from the retry (D-1022).
_RESTARTED_FROM: Final = frozenset(
    {TaskState.INTERRUPTED, TaskState.FAILED, TaskState.CANCELLED, TaskState.FINISHED}
)
_STARTED: Final = frozenset({TaskState.QUEUED, TaskState.RUNNING})

# Evaluations and inference runs name the same state when an HPC runs them.
_OUT_ON_AN_HPC: Final = EvaluationState.OUT_ON_AN_HPC.value


def task_of_run(run: uuid.UUID) -> TaskId:
    """Name the task that lists a run of Models and datasets.

    Models and datasets reports the epochs or photos of its run through
    ``BackgroundWork.resume(task_of_run(run))``, so the list shows the run's progress (QA-9).

    Args:
        run: The identifier of a training run, an evaluation or an inference run.

    Returns:
        The same task for the same run on every computer.
    """
    return TaskId(uuid.uuid5(_RUN_TASKS, str(run)))


class RunBody(Reading):
    """The keys of a run's record that its task needs.

    Attributes:
        run: The run's identifier, the same on every record of one run.
        state: The run's state, a value of the record type's enumeration of states.
        stop_reason: Why the run stopped, such as «cancelada», or None.
        units_total: The units the run does, such as the epochs of a training run, or None.
        on_hpc: True when an HPC runs it, so it holds no hardware of this computer (D-477).
        quick: True for a quick request, such as the proposals of one sequence, which runs ahead
            of the long runs (S7 of D-1061).
        trains: True for an evaluation that trains, which needs the training pack (D-1096).
    """

    run: uuid.UUID
    state: str
    stop_reason: str | None = None
    units_total: int | None = Field(default=None, ge=0)
    on_hpc: bool = False
    quick: bool = False
    trains: bool = False

    def runs_on_an_hpc(self) -> bool:
        """Tell whether an HPC runs the run, so it uses neither the hardware nor the pack here.

        An HPC builds its own worker from the job kit, so only a run on this computer needs the
        training pack here (S3 and S5 of D-1061, D-1096). The listing and the pack's need ask
        this one method, so the two never disagree on where a run runs.

        Returns:
            True when the record says ``on_hpc``, or names the state «Out on an HPC», which an
            evaluation and an inference run share (record_hpc_evaluation Q5).
        """
        return self.on_hpc or self.state == _OUT_ON_AN_HPC


class RemovalBody(Reading):
    """The key of a withdrawal, which removes a run that never started (D-228).

    Attributes:
        run: The withdrawn run.
    """

    run: uuid.UUID


class PackNeed(StrEnum):
    """Which runs of a record type need the training pack, which brings PyTorch (D-1045)."""

    ALWAYS = "Always"
    WHEN_IT_TRAINS = "WhenItTrains"
    NEVER = "Never"


@dataclass(frozen=True, slots=True)
class RunType:
    """How the shell lists the runs of one record type of Models and datasets.

    Attributes:
        kind: The kind of task that lists the run.
        states: The task state of each run state; a state missing here lists nothing, such as
            a training run that is only Configured.
        pack: Which runs of the type need the training pack.
    """

    kind: TaskKind
    states: Mapping[str, TaskState]
    pack: PackNeed

    def task_state(self, body: RunBody) -> TaskState | None:
        """Give the task state that a run's record shows.

        Args:
            body: The record's keys.

        Returns:
            The state, or None when the record lists nothing.
        """
        state = self.states.get(body.state)
        # Models and datasets ends a cancelled run Failed with the domain's stop reason (Q2 of
        # cancel_training_run, cancel_evaluation and cancel_inference_run). An evaluation or an
        # inference run that a person cancelled is discarded whole, so it shows Cancelled, while
        # a cancelled training run keeps its checkpoint and shows Failed (UC-50 V1.2; D-816, D-828).
        cancelled = state is TaskState.FAILED and body.stop_reason == CANCELLED_RUN_REASON
        if cancelled and self.kind is not TaskKind.TRAINING:
            return TaskState.CANCELLED
        return state

    def needs_pack(self, body: RunBody) -> bool:
        """Tell whether a run that starts or waits needs the training pack.

        Args:
            body: The record's keys.

        Returns:
            True for a training run, or an evaluation that trains, that runs or waits on this
            computer.
        """
        if body.runs_on_an_hpc() or self.task_state(body) not in _STARTED:
            return False
        return self.pack is PackNeed.ALWAYS or (
            self.pack is PackNeed.WHEN_IT_TRAINS and body.trains
        )


_COMMON: Final = {
    "Queued": TaskState.QUEUED,
    "Running": TaskState.RUNNING,
    "Interrupted": TaskState.INTERRUPTED,
    "Finished": TaskState.FINISHED,
    "Failed": TaskState.FAILED,
}

# The map from record type to how its runs are listed. A run out on an HPC shows Running, since
# it works, and holds no hardware here; an inference run that waits for room shows Queued. A new
# kind of run is one line here (C13 of D-1066).
RUN_TYPES: Final[Mapping[str, RunType]] = MappingProxyType(
    {
        "TrainingRun": RunType(
            TaskKind.TRAINING,
            {TrainingRunState(name).value: state for name, state in _COMMON.items()},
            PackNeed.ALWAYS,
        ),
        "Evaluation": RunType(
            TaskKind.EVALUATION,
            {
                **{EvaluationState(name).value: state for name, state in _COMMON.items()},
                EvaluationState.OUT_ON_AN_HPC.value: TaskState.RUNNING,
            },
            PackNeed.WHEN_IT_TRAINS,
        ),
        "InferenceRun": RunType(
            TaskKind.INFERENCE,
            {
                **{InferenceRunState(name).value: state for name, state in _COMMON.items()},
                InferenceRunState.OUT_ON_AN_HPC.value: TaskState.RUNNING,
                InferenceRunState.WAITING_FOR_ROOM.value: TaskState.QUEUED,
            },
            PackNeed.NEVER,
        ),
    }
)

# A withdrawal removes a training run from the queue before it starts (withdraw_training_run).
REMOVALS: Final[Mapping[str, TaskKind]] = MappingProxyType(
    {"TrainingRunRemoval": TaskKind.TRAINING}
)


@dataclass(frozen=True, slots=True)
class RunParts:
    """What the run reactions need beyond the shell's file.

    Attributes:
        this_computer: Remembers the keys of this computer, as the outbox does; None lists no run.
        training_pack: Where the training pack comes from; None lists no download.
    """

    this_computer: KeyMemory | None = None
    training_pack: TrainingPackSource | None = None

    def made_here(self, record: Record) -> bool:
        """Tell whether this computer made a record, by the key that the record names (D-580).

        The secure store may be silent, and after a restore it holds a new key alone (UC-10
        E12.3). The memory of the outbox needs no secure store and keeps the earlier keys too, so
        a replay at such a start still lists this computer's runs (C52 of D-1079, D-885).

        Args:
            record: A record of a run.

        Returns:
            True for a record made under a key of this computer.
        """
        return self.this_computer is not None and self.this_computer.remembers_key(record.key)


@dataclass(frozen=True, slots=True)
class _RunRow:  # pylint: disable=too-many-instance-attributes  # One per column of run_record.
    """One row of ``run_record``, in the order the task reads it."""

    record: str
    kind: TaskKind
    author: PersonId
    made_at: dt.datetime
    state: TaskState | None
    hardware: HardwareUse
    units_total: int | None
    failure: str | None
    here: bool


_ROWS: Final = (
    "SELECT record, kind, author, made_at, state, hardware, units_total, failure, here"
    " FROM run_record WHERE task = ? ORDER BY made_at, record"
)


def _rows_of(connection: sqlite3.Connection, task: TaskId) -> list[_RunRow]:
    return [
        _RunRow(
            str(row[0]),
            TaskKind(str(row[1])),
            PersonId(uuid.UUID(str(row[2]))),
            dt.datetime.fromisoformat(str(row[3])),
            None if row[4] is None else TaskState(str(row[4])),
            HardwareUse(str(row[5])),
            None if row[6] is None else int(str(row[6])),
            None if row[7] is None else str(row[7]),
            bool(row[8]),
        )
        for row in connection.execute(_ROWS, (str(task),))
    ]


def _keep_row(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column the caller sets.
    connection: sqlite3.Connection,
    record: Record,
    task: TaskId,
    kind: TaskKind,
    *,
    state: TaskState | None,
    hardware: HardwareUse,
    units_total: int | None,
    failure: str | None,
    here: bool,
) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO run_record (record, run, task, kind, author, made_at, state,"
        " hardware, units_total, failure, here) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(record.identifier),
            str(record.body.get("run")),
            str(task),
            kind.value,
            str(record.author),
            to_column(record.time),
            to_column(state),
            hardware.value,
            units_total,
            failure,
            int(here),
        ),
    )


def _forget_row(connection: sqlite3.Connection, record: Record) -> TaskId | None:
    found = connection.execute(
        "SELECT task FROM run_record WHERE record = ?", (str(record.identifier),)
    ).fetchone()
    if found is None:
        return None
    connection.execute("DELETE FROM run_record WHERE record = ?", (str(record.identifier),))
    return TaskId(uuid.UUID(str(found[0])))


def _follow(connection: sqlite3.Connection, task: TaskId) -> None:
    """Make the task show what the run's records that remain say.

    The task leaves the list when no record of it was made here, when the last record withdraws
    the run, or when no record remains. Its progress row stays while the task stays, so the
    epochs that Models and datasets reported survive a replay of the records.
    """
    rows = _rows_of(connection, task)
    last = rows[-1] if rows else None
    if last is None or last.state is None or not any(row.here for row in rows):
        connection.execute(
            "DELETE FROM background_task WHERE id = ? AND listed_by = ?",
            (str(task), TaskSource.RECORD.value),
        )
        connection.execute("DELETE FROM progress_record WHERE id = ?", (str(task),))
        return
    started_at = rows[0].made_at
    for earlier, later in itertools.pairwise(rows):
        if earlier.state in _RESTARTED_FROM and later.state in _STARTED:
            started_at = later.made_at
    units_total = next(
        (row.units_total for row in reversed(rows) if row.units_total is not None), None
    )
    connection.execute(
        "INSERT INTO background_task (id, kind, state, kept, restart_reason, person, hardware,"
        " listed_by, started_at, changed_at, result, failure)"
        " VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL, ?)"
        " ON CONFLICT (id) DO UPDATE SET kind = excluded.kind, state = excluded.state,"
        " person = excluded.person, hardware = excluded.hardware,"
        " listed_by = excluded.listed_by, started_at = excluded.started_at,"
        " changed_at = excluded.changed_at, failure = excluded.failure",
        (
            str(task),
            rows[0].kind.value,
            last.state.value,
            store.kept_column(KeptUnits(0)),
            str(rows[0].author),
            last.hardware.value,
            TaskSource.RECORD.value,
            to_column(started_at),
            to_column(last.made_at),
            last.failure,
        ),
    )
    connection.execute(
        "INSERT OR IGNORE INTO progress_record (id, units_done, units_total, elapsed, reported_at)"
        " VALUES (?, 0, ?, 0, ?)",
        (str(task), units_total, to_column(last.made_at)),
    )
    # A record is the run's report, so its time moves the last report forward and never back,
    # since a replay hands older records after a report of Models and datasets (D-371).
    connection.execute(
        "UPDATE progress_record SET units_total = coalesce(max(?, units_done), units_total),"
        " reported_at = max(reported_at, ?) WHERE id = ?",
        (units_total, to_column(last.made_at), str(task)),
    )


def _counts_or_waits(record: Record) -> bool:
    # A record lists its run while it waits, so the run shows at once (QA-9). Only a record that
    # arrived not counted, or that PACHA took back before it left, lists none (D-370, UC-01 E6).
    return record.verdict is not Verdict.NOT_COUNTED


class RunListing:
    """Lists each run of one record type in the list of background work and its queue.

    For example, Models and datasets records training run 19 Running on a workstation with 40
    epochs. The workstation lists a Training task that holds the hardware, so a second run asked
    there waits Queued behind it (UC-29 E2; D-826).
    """

    def __init__(self, own: OwnFile, parts: RunParts, run_type: RunType) -> None:
        """Write the runs into the shell's file.

        Args:
            own: The shell's own file, open for writing inside the subscriber's transaction.
            parts: The keys of this computer, which tell its own runs apart.
            run_type: How the record type's runs are listed.
        """
        self._own = own
        self._parts = parts
        self._type = run_type

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record of the run and show the run's task as its records say.

        Args:
            record: A record of a run.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The verdict alone tells whether the record lists its run.
        connection = self._own.connection
        if not _counts_or_waits(record):
            forgotten = _forget_row(connection, record)
            if forgotten is not None:
                _follow(connection, forgotten)
            return
        body = read_body(RunBody, record)
        state = None if body is None else self._type.task_state(body)
        if body is None or state is None:
            return
        hardware = HardwareUse.LONG_RUN
        if body.quick:
            hardware = HardwareUse.QUICK_REQUEST
        if body.runs_on_an_hpc():
            hardware = HardwareUse.NONE
        task = task_of_run(body.run)
        failure = body.stop_reason if state in {TaskState.FAILED, TaskState.INTERRUPTED} else None
        _keep_row(
            connection,
            record,
            task,
            self._type.kind,
            state=state,
            hardware=hardware,
            units_total=body.units_total,
            failure=failure,
            here=self._parts.made_here(record),
        )
        _follow(connection, task)


class RunRemoval:
    """Removes a withdrawn run from the queue of heavy tasks (withdraw_training_run).

    The withdrawal is the run's last record, so the task leaves the list, and a withdrawal that
    arrives and does not count gives the run back its task (D-370).
    """

    def __init__(self, own: OwnFile, parts: RunParts, kind: TaskKind) -> None:
        """Write the withdrawals into the shell's file.

        Args:
            own: The shell's own file, open for writing inside the subscriber's transaction.
            parts: The keys of this computer, which tell its own records apart.
            kind: The kind of task that lists the withdrawn runs.
        """
        self._own = own
        self._parts = parts
        self._kind = kind

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the withdrawal and take the run's task off the list.

        Args:
            record: A withdrawal of a run.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The verdict alone tells whether the record lists its run.
        connection = self._own.connection
        if not _counts_or_waits(record):
            forgotten = _forget_row(connection, record)
            if forgotten is not None:
                _follow(connection, forgotten)
            return
        body = read_body(RemovalBody, record)
        if body is None:
            return
        task = task_of_run(body.run)
        _keep_row(
            connection,
            record,
            task,
            self._kind,
            state=None,
            hardware=HardwareUse.NONE,
            units_total=None,
            failure=None,
            here=self._parts.made_here(record),
        )
        _follow(connection, task)


class TrainingPackNeed:
    """Lists the download of the training pack when a run of this computer needs it (D-1096).

    For example, an ML practitioner queues a training run on a laptop that never trained. The
    run waits Queued, and the list shows the pack's download, whose signature the shell checks
    before the run may start (S5 of D-1061; ``TrainingPackDownload``).
    """

    def __init__(self, own: OwnFile, parts: RunParts, run_type: RunType) -> None:
        """Write the download into the shell's file, and ask the source whether it is needed.

        Args:
            own: The shell's own file, open for writing inside the subscriber's transaction.
            parts: The keys of this computer and the source of the training pack.
            run_type: How the record type's runs need the pack.
        """
        self._own = own
        self._parts = parts
        self._type = run_type

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the download once, or start it again after it ended before this record.

        Args:
            record: A record of a run.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The verdict alone tells whether the record lists its run.
        source = self._parts.training_pack
        if source is None or not self._parts.made_here(record):
            return
        if not _counts_or_waits(record):
            return
        body = read_body(RunBody, record)
        if body is None or not self._type.needs_pack(body) or source.is_installed():
            return
        list_pack_download(self._own.connection, record.author, record.time)


def list_pack_download(connection: sqlite3.Connection, person: PersonId, at: dt.datetime) -> None:
    """List the training pack's download, unless a download runs, waits or ended later.

    A download that ended before ``at`` starts again from its first unit, for the person whose
    run needs it now. A record handed again after the download ended carries an earlier time,
    so a replay never starts the download again (C52 of D-1079).

    Args:
        connection: The shell's own file, inside the subscriber's transaction.
        person: The person whose run needs the pack.
        at: The time of the record that needs it, by PACHA's trusted time (D-371).
    """
    listed = store.find_task(connection, PACK_DOWNLOAD)
    if listed is None:
        store.list_task(
            connection,
            PACK_DOWNLOAD,
            TaskKind.DOWNLOAD,
            person,
            state=TaskState.RUNNING,
            hardware=HardwareUse.NONE,
            source=TaskSource.START,
            at=at,
            units_total=None,
        )
        return
    if listed.state not in ENDED or at <= listed.changed_at:
        return
    store.restart_task(connection, PACK_DOWNLOAD, person, at)


type RunReactionMaker = Callable[[OwnFile, RunParts], RecordHandler]
"""Makes a run reaction over the shell's file and the parts it needs."""


def _listing(run_type: RunType) -> RunReactionMaker:
    return lambda own, parts: RunListing(own, parts, run_type)


def _pack_need(run_type: RunType) -> RunReactionMaker:
    return lambda own, parts: TrainingPackNeed(own, parts, run_type)


def _removal(kind: TaskKind) -> RunReactionMaker:
    return lambda own, parts: RunRemoval(own, parts, kind)


# The map from record type to the makers of its run reactions, which the subscriber hands each
# record after the notice that tells an author her act was refused (pacha.desktop_shell.subscriber).
RUN_REACTIONS: Final[Mapping[str, tuple[RunReactionMaker, ...]]] = MappingProxyType(
    {
        **{
            name: (_listing(run_type), _pack_need(run_type)) for name, run_type in RUN_TYPES.items()
        },
        **{name: (_removal(kind),) for name, kind in REMOVALS.items()},
    }
)
