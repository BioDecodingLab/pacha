"""The contract binding of get_model_state_notice: a Registered model."""

from pacha.shared_kernel.dtos import ModelStateNotice
from pacha.shared_kernel.enumerations import ModelState
from tests.contract_bindings.models.comparison import model_exists
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener, person_exists
from tests.support.comparison_scene import species_scene
from tests.support.models import EXPERT, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    model = species_scene(world).untested
    expected = ModelStateNotice(
        model=model, state=ModelState.REGISTERED, weights_deleted=False, imported_public=True
    )
    return Arrangement({"member": EXPERT, "model": model}, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": person_exists, "P2": model_exists}))
