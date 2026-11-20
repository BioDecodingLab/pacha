"""The contract binding of delete_model: MegaDetector v6 large, imported by mistake.

The cloud store accepts each act at once here, so the removal counts before the call returns,
and the contract's outside effect, the removal of the weights file, shows too (UC-28 V1.2).
"""

from pacha.shared_kernel.identifiers import ModelId
from tests.contract_bindings.models.table import (
    Arguments,
    Binding,
    as_model,
    model_exists,
    opener,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _large(world: ModelsWorld) -> ModelId:
    return world.detector("MegaDetector large", size="MDV6-mit-yolov9-e")


def _in_use(world: ModelsWorld) -> Arguments:
    detector = _large(world)
    world.classifier(detector)
    return {"ml_practitioner": PRACTITIONER, "model": detector}


open_world = opener(
    Binding(
        plain=lambda world: {"ml_practitioner": PRACTITIONER, "model": _large(world)},
        arranged={"X1": _in_use},
        meets={
            "P1": lambda world, args: world.holds_role(args["ml_practitioner"], "MLPractitioner"),
            "P2": model_exists,
        },
        holds={
            "Q1": lambda world, args: (
                not model_exists(world, args) and as_model(args) in world.cloud.removed
            ),
        },
        accepting=True,
    )
)
