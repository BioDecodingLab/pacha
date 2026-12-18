"""The contract binding of get_card_model_result: a card that a finished run covered in part."""

from tests.contract_bindings.models.reads import (
    Arguments,
    Arrangement,
    QueryBinding,
    opener,
    person_exists,
)
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.result_scene import CARD, result_scene


def _plain(world: ModelsWorld) -> Arrangement:
    scene = result_scene(world)
    return Arrangement({"member": PRACTITIONER, "card": CARD}, scene.result)


def _card_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: Media holds a sequence of the card."""
    return any(found.card == arguments["card"] for found in world.sequence_views.sequences)


open_world = opener(QueryBinding(plain=_plain, meets={"P1": person_exists, "P2": _card_exists}))
