"""The arrangements and readings that the tests of the model choices of UC-26 share."""

from pacha.models.setting_rows import SettingReads
from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.identifiers import DetectorId, ModelId, ObservationFieldId
from tests.support.models import COLLEAGUE, EXPERT, SPECIES, ModelsWorld


def accepted_species_model(world: ModelsWorld, detector: ModelId, name: str) -> ModelId:
    """Import a species classifier and give it the Accepted state that an acceptance gives.

    Args:
        world: The world of the test.
        detector: The detector whose boxes the classifier reads.
        name: The model's name, which tells it from the other classifiers.

    Returns:
        The classifier.
    """
    model = world.classifier(detector, name)
    world.set_state(model, ModelState.ACCEPTED)
    return model


def species_in_use(world: ModelsWorld) -> tuple[ModelId, ModelId]:
    """Make a detector and a species classifier current, through the service.

    Args:
        world: The world of the test.

    Returns:
        The detector and the current species model.
    """
    detector = world.detector()
    species = world.classifier(detector)
    world.service.set_current_model(EXPERT, SPECIES, species, warning_confirmed=False)
    return detector, species


def colleague_compares_first(world: ModelsWorld) -> ModelId:
    """Open the choice as one expert, and let another set a comparison model meanwhile (UC-26 E6).

    Args:
        world: The world of the test.

    Returns:
        The model that the expert now wants to compare, which the other expert did not set.
    """
    detector, _ = species_in_use(world)
    theirs = accepted_species_model(world, detector, "SpeciesNet theirs")
    mine = accepted_species_model(world, detector, "SpeciesNet mine")
    world.service.post_choice_notice(EXPERT, SPECIES)
    world.service.set_comparison_model(COLLEAGUE, theirs)
    return mine


def thresholded(world: ModelsWorld, detector: ModelId) -> ModelId:
    """Type a threshold for a detector with no default, as UC-26 asks before it becomes current.

    Args:
        world: The world of the test.
        detector: The detector.

    Returns:
        The detector.
    """
    world.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.3)
    return detector


def current_of(world: ModelsWorld, job: ObservationFieldId) -> ModelId | None:
    """Give the current model of a job, as the module's file holds it.

    Args:
        world: The world of the test.
        job: The job.

    Returns:
        The model, or None.
    """
    return SettingReads(world.own).choice_of(job).current


def comparison_of(world: ModelsWorld) -> ModelId | None:
    """Give the comparison model of the species job.

    Args:
        world: The world of the test.

    Returns:
        The model, or None when the slot is empty.
    """
    return SettingReads(world.own).choice_of(SPECIES).comparison


def threshold_of(world: ModelsWorld, detector: ModelId) -> object:
    """Give the threshold that the detector's row holds.

    Args:
        world: The world of the test.
        detector: The detector.

    Returns:
        The threshold, or None when no record set one.
    """
    ((threshold,),) = world.rows(
        "SELECT detection_threshold FROM detector WHERE id = ?", str(detector)
    )
    return threshold
