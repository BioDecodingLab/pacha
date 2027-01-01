"""The contract binding of get_current_model: the species model that replaced an earlier one."""

from pacha.shared_kernel.dtos import CurrentModelSummary
from tests.contract_bindings.models.reads import (
    Arrangement,
    QueryBinding,
    job_exists,
    opener,
    person_exists,
)
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, SPECIES, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    at = world.clock.now()
    world.service.set_current_model(EXPERT, SPECIES, scene.candidate, warning_confirmed=False)
    expected = CurrentModelSummary(
        job=SPECIES, current=scene.candidate, superseded=scene.current, set_by=EXPERT, set_at=at
    )
    return Arrangement({"member": EXPERT, "job": SPECIES}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": person_exists, "P2": job_exists}))
