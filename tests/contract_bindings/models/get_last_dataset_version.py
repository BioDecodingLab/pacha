"""The contract binding of get_last_dataset_version: the newest version of a line, summarised."""

from tests.contract_bindings.models.reads import (
    Arguments,
    Arrangement,
    QueryBinding,
    opener,
    person_exists,
)
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.version_scene import LINE, expected_summary, version_scene


def _plain(world: ModelsWorld) -> Arrangement:
    scene = version_scene(world)
    return Arrangement({"member": PRACTITIONER, "line_name": LINE}, expected_summary(world, scene))


def _line_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: a line has the name."""
    return bool(world.rows("SELECT 1 FROM line_of_versions WHERE name = ?", arguments["line_name"]))


open_world = opener(QueryBinding(plain=_plain, meets={"P1": person_exists, "P2": _line_exists}))
