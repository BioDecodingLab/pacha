"""The contract binding of get_inference_job_kit_offer: the kit of the run sent to an HPC."""

from pacha.shared_kernel.dtos import InferenceJobKitOffer
from pacha.shared_kernel.enumerations import InferenceRunState
from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    KIT,
    is_member,
    request_exists,
    request_of,
    run_scene,
    scene_opener,
    summary_of,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    sent = summary_of(scene, scene.sent_out, InferenceRunState.OUT_ON_AN_HPC, PRACTITIONER)
    return Arrangement(
        {"member": PRACTITIONER, "request": request_of(scene)},
        InferenceJobKitOffer(inference_run=sent, job_kit=KIT),
    )


open_world = scene_opener(QueryBinding(plain=_plain, meets={"P1": is_member, "P2": request_exists}))
