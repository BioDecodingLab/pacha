"""The contract binding of get_room_for_run: three media of 1 MB with 2 MB free need two parts."""

from pacha.shared_kernel.dtos import RoomForRun
from tests.contract_bindings.models.reads import Arrangement, QueryBinding
from tests.contract_bindings.models.run_queries import (
    is_member,
    request_exists,
    request_of,
    run_scene,
    scene_opener,
)
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = run_scene(world)
    world.room.free = 2
    return Arrangement(
        {"member": PRACTITIONER, "request": request_of(scene)},
        RoomForRun(media_needed=3.0, room_free=2.0, parts_needed=2),
    )


open_world = scene_opener(QueryBinding(plain=_plain, meets={"P1": is_member, "P2": request_exists}))
