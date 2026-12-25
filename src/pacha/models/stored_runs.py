"""Save the records of this computer's inference runs, and read a run back when the line needs it.

The line of this computer's runs lives in memory (pacha.models.classification). A restart, a retry
or a cancel of a run that the line no longer holds therefore reads the run from the rows that its
records left, and finds the task that lists it in ``run_task`` (UC-33 E10; D-1022, D-1059).
``RunRecords`` saves each record and remembers it while the file lacks its row, so no act rests on
an older row. ``holds_this_or_later`` tells which record of a run its row shows, for that memory
and for the subscriber alike.
"""

import datetime as dt
import json
import sqlite3
import uuid
from types import MappingProxyType
from typing import Final

from pacha.models.owed_work import append_act
from pacha.models.ports import Outbox
from pacha.models.run_bodies import InferenceRunBody, ModelUseBody
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    PersonId,
    RecordId,
    SequenceId,
    SurveyId,
    TaskId,
)
from pacha.shared_kernel.records import Record


class RunRecords:
    """Saves the records of this computer's runs, and reads back the latest record of each run.

    A lock on the module's file may refuse the row of a record that the outbox already holds, and
    the row then follows only at the next catch-up of the bus. Until then the report shows the
    run's earlier state and offers acts that no longer fit, such as a second retry of a run that
    already works (UC-33 E10). This class therefore keeps such a record in memory, and the line
    judges each act by it (D-833, D-1056).

    The memory counts only until the file holds that record or a later one. The later record may
    come from another computer, whose cancel reaches the file alone, and a cancelled run must not
    go on here (UC-33 V3, D-570).
    """

    def __init__(self, own: OwnFile, outbox: Outbox) -> None:
        """Start with a file that shows every record.

        Args:
            own: The module's own file.
            outbox: The outbox, which hands records to the bus.
        """
        self._own = own
        self._outbox = outbox
        self._refused: dict[InferenceRunId, tuple[Record, InferenceRunBody]] = {}

    def save(self, *records: Record) -> None:
        """Append the records of one act, which stands although a subscriber fails to take it.

        Args:
            *records: The records of the act, those of runs and of their proposals.
        """
        if append_act(self._outbox, "a run", *records):
            return
        for record in records:
            if record.type == "InferenceRun":
                body = InferenceRunBody.model_validate_json(json.dumps(record.body))
                self._refused[body.id] = (record, body)

    def are_ahead_of_file(self, run: InferenceRunId) -> bool:
        """Tell whether the file may still show a run as it was before its latest record.

        Args:
            run: The run.

        Returns:
            True from the refusal of the run's latest record until the file holds that record or a
            later one.
        """
        return self._missing_in_file(run) is not None

    def latest(self, run: InferenceRunId) -> tuple[RecordId, InferenceRunBody]:
        """Read a run's latest record, whether or not the file shows it yet.

        Args:
            run: The run.

        Returns:
            The identifier of the record, which the run's next record supersedes, and its body.

        Raises:
            UnknownIdentifierError: When no record tells of the run.
        """
        missing = self._missing_in_file(run)
        if missing is None:
            return stored_run(self._own.connection, run)
        record, body = missing
        return RecordId(record.identifier), body

    def _missing_in_file(self, run: InferenceRunId) -> tuple[Record, InferenceRunBody] | None:
        """Give a run's refused record while the file holds neither that record nor a later one."""
        refused = self._refused.get(run)
        if refused is None or holds_this_or_later(self._own.connection, *refused):
            return None
        return refused


def holds_this_or_later(
    connection: sqlite3.Connection, record: Record, body: InferenceRunBody
) -> bool:
    """Tell whether a run's row already holds a record of the run, or a later one.

    The later trusted time decides (D-371). Two records of one run may share a millisecond, such as
    the start and the end of a small run, and the order of their identifiers is then random
    (D-1091), so the later step of the run's life decides before the identifier. A retried run goes
    from Interrupted back to Running or Queued, and its new record is the later by its time (D-815,
    D-856).

    Args:
        connection: The module's own file.
        record: An InferenceRun record.
        body: The body of that record.

    Returns:
        False when the row holds an earlier record, or when the run has no row yet.
    """
    found = connection.execute(
        "SELECT state, recorded_at, record FROM inference_run WHERE id = ?", (str(body.id),)
    ).fetchone()
    if found is None:
        return False
    held = (str(found[1]), _STEP[InferenceRunState(str(found[0]))], str(found[2]))
    offered = (str(to_column(record.time)), _STEP[body.state], str(record.identifier))
    return held >= offered


