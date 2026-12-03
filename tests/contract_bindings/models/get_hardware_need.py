"""The contract binding of get_hardware_need: a size for a GPU, nearly three times slower here."""

from pacha.shared_kernel.dtos import HardwareNeed
from pacha.shared_kernel.enumerations import Hardware
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.model_reads import LARGE_SIZE, to_import
from tests.support.models import PRACTITIONER, ModelsWorld

_NEED = HardwareNeed(hardware=Hardware.GPU, slowdown=2.9)


def _plain(world: ModelsWorld) -> Arrangement:
    world.hardware.needs[LARGE_SIZE] = _NEED
    arguments = {"ml_practitioner": PRACTITIONER, "model_to_import": to_import(size=LARGE_SIZE)}
    return Arrangement(arguments, _NEED)


open_world = opener(QueryBinding(plain=_plain))
