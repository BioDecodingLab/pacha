"""The contract binding of list_unmatched_categories: a model that names the northern pudú."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding, job_exists, opener
from tests.support.model_reads import to_import
from tests.support.models import OBSERVATION_TYPE, PRACTITIONER, ModelsWorld

_PUDU = "Pudu mephistophiles"


def _plain(world: ModelsWorld) -> Arrangement:
    world.source.categories["Lab-Valle"] = ("animal", _PUDU, "person")
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "model_to_import": to_import("Lab-Valle", version="1.2"),
        "job": OBSERVATION_TYPE,
    }
    return Arrangement(arguments, [_PUDU])


open_world = opener(QueryBinding(plain=_plain, meets={"P2": job_exists}))
