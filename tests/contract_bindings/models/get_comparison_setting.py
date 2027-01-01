"""The contract binding of get_comparison_setting: the comparison set by an expert."""

from pacha.shared_kernel.dtos import ComparisonSetting
from tests.contract_bindings.models.comparison import is_expert
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    at = world.clock.now()
    world.service.set_comparison_model(EXPERT, scene.candidate)
    expected = ComparisonSetting(
        current_species_model=scene.current,
        comparison_model=scene.candidate,
        set_by=EXPERT,
        set_at=at,
    )
    return Arrangement({"expert": EXPERT}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert}))
