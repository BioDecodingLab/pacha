"""The contract binding of get_next_package_version: version 1.0 of the season's survey is kept."""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

import uuid

from pacha.shared_kernel.identifiers import PublishedPackageId
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.publication import PublicationWorld, arrange_earlier_package

EARLIER = PublishedPackageId(uuid.UUID(int=8000))
"""The published package that the new version names."""


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world, args
    # The line holds 1.0 only, so the next number is 1.1 (UC-11 V2.1).
    return result == "1.1"


def _plain(world: PublicationWorld) -> Arguments:
    world.season()
    arrange_earlier_package(world.files, EARLIER)
    return {"coordinator": world.coordinator, "new_version_of": EARLIER}


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
            "P3": lambda world, args: any(
                str(args["new_version_of"]) == package.id for package in world.packages()
            ),
        },
        result=_holds,
    )
)
