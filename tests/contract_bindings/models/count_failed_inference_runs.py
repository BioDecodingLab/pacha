"""The contract binding of count_failed_inference_runs: the one failed run of the scene."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    coverage_exists,
    is_member,
    model_exists,
    run_scene,
    scene_opener,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    run_scene(world)
    return Arrangement({"member": PRACTITIONER, "covered": None, "model": None, "period": None}, 1)


open_world = scene_opener(
    QueryBinding(plain=_plain, meets={"P1": is_member, "P2": coverage_exists, "P3": model_exists})
)
