"""The contract binding of get_analysis_input_files: detection histories of the mountain tapir.

The species is the season's «Mountain tapir», so the file's name and its script name it (UC-11
V3.1).
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

from pacha.shared_kernel.dtos import AnalysisInputFile, AnalysisInputsRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    AnalysisInputKind,
    AnalysisInputsChoice,
    EvidenceLevel,
)
from pacha.shared_kernel.identifiers import SpeciesId
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.export_scope import SURVEY
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON


def _request(world: PublicationWorld) -> AnalysisInputsRequest:
    return AnalysisInputsRequest(
        scope=ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        kind=AnalysisInputsChoice.DETECTION_HISTORIES,
        species=SpeciesId(SEASON.values["Mountain tapir"]),
        occasion_length=7,
        covariates=frozenset(),
        exact_places=False,
        password=None,
        destination=str(world.out),
    )


def _plain(world: PublicationWorld) -> Arguments:
    world.season()
    return {"coordinator": world.coordinator, "request": _request(world)}


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world, args
    assert isinstance(result, list)  # The test checks the type before it asks.
    (file,) = result
    assert isinstance(file, AnalysisInputFile)  # The test checks each item's type.
    return (
        file.name == "detection-history-tapirus-pinchaque.csv"
        and file.kind is AnalysisInputKind.DETECTION_HISTORY
        and file.evidence_level is EvidenceLevel.FINAL_FIELDS
        and "unmarked" in file.script
    )


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
            "P3": lambda world, args: (
                world.survey_exists(SEASON.survey)
                and isinstance(args["request"], AnalysisInputsRequest)
                and args["request"].species is not None
            ),
        },
        result=_holds,
    )
)
