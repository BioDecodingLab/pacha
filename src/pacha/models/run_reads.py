"""The reads of the inference runs in Models' file, which the queries on them answer from.

The queries only read: the subscriber writes each row from its record (D-1056, D-1057).
"""

import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import TYPE_CHECKING, Final

from pacha.models.report_rules import StoredRun, StoredUse
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
)

if TYPE_CHECKING:
    import sqlite3

# Each statement takes a run's identifier, to read that run alone, and a JSON list of states, to
# read the runs in them; None narrows nothing. The list of active runs stays fast while finished
# runs pile up, since it reads none of their sequences.
_RUNS: Final = """
SELECT id, state, period, stop_reason, uses_usual_settings, uses_brighter_copy, media_not_read,
 batch, deployments, survey, cards, covered_sequences, started_by, recorded_at, record,
 arrived_at
FROM inference_run
WHERE (?1 IS NULL OR id = ?1) AND (?2 IS NULL OR state IN (SELECT value FROM json_each(?2)))
"""
_USES: Final = """
SELECT model_use.inference_run, model_use.model, model.name, model.version, model.jobs,
 detector.id IS NOT NULL, model_use.role, model_use.untested_when_run,
 model_use.detection_threshold, model_use.names_boxes
FROM model_use JOIN model ON model.id = model_use.model
 LEFT JOIN detector ON detector.id = model_use.model
WHERE model_use.inference_run IN (SELECT id FROM inference_run
 WHERE (?1 IS NULL OR id = ?1) AND (?2 IS NULL OR state IN (SELECT value FROM json_each(?2))))
"""
_SENT: Final = """
SELECT inference_run, sequence FROM run_sequence
WHERE inference_run IN (SELECT id FROM inference_run
 WHERE (?1 IS NULL OR id = ?1) AND (?2 IS NULL OR state IN (SELECT value FROM json_each(?2))))
"""


class RunReads:
    """Reads the inference runs of Models' file with their models and sequences."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which these reads only read.

        Args:
            own: The module's own file.
        """
        self._connection: sqlite3.Connection = own.connection

    def every_run(self, states: Collection[InferenceRunState] | None = None) -> list[StoredRun]:
        """Read every inference run, or every run in one of some states.

        Args:
            states: The states of the runs to read, or None for every run.

        Returns:
            The runs, the one with the earlier latest record first.
        """
        chosen = None if states is None else json.dumps([state.value for state in states])
        return sorted(self._read(None, chosen), key=lambda run: run.order)

    def run(self, run: InferenceRunId) -> StoredRun | None:
        """Read one inference run.

        Args:
            run: The run.

        Returns:
            The run, or None when the file holds no such run.
        """
        found = self._read(str(run), None)
        return found[0] if found else None

    def any_local_use_only(self, models: Collection[ModelId]) -> bool:
        """Tell whether a model's licence keeps it on the organisation's computers (D-849).

        Args:
            models: The models of a run's plan.

        Returns:
            True when one of them is for local use only, so no job kit may carry it.
        """
        rows = self._connection.execute("SELECT id FROM model WHERE local_use_only").fetchall()
        return not {str(model) for model in models}.isdisjoint(str(row[0]) for row in rows)

    def _read(self, only: str | None, states: str | None) -> list[StoredRun]:
        wanted = (only, states)
        uses: defaultdict[str, list[StoredUse]] = defaultdict(list)
        for row in self._connection.execute(_USES, wanted):
            uses[str(row[0])].append(
                StoredUse(
                    model=ModelId(uuid.UUID(row[1])),
                    name=str(row[2]),
                    version=str(row[3]),
                    # A model may serve several jobs, and its run names the first of them.
                    job=ObservationFieldId(uuid.UUID(min(json.loads(row[4])))),
                    detector=bool(row[5]),
                    role=ModelUseRole(row[6]),
                    untested_when_run=bool(row[7]),
                    detection_threshold=None if row[8] is None else float(row[8]),
                    names_boxes=bool(row[9]),
                )
            )
        sent: defaultdict[str, set[SequenceId]] = defaultdict(set)
        for run, sequence in self._connection.execute(_SENT, wanted):
            sent[str(run)].add(SequenceId(uuid.UUID(sequence)))
        return [
            _stored_run(row, uses[str(row[0])], sent[str(row[0])])
            for row in self._connection.execute(_RUNS, wanted)
        ]


def _stored_run(row: tuple[object, ...], uses: list[StoredUse], sent: set[SequenceId]) -> StoredRun:
    """Turn a row of inference_run, its uses and its sent sequences into a run."""
    period = None if row[2] is None else json.loads(str(row[2]))
    ended = None if period is None else period["end"]
    return StoredRun(
        id=InferenceRunId(uuid.UUID(str(row[0]))),
        state=InferenceRunState(str(row[1])),
        started_at=None if period is None else dt.datetime.fromisoformat(period["start"]),
        ended_at=None if ended is None else dt.datetime.fromisoformat(ended),
        stop_reason=None if row[3] is None else StopReason(str(row[3])),
        usual=bool(row[4]),
        brighter_copy=bool(row[5]),
        media_not_read=int(str(row[6])),
        batch=None if row[7] is None else BatchId(uuid.UUID(str(row[7]))),
        deployments=frozenset(DeploymentId(uuid.UUID(found)) for found in json.loads(str(row[8]))),
        survey=None if row[9] is None else SurveyId(uuid.UUID(str(row[9]))),
        cards=frozenset(CardId(uuid.UUID(found)) for found in json.loads(str(row[10]))),
        sent=frozenset(sent),
        covered=frozenset(SequenceId(uuid.UUID(found)) for found in json.loads(str(row[11]))),
        started_by=None if row[12] is None else PersonId(uuid.UUID(str(row[12]))),
        recorded_at=dt.datetime.fromisoformat(str(row[13])),
        record=str(row[14]),
        arrived_at=None if row[15] is None else dt.datetime.fromisoformat(str(row[15])),
        uses=tuple(uses),
    )
