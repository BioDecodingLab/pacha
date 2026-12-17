"""The contract binding of list_registered_models: a model in each state, one trained here."""

from tests.contract_bindings.models.reads import Arguments, Arrangement, QueryBinding, opener
from tests.support.model_listing import listing_scene
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    scene = listing_scene(world)
    return Arrangement({"member": PRACTITIONER}, scene.expected)


def _is_expert_or_practitioner(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P1: the person holds the expert or the ML practitioner role."""
    return world.holds_role(arguments["member"], "Expert", "MLPractitioner")


open_world = opener(QueryBinding(plain=_plain, meets={"P1": _is_expert_or_practitioner}))
