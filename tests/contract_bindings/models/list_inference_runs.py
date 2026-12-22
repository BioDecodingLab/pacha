"""The contract binding of list_inference_runs: the listed runs of the scene that did not fail."""

# pylint: disable=duplicate-code  # Every binding declares its clauses in the same shape.

from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    coverage_exists,
    is_member,
    model_exists,
    rows_of,
    run_scene,
    scene_opener,
)
from tests.support.models import KEY, PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    arguments = {
        "member": PRACTITIONER,
        "this_computer": KEY,
        "covered": None,
        "model": None,
        "period": None,
        "failed_included": False,
    }
    return Arrangement(arguments, rows_of(scene))


open_world = scene_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": is_member,
            "P2": lambda _world, arguments: arguments["this_computer"] == KEY,
            "P3": coverage_exists,
            "P4": model_exists,
        },
    )
)
