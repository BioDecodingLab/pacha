"""The contract binding of list_model_uses: a detector that each kind of use keeps."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.contract_bindings.models.table import model_exists
from tests.support.model_reads import uses_scene
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = uses_scene(world)
    arguments = {"ml_practitioner": PRACTITIONER, "model": scene.detector}
    return Arrangement(arguments, scene.expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P2": model_exists}))
