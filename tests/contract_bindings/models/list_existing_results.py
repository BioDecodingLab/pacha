"""The contract binding of list_existing_results: the two results of the finished run."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    existing_of,
    is_member,
    request_exists,
    request_of,
    run_scene,
    scene_opener,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    return Arrangement({"member": PRACTITIONER, "request": request_of(scene)}, existing_of(scene))


open_world = scene_opener(QueryBinding(plain=_plain, meets={"P1": is_member, "P2": request_exists}))
