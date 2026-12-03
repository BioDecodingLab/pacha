"""The contract binding of list_category_mappings: a detector mapped to the observation types."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.contract_bindings.models.table import model_exists
from tests.support.model_reads import detector_lines
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    arguments = {"ml_practitioner": PRACTITIONER, "model": world.detector()}
    expected = detector_lines()
    return Arrangement(arguments, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P2": model_exists}))
