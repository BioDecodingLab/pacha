"""The contract binding of list_dataset_versions_no_longer_in_use: the first version, reported."""

from tests.contract_bindings.models.get_dataset_version_listing import MEETS
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.version_scene import expected_report, version_scene


def _plain(world: ModelsWorld) -> Arrangement:
    scene = version_scene(world)
    return Arrangement(
        {"member": PRACTITIONER, "survey": None, "period": None, "target_field": None},
        [expected_report(world, scene, scene.first)],
    )


open_world = opener(QueryBinding(plain=_plain, meets=MEETS))
