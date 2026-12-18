"""The contract binding of get_default_licences: the founder keeps CC BY 4.0 and CC BY-NC 4.0.

The cloud store accepts each act at once, so the licence record counts before the query reads it
(UC-11 V4.2, D-370).
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

from pacha.shared_kernel.dtos import DefaultLicences
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.publication import PublicationWorld

_DATA = "CC BY 4.0"
_MEDIA = "CC BY-NC 4.0"


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world, args
    return result == DefaultLicences(data_licence=_DATA, media_licence=_MEDIA)


def _plain(world: PublicationWorld) -> Arguments:
    world.service.set_default_licences(world.coordinator, _DATA, _MEDIA)
    return {"coordinator": world.coordinator}


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
        },
        result=_holds,
        accepting=True,
    )
)
