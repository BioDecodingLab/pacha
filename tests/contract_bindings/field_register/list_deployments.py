"""Contract binding of list_deployments: one deployment, as an annotator reads it."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.field_register.camera_views import code_only_place
from pacha.shared_kernel.dtos import DeploymentFilter, DeploymentSummary
from pacha.shared_kernel.enumerations import DeploymentState
from tests.contract_bindings.field_register.queries import (
    OPEN_NIGHTS,
    QueryBinding,
    member_exists,
    query_opener,
    survey_exists,
)
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import ANNOTATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    survey = placed(world).survey
    filter_ = DeploymentFilter(
        survey=survey, camera=None, state=None, period=None, purposes=frozenset()
    )
    return {"member": ANNOTATOR, "filter": filter_}


def _filter_survey_exists(world: RegisterWorld, args: Arguments) -> bool:
    filter_ = args["filter"]
    assert isinstance(filter_, DeploymentFilter)  # Every arrangement passes a filter.
    return filter_.survey is not None and survey_exists(world, filter_.survey)


def _one_deployment_by_its_code(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [x for x in result if isinstance(x, DeploymentSummary)]
    return [(x.place, x.start, x.end, x.state, x.trap_nights) for x in items] == [
        (code_only_place("ST22"), PLACED, None, DeploymentState.ACTIVE, OPEN_NIGHTS)
    ]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": member_exists, "P2": _filter_survey_exists},
        result=_one_deployment_by_its_code,
    )
)
