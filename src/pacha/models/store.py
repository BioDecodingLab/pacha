"""The reads of the service of Models and datasets over the module's own file.

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
These reads are the store role models[ModelId] of the internal sequence diagrams. A model counts
as removed once its removal's record arrived and counts (D-228, D-370).
"""

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.models.records import ModelBody
from pacha.models.runs import JobChoice
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelKind,
    ModelState,
    ModelUseKind,
    RunKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    RecordId,
    SequenceId,
)

if TYPE_CHECKING:
    import sqlite3

# A model leaves every list once its removal counts (UC-28 V1.2), so each read below keeps only
# the models that no counted removal names. A run that is Finished or Failed no longer needs the
# weights; every other state does, Configured included, since a configured run starts from its
# base later (UC-27 E2).

# The work that keeps a model from being deleted whole, one kind per branch (UC-28 E9, UC-29
# V2.1). A finished run or evaluation counts too, since every record of work done is kept (D-216).
# A training run keeps the model it takes as its base, in any state, so the chain of bases stays
# whole (D-888). The model that a run made is no use of it: UC-29 V2.1 deletes the model of a
# Finished run, and the run stays Finished.
_USES: Final = """
SELECT 'Evaluation' FROM evaluation
 WHERE model = :m OR model_in_use = :m OR detector_in_use = :m
UNION ALL SELECT 'Run' FROM model_use WHERE model = :m
UNION ALL SELECT 'Acceptance' FROM model_decision JOIN acceptance USING (id) WHERE model = :m
UNION ALL SELECT 'CurrentModelOfJob' FROM job_setting WHERE current_model = :m
UNION ALL SELECT 'DetectorOfClassifier' FROM classifier JOIN model USING (id)
 WHERE reads_detector = :m
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
UNION ALL SELECT 'BaseOfConfiguredRun' FROM training_run WHERE base_model = :m
"""

# The runs that still need a model's weights (UC-27 E2).
_BLOCKING: Final = """
SELECT 'InferenceRun' FROM model_use
 JOIN inference_run ON inference_run.id = model_use.inference_run
 WHERE model_use.model = :m AND inference_run.state NOT IN ('Finished', 'Failed')
UNION ALL SELECT 'Evaluation' FROM evaluation
 WHERE (model = :m OR model_in_use = :m OR detector_in_use = :m)
 AND state NOT IN ('Finished', 'Failed')
UNION ALL SELECT
 CASE state WHEN 'Configured' THEN 'ConfiguredTrainingRun' ELSE 'TrainingRun' END
 FROM training_run WHERE (model = :m OR base_model = :m) AND state NOT IN ('Finished', 'Failed')
"""

# The species models in use that read a detector's boxes (UC-27 E6).
_READERS: Final = """
SELECT model.id FROM classifier JOIN model USING (id)
 WHERE reads_detector = :m AND state IN ('Current', 'Accepted')
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""

_MODEL: Final = """
SELECT model.id, model.state, model.weights_retired, detector.id IS NOT NULL
FROM model LEFT JOIN detector USING (id) WHERE model.id = ?
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""

_SAME_NAME: Final = """
SELECT id FROM model WHERE name = ? AND version = ? AND model_size = ?
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""


# The sequences that a model holds the usual result of: the ones that a Finished run with the
# organisation's settings covered while the worker ran that model (D-835). A recompute never
# counts, and a run that failed or was cancelled covers nothing (D-570). The worker runs one
# detector for each run, the one that pacha.models.runs.run_detector picks: a current or named
# detector with the lowest identifier. A species model, a comparison model and a second detector
# of the same run only appear in its model_use rows, and they hold no result of that run (UR4 of
# docs/design/models-and-datasets.md).
_USUAL: Final = """
SELECT DISTINCT covered.value FROM inference_run
 JOIN model_use ON model_use.inference_run = inference_run.id AND model_use.model = ?
 JOIN detector ON detector.id = model_use.model,
 json_each(inference_run.covered_sequences) AS covered
 WHERE inference_run.state = 'Finished' AND inference_run.uses_usual_settings = 1
 AND model_use.role IN ('current', 'named')
 AND NOT EXISTS (
  SELECT 1 FROM model_use AS other JOIN detector AS rival ON rival.id = other.model
   WHERE other.inference_run = model_use.inference_run AND other.role IN ('current', 'named')
   AND other.model < model_use.model)
"""

# One model that exists and that no counted removal names, whichever its role in a run: a job's
# current model, its comparison model, a named model, or a model that a stored run used. It gives
# the columns that a run keeps of the model.
_FACTS: Final = """
SELECT model.id, model.state, model.weights_retired, model.untested, model.jobs,
 model.mapped_value, detector.id IS NOT NULL, detector.detection_threshold
