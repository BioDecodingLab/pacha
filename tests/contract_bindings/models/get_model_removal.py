"""The contract binding of get_model_removal: MegaDetector v6 large, deleted a week after import.

The cloud store accepts each act at once here, so the removal counts when the arrangement ends,
the weights file leaves, and the result still shows the 610 MB that the record of its removal
kept (UC-28 V1.2, D-895).
"""

from pacha.shared_kernel.dtos import ModelRemoval
from tests.contract_bindings.models.reads import Arguments, Arrangement, QueryBinding, opener
from tests.support.model_reads import LARGE_SIZE
from tests.support.models import MB, PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    world.source.sizes["MegaDetector large"] = 610 * MB
    model = world.detector("MegaDetector large", size=LARGE_SIZE)
    world.service.delete_model(PRACTITIONER, model)
    expected = ModelRemoval(
        model_name="MegaDetector large",
        model_version="v6",
        model_size=LARGE_SIZE,
        weights_size=610.0,
    )
    return Arrangement({"ml_practitioner": PRACTITIONER, "model": model}, expected)


def _model_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: the model still has its row after its removal counted."""
    return bool(world.rows("SELECT 1 FROM model WHERE id = ?", str(arguments["model"])))


def _removal_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P3: the record of removal exists and counts."""
    found = world.rows(
        "SELECT 1 FROM model_removal WHERE model = ? AND counted", str(arguments["model"])
    )
    return bool(found)


open_world = opener(
    QueryBinding(plain=_plain, meets={"P2": _model_exists, "P3": _removal_exists}),
    accepting=True,
)
