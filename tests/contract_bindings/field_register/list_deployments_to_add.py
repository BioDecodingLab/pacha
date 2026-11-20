"""The contract binding of list_deployments_to_add: the list narrowed to «Wet season 2026».

«Dry season 2026» may add both deployments of the scene, and the narrowing keeps only CAM 208's,
which counts its nights of 2026; CAM 207's belongs to «Monitoring 2026» alone (UC-35 V3.1).
"""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import DeploymentFilter, DeploymentToAdd
from tests.contract_bindings.field_register.queries import (
    OPEN_NIGHTS,
    QueryBinding,
    query_opener,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import new_survey, scene
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    arranged = scene(world)
    # A third survey groups neither deployment, so only the filter keeps CAM 207's out (D-611).
    target = new_survey(world, "Dry season 2026")
    narrowed = DeploymentFilter(
        survey=arranged.other, camera=None, state=None, period=None, purposes=frozenset()
    )
    return {"coordinator": COORDINATOR, "survey": target, "filter": narrowed}


def _offers_the_other_deployment(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, DeploymentToAdd)]
    return [item.nights_counted for item in items] == [OPEN_NIGHTS] and all(
        item.code.startswith("ST23") for item in items
    )


def _filter_names_existing(world: RegisterWorld, args: Arguments) -> bool:
    narrowed = args["filter"]
    assert isinstance(narrowed, DeploymentFilter)
    return survey_exists(world, narrowed.survey)


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"], deleted=False),
            "P3": _filter_names_existing,
        },
        result=_offers_the_other_deployment,
    )
)
