"""The contract binding of list_public_models: a table of two sources, given out of order."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.model_files import public_row
from tests.support.models import PRACTITIONER, ModelsWorld

# Each pair of neighbours differs first in another text, and the texts after it would give the
# opposite order: the source beats the name («Zeta» comes after «Alpha»), the name beats the
# version, and the version beats the size, which alone parts the last pair.
_LISTED = (
    public_row("Another Invented Source", "Zeta Classifier", "v1", "compact"),
    public_row("Invented Wildlife Lab", "Alpha Detector", "v2", "compact"),
    public_row("Invented Wildlife Lab", "Beta Detector", "v1", "large"),
    public_row("Invented Wildlife Lab", "Beta Detector", "v2", "compact"),
    public_row("Invented Wildlife Lab", "Beta Detector", "v2", "large"),
)


def _plain(world: ModelsWorld) -> Arrangement:
    world.source.public = [_LISTED[index] for index in (4, 1, 0, 3, 2)]
    return Arrangement({"ml_practitioner": PRACTITIONER}, list(_LISTED))


open_world = opener(QueryBinding(plain=_plain))
