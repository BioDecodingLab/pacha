"""The contract binding of get_survey_deletion_warning: CAM 207's deployment counts elsewhere.

The deployment of «Monitoring 2026» also belongs to «Wet season 2026», where it counts its nights
of 2026 (UC-35 E2.1, D-609).
"""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import SurveyDeletionWarning
from tests.contract_bindings.field_register.queries import (
    OPEN_NIGHTS,
    QueryBinding,
    query_opener,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import changes, scene
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    arranged = scene(world)
    added = changes(deployments_to_add=frozenset({arranged.grouped}))
    world.service.update_survey(COORDINATOR, arranged.other, added, warning_confirmed=True)
    return {"coordinator": COORDINATOR, "survey": arranged.survey}


def _names_the_other_survey(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected warning.
    assert isinstance(result, SurveyDeletionWarning)
    shared = [(item.other_survey, item.nights) for item in result.counted_elsewhere]
    return result.deployments == 1 and shared == [("Wet season 2026", OPEN_NIGHTS)]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"], deleted=False),
        },
        result=_names_the_other_survey,
    )
)
