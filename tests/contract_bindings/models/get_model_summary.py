"""The contract binding of get_model_summary: MegaDetector v6, imported as a public detector."""

from pacha.shared_kernel.dtos import DeclaredTraining, ModelSummary
from pacha.shared_kernel.enumerations import ModelState, TrainingAnswer
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.model_reads import detector_lines, registered_at
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    model = world.detector()
    expected = ModelSummary(
        model=model,
        model_name="MegaDetector",
        model_version="v6",
        model_size="MDV6-mit-yolov9-c",
        state=ModelState.REGISTERED,
        registered_on=registered_at(world, model).date(),
        provenance="MegaDetector as its makers publish it",
        licence="MIT",
        local_use_only=False,
        mapping=tuple(detector_lines()),
        declared_training=DeclaredTraining(
            training_answer=TrainingAnswer.DID_NOT_LEARN,
            dataset_version=None,
            stations=frozenset(),
        ),
        training_can_start=False,
        detection_threshold=0.2,
    )
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "model_name": "MegaDetector",
        "model_version": "v6",
        "model_size": "MDV6-mit-yolov9-c",
    }
    return Arrangement(arguments, expected)


open_world = opener(QueryBinding(plain=_plain))
