"""The contract binding of delete_retired_weight_files: the uploader removes a retired file.

An expert, whose account may not delete files, retired the weights of a Rejected MegaDetector.
The file stays in the cloud store until the practitioner's PACHA runs (UC-27 V2).
"""

from pacha.shared_kernel.enumerations import ModelState
from tests.contract_bindings.models.table import Arguments, Binding, opener
from tests.support.models import EXPERT, PRACTITIONER, ModelsWorld


def _retired(world: ModelsWorld) -> Arguments:
    model = world.detector()
    world.set_state(model, ModelState.REJECTED)
    world.service.delete_model_weights(EXPERT, model)
    world.arrive()
    return {"member": PRACTITIONER}


open_world = opener(
    Binding(
        plain=_retired,
        meets={
            "P1": lambda world, args: args["member"] in world.people,
            "P2": lambda world, args: args["member"] in world.cloud.deleters,
        },
        holds={
            "Q1": lambda world, _args: (
                world.rows("SELECT deleted_by FROM file_deleted_for_good") == [(str(PRACTITIONER),)]
                and not world.cloud.files
            ),
        },
    )
)
