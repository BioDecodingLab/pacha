"""The contract binding of set_default_licences: the founder sets CC BY 4.0 and CC BY-NC 4.0.

The cloud store accepts each act at once here, so the licence record arrives and counts before
the call returns, and Synchronisation's subscriber has set both licences of the organisation when
the postconditions are read (UC-11 V4.2, D-370).
"""

from pacha.shared_kernel.enumerations import Role
from tests.contract_bindings.publication.table import Arguments, Binding, opener
from tests.support.publication import PublicationWorld

DATA_LICENCE = "CC BY 4.0"
MEDIA_LICENCE = "CC BY-NC 4.0"


def _plain(world: PublicationWorld) -> Arguments:
    return {
        "coordinator": world.coordinator,
        "default_data_licence": DATA_LICENCE,
        "default_media_licence": MEDIA_LICENCE,
    }


open_world = opener(
    Binding(
        plain=_plain,
        meets={
            "P1": lambda world, args: world.exists(args["coordinator"]),
            "P2": lambda world, args: world.holds_role(args["coordinator"], Role.COORDINATOR),
        },
        holds={
            "Q1": lambda world, args: world.licences().data_licence == args["default_data_licence"],
            "Q2": lambda world, args: (
                world.licences().media_licence == args["default_media_licence"]
            ),
        },
        accepting=True,
    )
)
