"""The contract binding of list_active_inference_runs: the runs that have not ended."""

from pacha.shared_kernel.enumerations import InferenceRunState
from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    is_member,
    run_scene,
    scene_opener,
    summary_of,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    return Arrangement(
        {"member": PRACTITIONER},
        [
            summary_of(scene, scene.running, InferenceRunState.RUNNING, None),
            summary_of(scene, scene.sent_out, InferenceRunState.OUT_ON_AN_HPC, PRACTITIONER),
        ],
    )


open_world = scene_opener(
    QueryBinding(plain=_plain, meets={"P1": is_member, "P2": lambda _world, _arguments: True})
)
