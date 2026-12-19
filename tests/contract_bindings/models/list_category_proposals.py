"""The contract binding of list_category_proposals: two thin categories that merge into a genus."""

from tests.contract_bindings.models.get_dataset_preview import _names_exist
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener, person_exists
from tests.support.datasets import request
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.preview_scene import expected_proposals, preview_content, the_draft


def _plain(world: ModelsWorld) -> Arrangement:
    content = preview_content()
    world.sources.content = content
    return Arrangement(
        {"member": PRACTITIONER, "request": request()}, expected_proposals(the_draft(content))
    )


open_world = opener(QueryBinding(plain=_plain, meets={"P1": person_exists, "P2": _names_exist}))
