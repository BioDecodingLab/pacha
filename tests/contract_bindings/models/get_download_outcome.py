"""The contract binding of get_download_outcome: a download that stopped at 140 MB of 224 MB."""

from pacha.shared_kernel.dtos import DownloadOutcome
from pacha.shared_kernel.enumerations import DownloadFault
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener
from tests.support.model_reads import to_import
from tests.support.models import PRACTITIONER, ModelsWorld

_STOPPED = DownloadOutcome(
    download_fault=DownloadFault.DOWNLOAD_FAILED, received=140.0, expected=224.0
)


def _plain(world: ModelsWorld) -> Arrangement:
    world.source.downloads["SpeciesNet"] = _STOPPED
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "model_to_import": to_import("SpeciesNet", version="v4"),
    }
    return Arrangement(arguments, _STOPPED)


open_world = opener(QueryBinding(plain=_plain))