FROM model LEFT JOIN detector USING (id) WHERE model.id = ?
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""


@dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a run reads.
class ModelFacts:
    """What the runs of UC-33 and UC-02 read of one model's row.

    Attributes:
        id: The model.
        state: Its state (D-851).
        weights_retired: Whether its weights are retired (D-853).
        untested: Whether it is still marked «sin probar» (D-851).
        jobs: The jobs it serves.
        mapping: The value of its job's field that each of its categories maps to.
        detector: Whether it is a detector.
        detection_threshold: A detector's detection threshold, or None (D-965).
    """

    id: ModelId
    state: ModelState
    weights_retired: bool
    untested: bool
    jobs: frozenset[ObservationFieldId]
    mapping: Mapping[str, FieldValueId]
    detector: bool
    detection_threshold: float | None


@dataclass(frozen=True)
class StoredModel:
    """What the commands of UC-27 and UC-28 read of one model's row.

    Attributes:
        id: The model.
        kind: Detector or classifier.
        state: Its state, which other acts derive (D-851).
        weights_retired: Whether its weights are retired (D-853).
    """

    id: ModelId
    kind: ModelKind
    state: ModelState
    weights_retired: bool


class ModelStore:
    """Reads the models of the module's own file for the service's commands."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which this store only reads.

        Args:
            own: The module's own file.
        """
        self._connection: sqlite3.Connection = own.connection

    def model(self, model: ModelId) -> StoredModel:
        """Read a model that exists and is not removed.

        Args:
            model: The model, which the caller chose from the registered ones (P2).

        Returns:
            Its row.

        Raises:
            UnknownIdentifierError: When no such model exists, which breaks the caller's
                precondition, so the local API answers 404.
        """
        row = self._connection.execute(_MODEL, (str(model),)).fetchone()
        if row is None:
            message = f"no registered model {model}"
            raise UnknownIdentifierError(message)
        kind = ModelKind.DETECTOR if row[3] else ModelKind.CLASSIFIER
        return StoredModel(ModelId(uuid.UUID(row[0])), kind, ModelState(row[1]), bool(row[2]))

    def latest_record(self, model: ModelId) -> tuple[RecordId, ModelBody]:
        """Read the latest Model record of a model, which a change of mapping supersedes.

        Args:
            model: The model, which exists (P2).

        Returns:
            The record's identifier and its body.

        Raises:
            UnknownIdentifierError: When the file holds no record of the model, which the
                caller chose from the registered ones, so the local API answers 404.
        """
        row = self._connection.execute(
            "SELECT record, body FROM model_record WHERE model = ?"
            " ORDER BY recorded_at DESC, record DESC LIMIT 1",
            (str(model),),
        ).fetchone()
        if row is None:
            message = f"no record of model {model}"
            raise UnknownIdentifierError(message)
        return RecordId(uuid.UUID(row[0])), ModelBody.model_validate_json(row[1])

    def same_name(self, name: str, version: str, model_size: str) -> bool:
        """Tell whether a model with this name, version and size is registered (UC-28 E2).

        Args:
            name: The model's name.
            version: Its version.
            model_size: Its size; each size is a model of its own (D-818).

        Returns:
            True when such a model exists and is not removed.
        """
        found = self._connection.execute(_SAME_NAME, (name, version, model_size)).fetchone()
        return found is not None

    def uses_of(self, model: ModelId) -> list[ModelUseKind]:
        """List the work that uses a model, which keeps it from being deleted whole.

        Args:
            model: The model.

        Returns:
            One kind per use; empty when nothing uses the model.
        """
        rows = self._connection.execute(_USES, {"m": str(model)}).fetchall()
        return [ModelUseKind(row[0]) for row in rows]

    def blocking_runs(self, model: ModelId) -> list[RunKind]:
        """List the runs that still need a model's weights (UC-27 E2).

        Args:
            model: The model.

        Returns:
            The kind of each such run; empty when none needs the weights.
        """
        rows = self._connection.execute(_BLOCKING, {"m": str(model)}).fetchall()
        return [RunKind(row[0]) for row in rows]

    def readers_in_use(self, detector: ModelId) -> list[ModelId]:
        """List the current or accepted species models that read a detector's boxes (UC-27 E6).

        Args:
            detector: The detector.

        Returns:
            Those classifiers.
        """
        rows = self._connection.execute(_READERS, {"m": str(detector)}).fetchall()
        return [ModelId(uuid.UUID(row[0])) for row in rows]

    def deletion_waiting(self, model: ModelId) -> bool:
        """Tell whether a deletion of the model's weights waits for its arrival (UC-27 E3, E5).

        Args:
            model: The model.

        Returns:
            True while such a deletion has not arrived.
        """
        found = self._connection.execute(
            "SELECT 1 FROM weights_deletion WHERE model = ? AND NOT counted", (str(model),)
        ).fetchone()
        return found is not None

    def retired_weights(self) -> list[ModelId]:
        """List the models whose weights are retired, removed models included (D-895).

        Returns:
            The models, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT id FROM model WHERE weights_retired ORDER BY id"
        ).fetchall()
        return [ModelId(uuid.UUID(row[0])) for row in rows]

    def weights_retired(self, model: ModelId) -> bool:
        """Tell whether a model's weights are retired, the model removed or not.

        Args:
            model: The model.

        Returns:
            True once a deletion of its weights or its removal counts.
        """
        found = self._connection.execute(
            "SELECT 1 FROM model WHERE id = ? AND weights_retired", (str(model),)
        ).fetchone()
        return found is not None

    def facts(self, model: ModelId) -> ModelFacts:
        """Read what a run keeps of a model that exists and is not removed.

        Args:
            model: The model.

        Returns:
            Its facts.

        Raises:
            UnknownIdentifierError: When no such model exists, which breaks the caller's
                precondition, so the local API answers 404.
        """
        row = self._connection.execute(_FACTS, (str(model),)).fetchone()
        if row is None:
            message = f"no registered model {model}"
            raise UnknownIdentifierError(message)
        return ModelFacts(
            id=ModelId(uuid.UUID(row[0])),
            state=ModelState(row[1]),
            weights_retired=bool(row[2]),
            untested=bool(row[3]),
            jobs=frozenset(ObservationFieldId(uuid.UUID(job)) for job in json.loads(row[4])),
            mapping={
                str(name): FieldValueId(uuid.UUID(str(value)))
                for name, value in json.loads(row[5]).items()
            },
            detector=bool(row[6]),
            detection_threshold=None if row[7] is None else float(row[7]),
        )

    def job_choices(self) -> list[JobChoice]:
        """List what the experts chose for each job: its current and its comparison model.

        Returns:
            One choice per job, in the order of the jobs' identifiers.
        """
        rows = self._connection.execute(
            "SELECT job, current_model, comparison_model FROM job_setting ORDER BY job"
        ).fetchall()
        return [
            JobChoice(
                ObservationFieldId(uuid.UUID(job)),
                None if current is None else ModelId(uuid.UUID(current)),
                None if comparison is None else ModelId(uuid.UUID(comparison)),
            )
            for job, current, comparison in rows
        ]

    def current_detector(self) -> ModelFacts | None:
        """Read the detector that is current for its job (D-127).

        Returns:
            The detector of the first job, in the order of the jobs' identifiers, whose current
            model is a detector; None when no job has one.
        """
        row = self._connection.execute(
            "SELECT job_setting.current_model FROM job_setting"
            " JOIN detector ON detector.id = job_setting.current_model"
            " JOIN model ON model.id = job_setting.current_model"
            " WHERE model.id NOT IN (SELECT model FROM model_removal WHERE counted)"
            " ORDER BY job_setting.job LIMIT 1"
        ).fetchone()
        return None if row is None else self.facts(ModelId(uuid.UUID(row[0])))

    def usual_results(self, model: ModelId) -> frozenset[SequenceId]:
        """List the sequences that carry the usual result of a model (D-835).

        Args:
            model: The model.

        Returns:
            The sequences that a Finished run with the organisation's settings covered while
            the worker ran this model. A model that no run has run yet holds none.
        """
        rows = self._connection.execute(_USUAL, (str(model),)).fetchall()
        return frozenset(SequenceId(uuid.UUID(row[0])) for row in rows)

    def run_state(self, run: InferenceRunId) -> InferenceRunState:
        """Read the state of an inference run that exists.

        Args:
            run: The run, which the caller chose from the runs listed (P2).

        Returns:
            Its state in the latest record that counts.

        Raises:
            UnknownIdentifierError: When no such run exists, which breaks the caller's
                precondition, so the local API answers 404.
        """
        row = self._connection.execute(
            "SELECT state FROM inference_run WHERE id = ?", (str(run),)
        ).fetchone()
        if row is None:
            message = f"no inference run {run}"
            raise UnknownIdentifierError(message)
        return InferenceRunState(row[0])
