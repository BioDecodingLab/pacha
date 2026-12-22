"""The contract binding of get_dataset_version_listing: versions in use, and the count left out."""

from pacha.shared_kernel.dtos import DatasetVersionListing
from tests.contract_bindings.models.reads import Arguments, Arrangement, QueryBinding, opener
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.version_scene import expected_report, version_scene


def _plain(world: ModelsWorld) -> Arrangement:
    scene = version_scene(world)
    listing = DatasetVersionListing(
        versions=(expected_report(world, scene, scene.second),), versions_left_out=1
    )
    return Arrangement(
        {"member": PRACTITIONER, "survey": None, "period": None, "target_field": None}, listing
    )


def _practitioner_or_coordinator(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P1: the person holds the ML practitioner or the coordinator role."""
    return world.holds_role(arguments["member"], "MLPractitioner", "Coordinator")


def _asks_for_no_survey(_world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: the call names no survey, so none can be missing."""
    return arguments["survey"] is None


def _asks_for_no_field(_world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P3: the call names no target field, so none can be missing."""
    return arguments["target_field"] is None


MEETS = {
    "P1": _practitioner_or_coordinator,
    "P2": _asks_for_no_survey,
    "P3": _asks_for_no_field,
}
"""The readings of the three preconditions that both lists of versions share (UC-38)."""
open_world = opener(QueryBinding(plain=_plain, meets=MEETS))
