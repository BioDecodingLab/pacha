"""The contract binding of get_sequences_without_result: a scope with two uncovered sequences."""

from tests.contract_bindings.models.reads import Arguments, Arrangement, QueryBinding, opener
from tests.support.models import EXPERT, ModelsWorld
from tests.support.result_scene import NOBODY, result_scene


def _plain(world: ModelsWorld) -> Arrangement:
    scene = result_scene(world)
    return Arrangement({"expert": EXPERT, "scope": NOBODY}, scene.without)


def _is_expert(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P1: the person holds the expert role."""
    return world.holds_role(arguments["expert"], "Expert")


def _names_exist(_world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: the scope names no survey, station or deployment, so none can be missing."""
    scope = arguments["scope"]
    return scope == NOBODY


open_world = opener(QueryBinding(plain=_plain, meets={"P1": _is_expert, "P2": _names_exist}))
