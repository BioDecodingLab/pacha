"""The contract binding of delete_dataset_version: a practitioner deletes a version of her own.

A version that a training run names stays, and so does one that someone else generated, unless a
coordinator deletes it (UC-08 V1.1).
"""

import uuid

from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.datasets import generate, scope, version_exists
from tests.support.models import COLLEAGUE, PRACTITIONER, ModelsWorld


def _own(world: ModelsWorld) -> Arguments:
    version = generate(world, content=scope())
    return {"member": PRACTITIONER, "dataset_version": version}


def _not_yours(world: ModelsWorld) -> Arguments:
    return {**_own(world), "member": COLLEAGUE}


def _in_use(world: ModelsWorld) -> Arguments:
    arguments = _own(world)
    world.write(
        "training_run",
        id=str(uuid.uuid4()),
        dataset_version=str(arguments["dataset_version"]),
        state="Configured",
    )
    return arguments


def _removed(world: ModelsWorld, args: Arguments) -> bool:
    return bool(
        world.rows(
            "SELECT 1 FROM version_removal WHERE version = ? AND counted",
            str(args["dataset_version"]),
        )
    )


open_world = opener(
    Binding(
        plain=_own,
        arranged={"X1": _not_yours, "X2": _in_use},
        meets={
            "P1": lambda world, args: world.holds_role(
                args["member"], "MLPractitioner", "Coordinator"
            ),
            "P2": lambda world, args: version_exists(world, args, "dataset_version"),
        },
        holds={"Q1": _removed},
        accepting=True,
    )
)
