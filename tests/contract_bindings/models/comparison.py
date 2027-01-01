"""The readings of the preconditions that the queries of UC-26 share."""

import uuid

from pacha.shared_kernel.identifiers import ModelId
from tests.contract_bindings.models.reads import Arguments
from tests.support.models import ModelsWorld


def _is_model(world: ModelsWorld, model: object) -> bool:
    assert isinstance(model, uuid.UUID)  # The bindings pass a ModelId or a DetectorId.
    return bool(world.rows("SELECT 1 FROM model WHERE id = ?", str(model)))


def is_expert(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P1: the person holds the expert role."""
    return world.holds_role(arguments["expert"], "Expert")


def model_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the precondition that the model named exists."""
    return _is_model(world, arguments["model"])


def models_exist(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the precondition that every model named exists."""
    models = arguments["models"]
    assert isinstance(models, set)  # The bindings pass a set of ModelId.
    return all(_is_model(world, ModelId(model)) for model in models)


def is_detector(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the precondition that the detector named exists and is a detector."""
    detector = arguments["detector"]
    return bool(world.rows("SELECT 1 FROM detector WHERE id = ?", str(detector)))