_STEP: Final = MappingProxyType(
    {
        InferenceRunState.QUEUED: 0,
        InferenceRunState.RUNNING: 1,
        InferenceRunState.WAITING_FOR_ROOM: 1,
        InferenceRunState.OUT_ON_AN_HPC: 1,
        InferenceRunState.INTERRUPTED: 1,
        InferenceRunState.FINISHED: 2,
        InferenceRunState.FAILED: 2,
    }
)
"""The step of a run's life that each state of its records marks, in the order they follow.

A run moves between its working states in both directions, such as from Interrupted back to
Running (D-815, D-856), so those states share one step and their trusted times order them.
"""


def stored_run(
    connection: sqlite3.Connection, run: InferenceRunId
) -> tuple[RecordId, InferenceRunBody]:
    """Read a run's latest record from the module's file.

    Args:
        connection: The module's own file.
        run: The run.

    Returns:
        The identifier of the record, which the run's next record supersedes, and its body.

    Raises:
        UnknownIdentifierError: When no record tells of the run.
    """
    row = connection.execute(
        "SELECT state, period, stop_reason, uses_usual_settings, uses_brighter_copy,"
        " media_not_read, batch, deployments, survey, cards, covered_sequences, started_by,"
        " record FROM inference_run WHERE id = ?",
        (str(run),),
    ).fetchone()
    if row is None:
        # The caller chose the run from the runs listed (P2), so the local API answers 404.
        message = f"no inference run {run}"
        raise UnknownIdentifierError(message)
    uses = connection.execute(
        "SELECT model, role, untested_when_run, detection_threshold, names_boxes, read_again"
        " FROM model_use WHERE inference_run = ? ORDER BY model",
        (str(run),),
    ).fetchall()
    sent = connection.execute(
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
                names_boxes=bool(names_boxes),
                read_again=()
                if read_again is None
                else tuple(SequenceId(uuid.UUID(seq)) for seq in json.loads(str(read_again))),
            )
            for model, role, untested, threshold, names_boxes, read_again in uses
        ),
        batch=None if row[6] is None else BatchId(uuid.UUID(str(row[6]))),
        deployments=tuple(DeploymentId(uuid.UUID(d)) for d in json.loads(str(row[7]))),
        survey=None if row[8] is None else SurveyId(uuid.UUID(str(row[8]))),
        uses_usual_settings=bool(row[3]),
        uses_brighter_copy=bool(row[4]),
    )
    return RecordId(uuid.UUID(str(row[12]))), body


def unfinished_runs(
    connection: sqlite3.Connection, key: ComputerKeyId
) -> list[tuple[InferenceRunId, InferenceRunState]]:
    """List the runs of one computer that its file shows Running or Queued.

    A run belongs to the computer whose key signed its first record, so a run of another computer,
    which may still work there, never appears (D-1022).

    Args:
        connection: The module's own file.
        key: The computer's key.

    Returns:
        Each run and its state, in the order of the runs' records (D-1091).
    """
    rows = connection.execute(
        "SELECT id, state FROM inference_run WHERE first_key = ? AND state IN (?, ?)"
        " ORDER BY recorded_at, record",
        (str(key), InferenceRunState.RUNNING.value, InferenceRunState.QUEUED.value),
    )
    return [(InferenceRunId(uuid.UUID(str(run))), InferenceRunState(state)) for run, state in rows]


def task_of_run(connection: sqlite3.Connection, run: InferenceRunId) -> TaskId | None:
    """Give the task that lists a run on this computer (D-1059).

    Args:
        connection: The module's own file.
        run: The run.

    Returns:
        The task, or None for a run of another computer, or once an update that changed the
        module's tables replaced its file, since no record carries the task (S2 of D-1061).
    """
    found = connection.execute("SELECT task FROM run_task WHERE run = ?", (str(run),)).fetchone()
    return None if found is None else TaskId(uuid.UUID(str(found[0])))


def run_of_task(connection: sqlite3.Connection, task: TaskId) -> InferenceRunId | None:
    """Give the run that a task of the list of background work lists.

    Args:
        connection: The module's own file.
        task: The task.

    Returns:
        The run, or None when no row of ``run_task`` names the task (S2 of D-1061).
    """
    found = connection.execute("SELECT run FROM run_task WHERE task = ?", (str(task),)).fetchone()
    return None if found is None else InferenceRunId(uuid.UUID(str(found[0])))
