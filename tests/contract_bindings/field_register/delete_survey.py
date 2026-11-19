"""The contract binding of delete_survey: «Monitoring 2026», which groups one deployment."""

from pacha.shared_kernel.files import to_column
from tests.contract_bindings.field_register.surveys import scene, survey_of, survey_row
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld


def _call(world: RegisterWorld, *, confirmed: bool = True) -> Arguments:
    return {
        "coordinator": COORDINATOR,
        "survey": scene(world).survey,
        "warning_confirmed": confirmed,
    }


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": lambda world: _call(world, confirmed=False)},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_row(world, survey_of(args)).deleted_at is None,
        },
        holds={
            "Q1": lambda world, args: (
                survey_row(world, survey_of(args)).deleted_at == to_column(NOW)
            ),
        },
    )
)
