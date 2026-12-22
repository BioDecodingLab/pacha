"""The contract binding of get_inference_run: the summary of the run that works."""

from pacha.shared_kernel.enumerations import InferenceRunState
from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    is_member,
    run_is_known,
    run_scene,
    scene_opener,
    summary_of,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    return Arrangement(
        {"member": PRACTITIONER, "inference_run": scene.running},
        summary_of(scene, scene.running, InferenceRunState.RUNNING, None),
    )


open_world = scene_opener(QueryBinding(plain=_plain, meets={"P1": is_member, "P2": run_is_known}))
