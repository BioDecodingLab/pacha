"""The reads of the service of Models and datasets over the module's own file.

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
These reads are the store role models[ModelId] of the internal sequence diagrams. A model counts
as removed once its removal's record arrived and counts (D-228, D-370).
"""

import datetime as dt
import json
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.models.records import ModelBody
from pacha.models.rules import DeclaredFacts
from pacha.models.runs import JobChoice
from pacha.shared_kernel.dtos import RegisteredModelRow
from pacha.shared_kernel.enumerations import (
    DeclaredPart,
    InferenceRunState,
    ModelKind,
    ModelState,
    ModelUseKind,
    RunKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    RecordId,
    SequenceId,
    StationId,
    TrainingRunId,
)

if TYPE_CHECKING:
    import sqlite3

# A model leaves every list once its removal counts (UC-28 V1.2), so each read below keeps only
# the models that no counted removal names. A run that is Finished or Failed no longer needs the
# weights; every other state does, Configured included, since a configured run starts from its
# base later (UC-27 E2).

# The work that keeps a model from being deleted whole, one kind per branch (UC-28 E9, UC-29
# V2.1), with the time of the record that made the use. A finished run or evaluation counts too,
# since every record of work done is kept (D-216). A training run keeps the model it takes as its
# base, in any state, so the chain of bases stays whole (D-888). The model that a run made is no
# use of it: UC-29 V2.1 deletes the model of a Finished run, and the run stays Finished. A run
# that used the model in two roles is one use, and it began when its period did, or at its
# latest record while it waits. A classifier's use began with the record that registered it.
_USES: Final = """
SELECT 'Evaluation' AS kind, ran_at AS since, NULL AS other_model, NULL AS training_run,
 NULL AS job
 FROM evaluation WHERE model = :m OR model_in_use = :m OR detector_in_use = :m
UNION ALL SELECT 'Run', COALESCE(json_extract(run.period, '$.start'), run.recorded_at),
 NULL, NULL, NULL
 FROM (SELECT DISTINCT inference_run FROM model_use WHERE model = :m) AS used
 LEFT JOIN inference_run AS run ON run.id = used.inference_run
UNION ALL SELECT 'Acceptance', decided_at, NULL, NULL, NULL
 FROM model_decision JOIN acceptance USING (id) WHERE model = :m
UNION ALL SELECT 'CurrentModelOfJob', current_since, NULL, NULL, job
 FROM job_setting WHERE current_model = :m
UNION ALL SELECT 'DetectorOfClassifier',
 (SELECT MIN(recorded_at) FROM model_record WHERE model_record.model = classifier.id),
 classifier.id, NULL, NULL
 FROM classifier JOIN model USING (id)
 WHERE reads_detector = :m
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
UNION ALL SELECT 'BaseOfConfiguredRun', configured_at, NULL, id, NULL
 FROM training_run WHERE base_model = :m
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
# detector with the lowest identifier. A comparison detector and a second detector of the same run
# only appear in its model_use rows, and they hold no result of that run (UR4 of
# docs/design/models-and-datasets.md). A classifier, which is a species model, a model of another
# field or a comparison model, holds a result where the run sent it to the worker. That result
# names the boxes of the run's detector, so it counts for that detector alone (UR3).
# With no sequences asked, «looked_at» holds every run. With some, it holds only the runs that
# were sent one of them, found by index, because the runs of a project list far more sequences
# than one run does. CROSS JOIN keeps SQLite to that order.
_USUAL: Final = """
WITH wanted AS (SELECT value AS sequence FROM json_each(:sequences)),
 looked_at AS (
  SELECT DISTINCT run_sequence.inference_run AS id FROM wanted
   CROSS JOIN run_sequence ON run_sequence.sequence = wanted.sequence
  UNION ALL SELECT id FROM inference_run WHERE :sequences IS NULL)
SELECT DISTINCT covered.value FROM looked_at
 CROSS JOIN inference_run ON inference_run.id = looked_at.id
 CROSS JOIN model_use
  ON model_use.inference_run = inference_run.id AND model_use.model = :model,
 json_each(inference_run.covered_sequences) AS covered
 WHERE inference_run.state = 'Finished' AND inference_run.uses_usual_settings = 1
 AND (:sequences IS NULL OR covered.value IN (SELECT sequence FROM wanted))
 AND ((model_use.names_boxes = 1 AND :detector = (
   SELECT MIN(ran.model) FROM model_use AS ran JOIN detector ON detector.id = ran.model
    WHERE ran.inference_run = inference_run.id AND ran.role IN ('current', 'named')))
  OR (model_use.model IN (SELECT id FROM detector) AND model_use.role IN ('current', 'named')
   AND NOT EXISTS (
    SELECT 1 FROM model_use AS other JOIN detector AS rival ON rival.id = other.model
     WHERE other.inference_run = model_use.inference_run AND other.role IN ('current', 'named')
     AND other.model < model_use.model)))
