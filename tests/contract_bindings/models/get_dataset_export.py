"""The contract binding of get_dataset_export: a version that left media and a field out."""

import datetime as dt

from pacha.models.service import EXPORT_FOLDER
from pacha.shared_kernel.dtos import AbsentMedia, ExportedFolder
from pacha.shared_kernel.enumerations import ExportPart
from tests.contract_bindings.models.reads import Arrangement, QueryBinding, opener, person_exists
from tests.support.datasets import generate, medium_id, scope, version_exists
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.preview_scene import BEHAVIOUR


def _plain(world: ModelsWorld) -> Arrangement:
    version = generate(
        world,
        content=scope(),
        left_out_media=frozenset({medium_id(1, 0), medium_id(2, 0)}),
    )
    # A field that a coordinator marked restricted after the save leaves every export (D-1007), and
    # the media that Media erased or retained leave it too (UC-08 V5).
    world.versions.restricted[BEHAVIOUR] = world.clock.now() + dt.timedelta(days=1)
    world.versions.absent = AbsentMedia(awaiting_restore=0, lost=0, in_bin=(), erased=2, retained=1)
    ((digest,),) = world.rows("SELECT hash FROM dataset_version WHERE id = ?", str(version))
    expected = ExportedFolder(
        folder=f"{EXPORT_FOLDER}/{digest}",
        parts=frozenset(ExportPart),
        media_left_out=2 + 2 + 1,
        dropped_fields=frozenset({BEHAVIOUR}),
    )
    arguments = {"member": PRACTITIONER, "dataset_version": version, "for_publication": False}
    return Arrangement(arguments, expected)


_EXISTS = {
    "P1": person_exists,
    "P2": lambda world, arguments: version_exists(world, arguments, "dataset_version"),
}
open_world = opener(QueryBinding(plain=_plain, meets=_EXISTS))
