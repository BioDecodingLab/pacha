"""The contract binding of undo_survey_restore: «Pilot 2024», restored a day after its deletion.

The survey was deleted on 19 October 2026, and a new survey took its name a day later, so the
restore gave it the name «Pilot 2024 (restored)». A deployment added to it after the restore
blocks the undo (UC-35 V2.4).
"""

from pacha.shared_kernel.files import to_column
from tests.contract_bindings.field_register.surveys import (
    changes,
    new_survey,
    restored,
    survey_of,
    survey_row,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "survey": restored(world)}


def _added_since(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    other = new_survey(world, "Wet season 2026")
    deployment = world.deployment(world.camera("CAM 209"), frozenset({other}))
    added = changes(deployments_to_add=frozenset({deployment}))
    world.service.update_survey(COORDINATOR, survey_of(arguments), added, warning_confirmed=False)
    return arguments


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _added_since},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_row(world, survey_of(args)).deleted_at is None,
            "P3": lambda world, args: survey_row(world, survey_of(args)).last_restore is not None,
        },
        holds={
            "Q1": lambda world, args: (
                survey_row(world, survey_of(args)).deleted_at == to_column(NOW)
            ),
            "Q2": lambda world, args: survey_row(world, survey_of(args)).name == "Pilot 2024",
        },
    )
)
