"""The contract binding of list_coordinate_problems: a longitude without its sign (UC-13 E4)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import CoordinateProblem, Position
from pacha.shared_kernel.enumerations import CoordinateProblemKind
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, survey_exists
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, HERE, RegisterWorld

_WITHOUT_ITS_SIGN = Position(latitude=HERE.latitude, longitude=-HERE.longitude)


def _call(world: RegisterWorld) -> Arguments:
    survey = placed(world).survey
    return {"coordinator": COORDINATOR, "coordinates": _WITHOUT_ITS_SIGN, "surveys": {survey}}


def _every_survey_exists(world: RegisterWorld, args: Arguments) -> bool:
    surveys = args["surveys"]
    assert isinstance(surveys, set)  # Every arrangement passes a set of surveys.
    return all(survey_exists(world, survey) for survey in surveys)


def _far_with_its_distance(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected problem.
    expected = CoordinateProblem(
        kind=CoordinateProblemKind.FAR_FROM_OTHER_DEPLOYMENTS,
        distance=distance_km(_WITHOUT_ITS_SIGN, HERE),
    )
    return result == [expected]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _every_survey_exists},
        result=_far_with_its_distance,
    )
)
