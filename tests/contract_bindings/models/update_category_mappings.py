"""The contract binding of update_category_mappings: MegaDetector maps «vehicle» to person."""

import json
from typing import Final

from pacha.shared_kernel.dtos import CategoryMapping
from tests.contract_bindings.models.table import (
    Arguments,
    Binding,
    as_model,
    model_exists,
    opener,
)
from tests.support.models import ANIMAL, PERSON, PRACTITIONER, VEHICLE, ModelsWorld

CHANGE: Final = frozenset({CategoryMapping(model_category="vehicle", mapped_value=PERSON)})
VALUES: Final = frozenset({ANIMAL, PERSON, VEHICLE})


def _plain(world: ModelsWorld) -> Arguments:
    return {"ml_practitioner": PRACTITIONER, "model": world.detector(), "mapping": set(CHANGE)}


def _mapping(world: ModelsWorld, arguments: Arguments) -> dict[str, str]:
    stored = json.loads(str(world.column(as_model(arguments), "mapped_value")))
    assert isinstance(stored, dict)  # The column keeps a JSON object.
    return stored


def _known(world: ModelsWorld, arguments: Arguments) -> bool:
    lines = arguments["mapping"]
    assert isinstance(lines, set)  # The arrangement passes a set.
    categories = _mapping(world, arguments)
    return all(
        isinstance(line, CategoryMapping)
        and line.mapped_value in VALUES
        and line.model_category in categories
        for line in lines
    )


open_world = opener(
    Binding(
        plain=_plain,
        meets={
            "P1": lambda world, args: world.holds_role(args["ml_practitioner"], "MLPractitioner"),
            "P2": model_exists,
            "P3": _known,
        },
        holds={
            "Q1": lambda world, args: (
                _mapping(world, args)
                == {"animal": str(ANIMAL), "person": str(PERSON), "vehicle": str(PERSON)}
            ),
        },
    )
)