"""

# Each job's choice, without the models that a counted removal names (D-228).
_CHOICES: Final = """
WITH removed AS (SELECT model FROM model_removal WHERE counted)
SELECT job,
 CASE WHEN current_model IN removed THEN NULL ELSE current_model END,
 CASE WHEN comparison_model IN removed THEN NULL ELSE comparison_model END
FROM job_setting ORDER BY job
"""

# One model that exists and that no counted removal names, whichever its role in a run: a job's
# current model, its comparison model, a named model, or a model that a stored run used. It gives
# the columns that a run keeps of the model.
_FACTS: Final = """
SELECT model.id, model.state, model.weights_retired, model.untested, model.jobs,
 model.mapped_value, detector.id IS NOT NULL, detector.detection_threshold,
 model.imported_public, model.name, model.version, model.model_size
FROM model LEFT JOIN detector USING (id) WHERE model.id = ?
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""

# One model by the name, version and size it was registered under, with what its summary shows.
# The registration is the model's earliest Model record, since a change of mapping writes later
# ones (D-265).
_SUMMARY: Final = """
SELECT model.id, model.state, model.name, model.version, model.model_size, model.provenance,
 model.licence, model.local_use_only, model.mapped_value, model.learned_from_own_photos,
 model.declared_version, model.declared_part, model.stations_may_have_seen,
 model.architecture, detector.detection_threshold, detector.id IS NOT NULL,
 (SELECT MIN(recorded_at) FROM model_record WHERE model_record.model = model.id)
FROM model LEFT JOIN detector USING (id)
WHERE model.name = ? AND model.version = ? AND model.model_size = ?
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""

# Every model that no counted removal names, in any state, with what its row of the list shows
# (UC-27 main.1; D-228). A model has at most one training run that made it (A20, 0..1), so the
# left joins give one row per model, and an imported model has no run and so no dataset version
# name (A21).
_LISTED: Final = """
SELECT model.id, model.name, model.version, model.model_size, detector.id IS NOT NULL,
 model.jobs, model.state, model.public_source, training_run.id IS NOT NULL,
 dataset_version.name, model.weights_retired, model.untested, model.local_use_only
FROM model LEFT JOIN detector USING (id)
 LEFT JOIN training_run ON training_run.model = model.id
 LEFT JOIN dataset_version ON dataset_version.id = training_run.dataset_version
