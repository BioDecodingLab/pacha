"""The contract binding of get_survey_restore_undo_preview: «Pilot 2024», just restored.

The survey came back under the name «Pilot 2024 (restored)», with no deployment and nothing
recorded since, so the undo is free (UC-35 V2.4a).
"""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import SurveyRestoreUndoPreview
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    query_opener,
    returns,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import restored
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_EXPECTED = SurveyRestoreUndoPreview(
    changes=(
        "deleted_again",
        "name_returns:Pilot 2024",
        "deployments_stop_counting:0",
        "trap_nights_stop_counting:0",
    ),
    blocked_by=None,
)


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "survey": restored(world)}


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"], deleted=False),
        },
        result=returns(_EXPECTED),
    )
)
