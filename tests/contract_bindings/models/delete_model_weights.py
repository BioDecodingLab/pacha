"""The contract binding of delete_model_weights: a Rejected MegaDetector loses its weights.

The cloud store accepts each act at once here, so the deletion counts before the call returns,
and the weights are retired (D-853).
"""

from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.identifiers import ModelId
from tests.contract_bindings.models.table import (
    Arguments,
    Binding,
    as_model,
    model_exists,
    opener,
)
from tests.support.models import EXPERT, ModelsWorld


def _call(model: ModelId) -> Arguments:
    return {"member": EXPERT, "model": model}


def _in(world: ModelsWorld, state: ModelState) -> ModelId:
    model = world.detector()
    world.set_state(model, state)
    return model


def _running(world: ModelsWorld) -> Arguments:
    model = _in(world, ModelState.REJECTED)
    world.write("evaluation", model=str(model), state="Running")
    return _call(model)


def _twice(world: ModelsWorld) -> Arguments:
    model = _in(world, ModelState.REJECTED)
    world.service.delete_model_weights(EXPERT, model)
    return _call(model)


def _read_boxes(world: ModelsWorld) -> Arguments:
    detector = _in(world, ModelState.SUPERSEDED)
    world.set_state(world.classifier(detector), ModelState.ACCEPTED)
    return _call(detector)


open_world = opener(
    Binding(
        plain=lambda world: _call(_in(world, ModelState.REJECTED)),
        arranged={
            "X1": lambda world: _call(world.detector()),
            "X2": _running,
            "X3": _twice,
            "X4": _read_boxes,
        },
        meets={
            "P1": lambda world, args: world.holds_role(args["member"], "Expert", "MLPractitioner"),
            "P2": model_exists,
        },
        holds={"Q1": lambda world, args: world.column(as_model(args), "weights_retired") == 1},
        accepting=True,
    )
)
