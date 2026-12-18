"""The contract binding of list_export_problems: a request without a title.

The metadata check names the missing title before any file is built (UC-11 E4.1). A refused
export and a stopped one are the cases of tests/integration/publication/test_export_problems.py.
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

from pacha.shared_kernel.dtos import ExportProblem, ExportRequest
from pacha.shared_kernel.enumerations import ExportProblemKind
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
    return {"coordinator": world.coordinator, "request": world.request(title="")}


def _request(args: Arguments) -> ExportRequest:
    request = args["request"]
    assert isinstance(request, ExportRequest)  # The arranger builds it.
    return request


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world, args
    assert isinstance(result, list)  # The test checks the type before it asks.
    return result == [
        ExportProblem(
            kind=ExportProblemKind.METADATA_INCOMPLETE,
            file="datapackage.json",
            field="title",
            message="the package has no title",
        )
    ]


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
            "P3": lambda world, args: (
                world.survey_exists(SEASON.survey) and _request(args).earlier_package is None
            ),
            "P4": lambda _, args: not _request(args).title,
        },
        result=_holds,
    )
)
