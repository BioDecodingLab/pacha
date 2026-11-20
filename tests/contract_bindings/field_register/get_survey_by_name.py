"""The contract binding of get_survey_by_name: the coordinator finds «Monitoring 2026»."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.field_register.tables import SurveyRow
from pacha.shared_kernel.dtos import SurveyDetail
from pacha.shared_kernel.enumerations import SurveyState
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.surveys import NAME, TYPED, scene
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, HERE, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    scene(world)
    return {"coordinator": COORDINATOR, "name": NAME}


def _named(world: RegisterWorld, args: Arguments) -> bool:
    live = world.rows(SurveyRow, SurveyRow.name == args["name"], SurveyRow.deleted_at.is_null())
    return len(live) == 1


def _shows_the_exact_survey(world: RegisterWorld, args: Arguments, result: object) -> bool:
    assert isinstance(result, SurveyDetail)
    assert result.area is not None
    (row,) = world.rows(SurveyRow, SurveyRow.name == args["name"])
    return (
        str(result.survey) == row.id
        and result.state is SurveyState.LIVE
        # One station makes a rectangle whose two corners are the same place (C4.area).
        and result.area.positions == (HERE, HERE)
        and result.area.precision == 0.0
        and [view.name for view in result.contributors] == [TYPED.typed_name]
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _named},
        result=_shows_the_exact_survey,
    )
)
