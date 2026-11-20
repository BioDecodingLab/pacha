"""The contract binding of list_survey_restore_conflicts: «Pilot 2024», whose name is taken.

Its first proposed name is taken too, so PACHA proposes the next free one (UC-35 V2.2, D-674).
"""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import SurveyRestoreConflict
from pacha.shared_kernel.enumerations import RestoreConflictKind
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    query_opener,
    returns,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import deleted, new_survey
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    survey = deleted(world, "Pilot 2024")
    new_survey(world, "Pilot 2024")
    new_survey(world, "Pilot 2024 (restaurada)")
    return {"coordinator": COORDINATOR, "survey": survey}


_EXPECTED = SurveyRestoreConflict(
    kind=RestoreConflictKind.NAME_TAKEN,
    proposed_name="Pilot 2024 (restaurada 2)",
    resolvable=True,
)

open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"], deleted=True),
        },
        result=returns([_EXPECTED]),
    )
)
