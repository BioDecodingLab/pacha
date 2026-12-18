"""The contract binding of list_exported_packages: an internal package of the season at a folder.

The binding exports the season through the real destination, so the list reads the sidecar that
the export wrote beside the package (UC-11 main.4, QA-7).
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

from pacha.shared_kernel.dtos import ExportedPackage
from pacha.shared_kernel.enumerations import SamplingDesign
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.publication import PublicationWorld


def _plain(world: PublicationWorld) -> Arguments:
    world.season()
    world.arrange_export()
    world.service.export_package(world.coordinator, world.request())
    return {"coordinator": world.coordinator, "destination": str(world.out)}


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    assert isinstance(result, list)  # The test checks the type before it asks.
    (package,) = result
    assert isinstance(package, ExportedPackage)  # The test checks each item's type.
    return (
        package.name.startswith("highland-survey-2025")
        and (world.out / package.name).is_dir()
        and package
        == ExportedPackage(
            name=package.name,
            design=SamplingDesign.SIMPLE_RANDOM,
            destination=str(args["destination"]),
            validated_against="Camtrap DP 1.0.2",
            locked=False,
        )
    )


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
