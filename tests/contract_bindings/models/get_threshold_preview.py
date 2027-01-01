"""The contract binding of get_threshold_preview: two sequences that move."""

from pacha.shared_kernel.dtos import ThresholdPreview
from pacha.shared_kernel.identifiers import DetectorId
from tests.contract_bindings.models.comparison import is_detector, is_expert
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    detector = species_scene(world).detector
    # At 0.2, MegaDetector's default, 0.17 and 0.16 show nothing; 0.15 shows them.
    world.detector_results.open_with_scores(detector, 0.17, 0.16, 0.9, 0.06)
    expected = ThresholdPreview(
        detector=DetectorId(detector),
        detection_threshold=0.15,
        moving_to_detection=2,
        moving_to_nothing_found=0,
        sequences_with_stored_result=4,
    )
    arguments = {"expert": EXPERT, "detector": DetectorId(detector), "detection_threshold": 0.15}
    return Arrangement(arguments, expected)


def _below_the_stored_scores(world: ModelsWorld) -> Arrangement:
    """Make X1 hold: a threshold below the lowest score that a stored result keeps."""
    detector = DetectorId(species_scene(world).detector)
    arguments = {"expert": EXPERT, "detector": detector, "detection_threshold": 0.02}
    return Arrangement(arguments, None)


open_world = opener(
    QueryBinding(
        plain=_plain,
        meets={"P1": is_expert, "P2": is_detector},
        refuses={"X1": _below_the_stored_scores},
    )
)