WHERE model.id NOT IN (SELECT model FROM model_removal WHERE counted)
"""

# A model whose removal counts, which still has its row (D-228, UC-28 V1.2).
_REMOVED: Final = """
SELECT model.name, model.version, model.model_size FROM model
WHERE model.id = ? AND model.id IN (SELECT model FROM model_removal WHERE counted)
"""


@dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a run reads.
class ModelFacts:
    """What the runs of UC-33 and UC-02, and the choices of UC-26, read of one model's row.

    Attributes:
        id: The model.
        state: Its state (D-851).
        weights_retired: Whether its weights are retired (D-853).
        untested: Whether it is still marked «sin probar» (D-851).
        jobs: The jobs it serves.
        mapping: The value of its job's field that each of its categories maps to.
        detector: Whether it is a detector.
        detection_threshold: A detector's detection threshold, or None (D-965).
        imported_public: Whether it was imported from a public source (D-851).
        name: The name it was registered under.
        version: Its version.
        model_size: Its size.
    """

    id: ModelId
    state: ModelState
    weights_retired: bool
    untested: bool
    jobs: frozenset[ObservationFieldId]
    mapping: Mapping[str, FieldValueId]
    detector: bool
    detection_threshold: float | None
    imported_public: bool
    name: str
    version: str
    model_size: str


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


@dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a summary shows.
class StoredSummary:
    """What the summary of UC-28 shows of one registered model's row.

    Attributes:
        id: The model.
        state: Its state (D-851).
        name: Its name.
        version: Its version.
        model_size: Its size; each size is a model of its own (D-818).
        provenance: Where it comes from, as the practitioner stated it.
        licence: Its licence, as she gave it.
        local_use_only: Whether it stays on the organisation's computers (D-849).
        mapping: The value of its job's field that each of its categories maps to.
        declared: What was declared about the organisation's photos it learned from (D-922).
        trainable: Whether the row holds an architecture that PACHA ships (D-848).
        detection_threshold: The detection threshold that an expert set; None for a classifier and
            for a detector with none set (D-965).
        detector: Whether it is a detector.
        registered_at: The time of its registration record (D-580).
    """

    id: ModelId
    state: ModelState
    name: str
    version: str
    model_size: str
    provenance: str
    licence: str
    local_use_only: bool
    mapping: Mapping[str, FieldValueId]
    declared: DeclaredFacts
    trainable: bool
    detection_threshold: float | None
    detector: bool
    registered_at: dt.datetime


@dataclass(frozen=True)
class ModelName:
    """The name, version and size of a model, which a removal still shows (UC-28 V1.2).

    Attributes:
        name: The model's name.
        version: Its version.
        model_size: Its size.
    """

    name: str
    version: str
    model_size: str


@dataclass(frozen=True)
class StoredUse:
    """One use that keeps a model from being deleted, with the time of the record that made it.

    Attributes:
        kind: The kind of use.
        since: When the record of the use was made (D-580).
        other_model: The classifier that reads a detector's boxes (A133).
        training_run: The run that takes the model as its base (A153).
        job: The job whose current model it is (A210).
    """

    kind: ModelUseKind
    since: dt.datetime
    other_model: ModelId | None
    training_run: TrainingRunId | None
    job: ObservationFieldId | None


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

    def model_uses(self, model: ModelId) -> list[StoredUse]:
        """List the work that uses a model, each use with the time of its record.

        Args:
            model: The model, which exists (P2).

        Returns:
            One use per evaluation, run, acceptance, job, classifier and training run that keeps
            the model, the oldest first, and by kind and identifier when two began together.

        Raises:
            ValueError: When a row of a use holds no time, which the handler that wrote it must
                have set (D-580).
        """
        rows = self._connection.execute(_USES, {"m": str(model)}).fetchall()
        uses = [_use_of(row) for row in rows]
        return sorted(uses, key=_oldest_first)

    def summary(self, name: str, version: str, model_size: str) -> StoredSummary:
        """Read the model registered under a name, a version and a size.

        Args:
            name: The model's name.
            version: Its version.
            model_size: Its size.

        Returns:
            Its summary row.

        Raises:
            UnknownIdentifierError: When no such model is registered, so the local API answers
                404.
        """
        row = self._connection.execute(_SUMMARY, (name, version, model_size)).fetchone()
        if row is None:
            message = f"no model registered as {name} {version} {model_size}"
            raise UnknownIdentifierError(message)
        learned = None if row[9] is None else bool(row[9])
        return StoredSummary(
            id=ModelId(uuid.UUID(row[0])),
            state=ModelState(row[1]),
            name=str(row[2]),
            version=str(row[3]),
            model_size=str(row[4]),
            # An optional column of a row that another task wrote reads as an empty text.
            provenance=str(row[5] or ""),
            licence=str(row[6] or ""),
            local_use_only=bool(row[7]),
            mapping=_mapping_of(row[8]),
            declared=DeclaredFacts(
                learned_from_own_photos=learned,
                declared_part=None if row[11] is None else DeclaredPart(row[11]),
                declared_version=None if row[10] is None else DatasetVersionId(uuid.UUID(row[10])),
                stations_may_have_seen=frozenset(
                    StationId(uuid.UUID(station)) for station in json.loads(row[12])
                ),
            ),
            trainable=row[13] is not None,
            detection_threshold=None if row[14] is None else float(row[14]),
            detector=bool(row[15]),
            registered_at=dt.datetime.fromisoformat(str(row[16])),
        )

    def listing(self) -> list[RegisteredModelRow]:
        """Read every model that is not removed, in any state, a retired weights file included.

        Returns:
            One row per model, in no set order: the rule of the list orders them by state and name.
        """
        rows = self._connection.execute(_LISTED).fetchall()
        return [_listing_of(row) for row in rows]

    def removed(self, model: ModelId) -> ModelName:
        """Read the name of a model whose removal counts (UC-28 V1.2).

        Args:
            model: The model, which exists (P2).

        Returns:
            Its name, version and size.

        Raises:
            UnknownIdentifierError: When no such model has a counted removal (P3), so the local
                API answers 404.
        """
        row = self._connection.execute(_REMOVED, (str(model),)).fetchone()
        if row is None:
            message = f"no counted removal of model {model}"
            raise UnknownIdentifierError(message)
        return ModelName(str(row[0]), str(row[1]), str(row[2]))

    def weights_freed(self, model: ModelId) -> int | None:
        """Read the size of the weights file that a record says left the cloud store (D-895).

        Args:
            model: The model.

        Returns:
            The bytes that the file had when its author deleted it, from the first such record
            when two computers deleted a file in turn; None while no record says the file left.
        """
        row = self._connection.execute(
            "SELECT space_freed FROM file_deleted_for_good WHERE model = ?"
            " ORDER BY deleted_at, id LIMIT 1",
            (str(model),),
        ).fetchone()
        return None if row is None else int(row[0])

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
            mapping=_mapping_of(row[5]),
            detector=bool(row[6]),
            detection_threshold=None if row[7] is None else float(row[7]),
            imported_public=bool(row[8]),
            name=str(row[9]),
            version=str(row[10]),
            model_size=str(row[11]),
        )

    def job_choices(self) -> list[JobChoice]:
        """List what the experts chose for each job: its current and its comparison model.

        A model that a counted removal names counts as no choice, so no run holds it (D-228). The
        choice and the removal can come from two computers, in either order.

        Returns:
            One choice per job, in the order of the jobs' identifiers.
        """
        rows = self._connection.execute(_CHOICES).fetchall()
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

    def usual_results(self, model: ModelId, detector: ModelId | None) -> frozenset[SequenceId]:
        """List the sequences that carry the usual result of a model (D-835).

        Args:
            model: The model.
            detector: The detector whose boxes a classifier is to have named, or None when no
                detector runs, so that a classifier holds nothing. A detector's own results
                count whatever this argument says.

        Returns:
            The sequences that a Finished run with the organisation's settings covered while
            the worker ran this model. A model that no run has run yet holds none.
        """
        return self._usual(model, detector, None)

    def usual_results_among(
        self, model: ModelId, detector: ModelId | None, sequences: Collection[SequenceId]
    ) -> frozenset[SequenceId]:
        """List which of some sequences carry the usual result of a model (D-835).

        It reads only the runs that were sent one of them, so a run that starts costs what its
        own sequences cost, however many the project already classified (QA-6).

        Args:
            model: The model.
            detector: The detector whose boxes a classifier is to have named, as for
                ``usual_results``.
            sequences: The sequences asked about.

        Returns:
            Those of them that ``usual_results`` would list.
        """
        return self._usual(model, detector, json.dumps([str(sequence) for sequence in sequences]))

    def _usual(
        self, model: ModelId, detector: ModelId | None, sequences: str | None
    ) -> frozenset[SequenceId]:
        asked = {
            "model": str(model),
            "detector": None if detector is None else str(detector),
            "sequences": sequences,
        }
        rows = self._connection.execute(_USUAL, asked).fetchall()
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


def _mapping_of(column: object) -> dict[str, FieldValueId]:
    """Read a model's mapped_value column: each category and the value it stands for."""
    return {
        str(name): FieldValueId(uuid.UUID(str(value)))
        for name, value in json.loads(str(column)).items()
    }


