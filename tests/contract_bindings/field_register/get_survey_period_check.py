"""Contract binding of get_survey_period_check: three nights before the survey (UC-13 E5)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import Period, SurveyPeriod, SurveyPeriodCheck
from pacha.shared_kernel.identifiers import SurveyId
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, survey_exists
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_ZONE = dt.timezone(dt.timedelta(hours=-5))
_START = dt.datetime(2025, 12, 29, 9, 30, tzinfo=_ZONE)
_END = dt.datetime(2026, 1, 3, 9, 30, tzinfo=_ZONE)


def _call(world: RegisterWorld) -> Arguments:
    survey = world.survey()
    return {"coordinator": COORDINATOR, "start": _START, "end": _END, "surveys": {survey}}


def _every_survey_exists(world: RegisterWorld, args: Arguments) -> bool:
    surveys = args["surveys"]
    assert isinstance(surveys, set)  # Every arrangement passes a set of surveys.
    return all(survey_exists(world, survey) for survey in surveys)


def _the_period_and_the_nights_outside(
    world: RegisterWorld, args: Arguments, result: object
) -> bool:
    surveys = args["surveys"]
    assert isinstance(surveys, set)
    (survey,) = surveys
    expected = SurveyPeriodCheck(
        survey_periods=(
            SurveyPeriod(
                survey=SurveyId(survey),
                survey_name="Monitoring 2026",
                period=Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)),
            ),
        ),
        nights_outside_all_surveys=3,
    )
    del world  # The scene fixes the expected check.
    return result == expected


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _every_survey_exists},
        result=_the_period_and_the_nights_outside,
    )
)
