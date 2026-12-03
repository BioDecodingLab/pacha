"""The scenes that the tests of the reads on a model to import share (UC-28, UC-29 V2).

Each scene arranges rows through ModelsWorld and gives the result that the contract's definition
asks for, written out from what the scene holds and never read back through the code under test.
"""

import dataclasses
import datetime as dt
import json
import uuid
from typing import Final

from pacha.shared_kernel.dtos import CategoryMapping, ModelToImport, ModelUseView
from pacha.shared_kernel.enumerations import ModelUseKind, ModelUseRole
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    TrainingRunId,
)
from tests.support.models import (
    ANIMAL,
    OBSERVATION_TYPE,
    PERSON,
    VEHICLE,
    ModelsWorld,
)

DAY: Final = dt.timedelta(days=1)
LARGE_SIZE: Final = "MDV6-mit-yolov9-e"
"""The size of the model that a practitioner imports to try it and deletes (UC-28 V1)."""


def to_import(
    name: str = "MegaDetector", *, version: str = "v6", size: str = "MDV6-mit-yolov9-c"
) -> ModelToImport:
    """Give a public model to import, as the screen asks about it before the import."""
    return ModelToImport(
        public_source="https://models.example.org",
        weights_file=None,
        model_name=name,
        model_version=version,
        model_size=size,
    )


def detector_lines() -> list[CategoryMapping]:
    """Give the mapping of a detector's three categories to the observation types, by name."""
    return [
        CategoryMapping(model_category="animal", mapped_value=ANIMAL),
        CategoryMapping(model_category="person", mapped_value=PERSON),
        CategoryMapping(model_category="vehicle", mapped_value=VEHICLE),
    ]


@dataclasses.dataclass(frozen=True)
class UsesScene:
    """A detector that every kind of use keeps, with the uses that the contract lists.

    Attributes:
        detector: The model that the uses keep.
        classifier: The registered classifier that reads its boxes.
        run: The inference run that used it in two roles.
        training_run: The training run that takes it as its base.
        job: The job whose current model it is.
        expected: The uses in the order of their times, the oldest first.
    """

    detector: ModelId
    classifier: ModelId
    run: InferenceRunId
    training_run: TrainingRunId
    job: ObservationFieldId
    expected: list[ModelUseView]


def uses_scene(world: ModelsWorld) -> UsesScene:
    """Arrange one use of each kind on a detector, each a day after the one before it."""
    detector = world.detector()
    classifier = world.classifier(detector)
    registered = registered_at(world, classifier)
    evaluated, ran, accepted, chosen, configured = (registered + DAY * n for n in range(1, 6))
    run = InferenceRunId(uuid.uuid4())
    training_run = TrainingRunId(uuid.uuid4())
    evaluation = str(uuid.uuid4())
    decision = str(uuid.uuid4())
    world.write(
        "evaluation",
        id=evaluation,
        model=str(detector),
        state="Finished",
        ran_at=to_column(evaluated),
    )
    # The run began at its period's start, a day before its latest record (D-1091).
    world.write(
        "inference_run",
        id=str(run),
        state="Finished",
        period=json.dumps({"start": to_column(ran), "end": to_column(ran + DAY)}),
        recorded_at=to_column(ran + DAY * 10),
        record=str(uuid.uuid4()),
    )
    for role in (ModelUseRole.CURRENT, ModelUseRole.COMPARISON):
        world.write(
            "model_use",
            id=str(uuid.uuid4()),
            role=role.value,
            inference_run=str(run),
            model=str(detector),
        )
    world.write(
        "model_decision",
        id=decision,
        model=str(detector),
        decided_at=to_column(accepted),
    )
    world.write("acceptance", id=decision)
    world.write(
        "job_setting",
        id=str(uuid.uuid4()),
        job=str(OBSERVATION_TYPE),
        current_model=str(detector),
        current_since=to_column(chosen),
    )
    # A run that makes another model leaves no use of the detector (UC-29 V2.1).
    world.write(
        "training_run",
        id=str(training_run),
        base_model=str(detector),
        state="Configured",
        configured_at=to_column(configured),
    )
    world.write("training_run", id=str(uuid.uuid4()), model=str(detector), state="Finished")
    expected = [
        ModelUseView(
            use_kind=ModelUseKind.DETECTOR_OF_CLASSIFIER,
            since=registered,
            other_model=classifier,
            training_run=None,
            job=None,
        ),
        _use(ModelUseKind.EVALUATION, evaluated),
        _use(ModelUseKind.RUN, ran),
        _use(ModelUseKind.ACCEPTANCE, accepted),
        ModelUseView(
            use_kind=ModelUseKind.CURRENT_MODEL_OF_JOB,
            since=chosen,
            other_model=None,
            training_run=None,
            job=OBSERVATION_TYPE,
        ),
        ModelUseView(
            use_kind=ModelUseKind.BASE_OF_CONFIGURED_RUN,
            since=configured,
            other_model=None,
            training_run=training_run,
            job=None,
        ),
    ]
    return UsesScene(detector, classifier, run, training_run, OBSERVATION_TYPE, expected)


def _use(kind: ModelUseKind, since: dt.datetime) -> ModelUseView:
    """Give a use that names no other model, run or job."""
    return ModelUseView(use_kind=kind, since=since, other_model=None, training_run=None, job=None)


def registered_at(world: ModelsWorld, model: ModelId) -> dt.datetime:
    """Give the time of the record that registered a model, from the records its outbox holds."""
    (record,) = (r for r in world.outbox.waiting.made if r.body.get("id") == str(model))
    return record.time