def _listing_of(row: tuple[object, ...]) -> RegisteredModelRow:
    """Read one row of the list query: the model's columns, a dataset version's name and flags."""
    jobs = json.loads(str(row[5]))
    return RegisteredModelRow(
        model=ModelId(uuid.UUID(str(row[0]))),
        model_name=str(row[1]),
        model_version=str(row[2]),
        model_size=None if row[3] is None else str(row[3]),
        model_kind=ModelKind.DETECTOR if row[4] else ModelKind.CLASSIFIER,
        jobs=frozenset(ObservationFieldId(uuid.UUID(job)) for job in jobs),
        state=ModelState(str(row[6])),
        public_source=None if row[7] is None else str(row[7]),
        trained_here=bool(row[8]),
        dataset_version_name=None if row[9] is None else str(row[9]),
        weights_retired=bool(row[10]),
        untested=bool(row[11]),
        local_use_only=bool(row[12]),
    )


def _use_of(row: tuple[object, ...]) -> StoredUse:
    """Read one row of the uses query: its kind, its time and the identifier that names it."""
    kind = ModelUseKind(str(row[0]))
    if row[1] is None or row[1] == "":
        message = f"a {kind} use of the model holds no time"
        raise ValueError(message)
    return StoredUse(
        kind=kind,
        since=dt.datetime.fromisoformat(str(row[1])),
        other_model=None if row[2] is None else ModelId(uuid.UUID(str(row[2]))),
        training_run=None if row[3] is None else TrainingRunId(uuid.UUID(str(row[3]))),
        job=None if row[4] is None else ObservationFieldId(uuid.UUID(str(row[4]))),
    )


def _oldest_first(use: StoredUse) -> tuple[dt.datetime, str, str]:
    """Order two uses by their time, then by kind and by the identifier that names them."""
    named = use.other_model or use.training_run or use.job
    return use.since, use.kind.value, "" if named is None else str(named)
