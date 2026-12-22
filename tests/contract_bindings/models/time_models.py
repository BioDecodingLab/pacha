"""The contract binding of time_models: an expert times a detector over an imported card."""

from typing import cast

from pacha.shared_kernel.identifiers import ModelId
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.models import EXPERT, ModelsWorld


def _detector_and_card(world: ModelsWorld) -> Arguments:
    world.import_card([2])
    return {"expert": EXPERT, "models": {world.detector()}}


def _named(arguments: Arguments) -> set[ModelId]:
    return cast("set[ModelId]", arguments["models"])


def _timed_models(world: ModelsWorld) -> list[str]:
    return [
        str(record.body["model"])
        for record in world.outbox.waiting.made
        if record.type == "ModelTiming"
    ]


open_world = opener(
    Binding(
        plain=_detector_and_card,
        meets={
            "P1": lambda world, args: world.holds_role(args["expert"], "Expert"),
            "P2": lambda world, args: all(
                world.rows("SELECT 1 FROM model WHERE id = ?", str(model)) for model in _named(args)
            ),
        },
        holds={
            "Q1": lambda world, args: (
                _timed_models(world) == [str(model) for model in _named(args)]
            ),
        },
    )
)
