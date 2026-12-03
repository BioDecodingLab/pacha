"""The contract binding of get_weights_room: 224 MB of weights for 150 MB of free room."""

from pacha.shared_kernel.dtos import WeightsRoom
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.model_reads import to_import
from tests.support.models import MB, PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    world.source.sizes["SpeciesNet"] = 224 * MB
    world.room.free = 150 * MB
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "model_to_import": to_import("SpeciesNet", version="v4"),
    }
    return Arrangement(arguments, WeightsRoom(weights_size=224.0, free_room=150.0))


open_world = opener(QueryBinding(plain=_plain))
