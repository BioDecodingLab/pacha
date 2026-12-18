"""The contract binding of get_export_preview: an internal package of references of the season.

The season holds two deployments and five media that a package may name, with a sixth medium in
«Papelera». Its readable fields hold two that are not Final, one coordinators' field and the two
stations' exact places, which the preview counts as left out (UC-11 main.2).
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

from pacha.shared_kernel.dtos import ExportPreview, ExportRequest
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    ExportLeftOutReason,
    SamplingDesign,
)
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON


def _plain(world: PublicationWorld) -> Arguments:
    world.season()
    world.arrange_export()
    return {"coordinator": world.coordinator, "request": world.request()}


def _request(args: Arguments) -> ExportRequest:
    request = args["request"]
    assert isinstance(request, ExportRequest)  # The arranger builds it.
    return request


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world
    assert isinstance(result, ExportPreview)  # The test checks the type before it asks.
    (package,) = result.packages
    left_out = {item.reason: item.count for item in result.left_out}
    return (
        result.evidence_level is _request(args).evidence_level is EvidenceLevel.FINAL_FIELDS
        and package.design is SamplingDesign.SIMPLE_RANDOM
        and package.deployments == 2
        and package.media == 5
        and package.individuals == 1
        and package.species == ("Tapirus", "Tapirus pinchaque")
        and left_out
        == {
            ExportLeftOutReason.EXACT_COORDINATES: 2,
            ExportLeftOutReason.FIELD_BELOW_EVIDENCE_LEVEL: 2,
            ExportLeftOutReason.RESTRICTED_FIELD: 1,
            ExportLeftOutReason.MEDIUM_IN_PAPELERA_OR_ERASED: 1,
        }
        and not result.package_marks
        and SEASON.survey is not None
    )


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
            "P3": lambda world, args: (
                world.survey_exists(SEASON.survey) and _request(args).earlier_package is None
            ),
            "P4": lambda _, args: not _request(args).people_files,
        },
        result=_holds,
    )
)
