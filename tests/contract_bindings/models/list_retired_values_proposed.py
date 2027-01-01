"""The contract binding of list_retired_values_proposed: one retired value."""

from tests.contract_bindings.models.comparison import is_expert, model_exists
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, NO_SPECIES, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    model = species_scene(world).candidate
    world.fields.retired.add(NO_SPECIES)
    return Arrangement({"expert": EXPERT, "model": model}, {NO_SPECIES})


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": model_exists}))
