"""The contract binding of abandon_dataset_version: a practitioner abandons a begun version.

The practitioner began an extension of a version and then abandons it, so a record of the begun
version exists before the call (UC-08 V3.1).
"""

from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.datasets import (
    asks_for_no_request,
    generate,
    is_practitioner,
    scope,
    version_exists,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _begun(world: ModelsWorld) -> Arguments:
    parent = generate(world, content=scope())
    world.service.begin_dataset_version(PRACTITIONER, parent, None)
    return {"member": PRACTITIONER, "parent": parent, "retraining_request": None}


def _gone(world: ModelsWorld, args: Arguments) -> bool:
    del args  # The one begun version of the world is the one that the call names.
    shown = world.rows(
        "SELECT 1 FROM begun_version WHERE id NOT IN (SELECT begun FROM begun_removal)"
    )
    return not shown and bool(world.rows("SELECT 1 FROM begun_version"))


open_world = opener(
    Binding(
        plain=_begun,
        meets={
            "P1": is_practitioner,
            "P2": lambda world, args: version_exists(world, args, "parent"),
            "P3": asks_for_no_request,
        },
        holds={"Q1": _gone},
        accepting=True,
    )
)
