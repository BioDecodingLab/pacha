"""The contract binding of list_comparison_candidates: one candidate."""

from pacha.shared_kernel.dtos import ModelOffer
from tests.contract_bindings.models.comparison import is_expert
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    candidate = species_scene(world).candidate
    expected = [ModelOffer(model=candidate, model_size="MDV6-mit-yolov9-c")]
    return Arrangement({"expert": EXPERT}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert}))
