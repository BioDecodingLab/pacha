"""A species job with its models, which the contract and unit tests of UC-26's queries read."""

import dataclasses

from pacha.shared_kernel.identifiers import ModelId
from tests.support.comparison import accept
from tests.support.models import EXPERT, OBSERVATION_TYPE, SPECIES, ModelsWorld


@dataclasses.dataclass(frozen=True)
class ComparisonScene:
    """A species job with its models, which the queries of UC-26 read.

    Attributes:
        detector: MegaDetector v6, current for the observation type at its default of 0.2.
        current: The species model in use, set by the expert through the service.
        candidate: An accepted species model beside it.
        untested: An untested public species model.
    """

    detector: ModelId
    current: ModelId
    candidate: ModelId
    untested: ModelId


def species_scene(world: ModelsWorld) -> ComparisonScene:
    """Arrange a current detector and species model, an accepted and an untested one."""
    detector = world.detector()
    current = world.classifier(detector)
    candidate = world.classifier(detector, name="PACHA-Valle")
    untested = world.classifier(detector, name="DeepFaune")
    world.service.set_current_model(EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False)
    world.service.set_current_model(EXPERT, SPECIES, current, warning_confirmed=False)
    accept(world, candidate)
    return ComparisonScene(detector, current, candidate, untested)
