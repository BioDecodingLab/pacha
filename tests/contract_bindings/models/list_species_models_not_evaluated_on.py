"""The contract binding of list_species_models_not_evaluated_on: one model."""

from pacha.shared_kernel.identifiers import DetectorId
from tests.contract_bindings.models.comparison import is_detector, is_expert
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = species_scene(world)
    detector = DetectorId(scene.detector)
    return Arrangement({"expert": EXPERT, "detector": detector}, {scene.current})


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": is_detector}))
