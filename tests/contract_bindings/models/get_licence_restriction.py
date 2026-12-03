"""The contract binding of get_licence_restriction: a licence that forbids commercial use."""

from pacha.shared_kernel.enumerations import LicenceRestriction
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.models import PRACTITIONER, ModelsWorld


def _plain(world: ModelsWorld) -> Arrangement:
    del world  # The licence text alone decides the result (D-849).
    arguments = {"ml_practitioner": PRACTITIONER, "licence": "CC BY-NC 4.0"}
    return Arrangement(arguments, {LicenceRestriction.FORBIDS_COMMERCIAL_USE})


open_world = opener(QueryBinding(plain=_plain))
