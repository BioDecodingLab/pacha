"""The reads of the service of Models and datasets over the module's own file.

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
These reads are the store role models[ModelId] of the internal sequence diagrams. A model counts
as removed once its removal's record arrived and counts (D-228, D-370).
"""

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.models.records import ModelBody
from pacha.shared_kernel.enumerations import ModelKind, ModelState, ModelUseKind, RunKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ModelId, RecordId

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
            LookupError: When no such model exists, which breaks the caller's precondition.
        """
        row = self._connection.execute(_MODEL, (str(model),)).fetchone()
        if row is None:
            message = f"no registered model {model}"
            raise LookupError(message)
        kind = ModelKind.DETECTOR if row[3] else ModelKind.CLASSIFIER
        return StoredModel(ModelId(uuid.UUID(row[0])), kind, ModelState(row[1]), bool(row[2]))

    def latest_record(self, model: ModelId) -> tuple[RecordId, ModelBody]:
        """Read the latest Model record of a model, which a change of mapping supersedes.

        Args:
            model: The model, which exists (P2).

        Returns:
            The record's identifier and its body.

        Raises:
            LookupError: When the file holds no record of the model.
        """
        row = self._connection.execute(
            "SELECT record, body FROM model_record WHERE model = ?"
            " ORDER BY recorded_at DESC, record DESC LIMIT 1",
            (str(model),),
        ).fetchone()
        if row is None:
            message = f"no record of model {model}"
            raise LookupError(message)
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
