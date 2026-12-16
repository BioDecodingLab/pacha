"""The contract binding of begin_dataset_version: a practitioner begins an extension of a version.

The cloud store accepts each act at once here, so the record of the begun version arrives and counts
before the call returns.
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


def _plain(world: ModelsWorld) -> Arguments:
    parent = generate(world, content=scope())
    return {"member": PRACTITIONER, "parent": parent, "retraining_request": None}


def _begun(world: ModelsWorld, args: Arguments) -> bool:
    rows = world.rows(
        "SELECT author, parent_version, retraining_request, began_at FROM begun_version"
    )
    ((author, parent, request, began_at),) = rows
    return (
        author == str(args["member"])
        and parent == str(args["parent"])
        and request is None
        and str(began_at) <= world.clock.now().isoformat()
    )


open_world = opener(
    Binding(
        plain=_plain,
        meets={
            "P1": is_practitioner,
            "P2": lambda world, args: version_exists(world, args, "parent"),
            "P3": asks_for_no_request,
        },
        holds={"Q1": _begun},
        accepting=True,
    )
)
