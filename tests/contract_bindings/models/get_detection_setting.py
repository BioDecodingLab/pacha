"""The contract binding of get_detection_setting: a typed threshold."""

from pacha.shared_kernel.dtos import DetectionSetting
from pacha.shared_kernel.identifiers import DetectorId
from tests.contract_bindings.models.comparison import is_detector, is_expert
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    detector = DetectorId(species_scene(world).detector)
    at = world.clock.now()
    world.service.set_detection_threshold(EXPERT, detector, 0.15)
    expected = DetectionSetting(
        detector=detector, detection_threshold=0.15, set_by=EXPERT, set_at=at
    )
    return Arrangement({"expert": EXPERT, "detector": detector}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": is_expert, "P2": is_detector}))
