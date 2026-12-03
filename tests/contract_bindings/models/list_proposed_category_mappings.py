"""The contract binding of list_proposed_category_mappings: a detector's three categories."""

from tests.contract_bindings.models.reads import Arrangement, QueryBinding, job_exists, opener
from tests.support.model_reads import detector_lines, to_import
from tests.support.models import (
    OBSERVATION_TYPE,
    PRACTITIONER,
    ModelsWorld,
)


def _plain(world: ModelsWorld) -> Arrangement:
    del world  # The fakes' default source and fields hold the three categories and their values.
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "model_to_import": to_import(),
        "job": OBSERVATION_TYPE,
    }
    expected = detector_lines()
    return Arrangement(arguments, expected)


open_world = opener(QueryBinding(plain=_plain, meets={"P2": job_exists}))
