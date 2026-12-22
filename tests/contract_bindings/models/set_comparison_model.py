"""The contract binding of set_comparison_model: an expert compares two species models."""

from typing import TYPE_CHECKING, cast

from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.models import EXPERT, ModelsWorld
from tests.support.settings import (
    accepted_species_model,
    colleague_compares_first,
    comparison_of,
    species_in_use,
)

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import ModelId


def _candidate(world: ModelsWorld) -> Arguments:
    detector, _ = species_in_use(world)
    compared = accepted_species_model(world, detector, "SpeciesNet compared")
    return {"expert": EXPERT, "comparison_model": compared}


def _other_set(world: ModelsWorld) -> Arguments:
    detector, _ = species_in_use(world)
    first = accepted_species_model(world, detector, "SpeciesNet first")
    second = accepted_species_model(world, detector, "SpeciesNet second")
    world.service.set_comparison_model(EXPERT, first)
    return {"expert": EXPERT, "comparison_model": second}


def _clearing(world: ModelsWorld) -> Arguments:
    arguments = _candidate(world)
    world.service.set_comparison_model(EXPERT, cast("ModelId", arguments["comparison_model"]))
    return {"expert": EXPERT, "comparison_model": None}


def _moved_meanwhile(world: ModelsWorld) -> Arguments:
    return {"expert": EXPERT, "comparison_model": colleague_compares_first(world)}


def _comparable(world: ModelsWorld, arguments: Arguments) -> bool:
    model = arguments["comparison_model"]
    if model is None:
        return True
    ((state,),) = world.rows("SELECT state FROM model WHERE id = ?", str(model))
    return state == "Accepted"


open_world = opener(
    Binding(
        plain=_candidate,
        arranged={"X1": _moved_meanwhile, "Q2": _other_set, "Q3": _clearing},
        meets={
            "P1": lambda world, args: world.holds_role(args["expert"], "Expert"),
            "P2": _comparable,
        },
        holds={
            "Q1": lambda world, args: comparison_of(world) == args["comparison_model"],
            "Q2": lambda world, args: comparison_of(world) == args["comparison_model"],
            "Q3": lambda world, _args: comparison_of(world) is None,
        },
    )
)
