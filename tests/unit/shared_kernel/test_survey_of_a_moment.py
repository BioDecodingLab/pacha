"""Unit tests of the rule that gives a moment of a deployment the survey that counts it.

A deployment may belong to several surveys, and each survey counts only the days inside its own
period (A109, D-609). A partition names each batch by the survey of its sequences (D-348), so the
rule decides which survey a batch shows. Every survey and code is invented (D-1082).
"""

import datetime as dt
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import CameraId, StationId, SurveyId
from pacha.shared_kernel.values import DeploymentReading, GroupingSurvey

S26: Final = GroupingSurvey(
    survey=SurveyId(uuid.UUID(int=26)),
    starts=dt.date(2030, 1, 1),
    ends=dt.date(2030, 6, 30),
    deleted=False,
)
"""A survey of the first half of 2030."""

S27: Final = GroupingSurvey(
    survey=SurveyId(uuid.UUID(int=27)),
    starts=dt.date(2030, 7, 1),
    ends=None,
    deleted=False,
)
"""A survey that starts on 1 July 2030 and stays open."""


def _reading(*surveys: GroupingSurvey, offset: dt.timedelta = dt.timedelta(0)) -> DeploymentReading:
    return DeploymentReading(
        surveys=surveys,
        station=StationId(uuid.uuid4()),
        station_code="KUY03",
        camera=CameraId(uuid.uuid4()),
        utc_offset=offset,
    )


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (_utc(2030, 1, 7, 12), S26),
        (_utc(2030, 6, 30, 23, 59), S26),
        (_utc(2030, 7, 1, 0, 0), S27),
        (_utc(2030, 8, 7, 12), S27),
    ],
)
def test_two_surveys_that_split_a_deployment_give_each_moment_the_survey_of_its_day(
    moment: dt.datetime, expected: GroupingSurvey
) -> None:
    reading = _reading(S26, S27)

    survey = reading.survey_at(moment)

    assert survey == expected.survey


def test_the_day_of_a_moment_is_the_day_at_the_place_of_the_deployment() -> None:
    reading = _reading(S26, S27, offset=-dt.timedelta(hours=5))

    # 03:00 in UTC on 1 July is 22:00 on 30 June at a place five hours behind UTC.
    survey = reading.survey_at(_utc(2030, 7, 1, 3))

    assert survey == S26.survey


def test_two_surveys_that_hold_one_day_give_the_first_in_the_reading_s_order() -> None:
    whole_year = GroupingSurvey(
        survey=SurveyId(uuid.UUID(int=30)),
        starts=dt.date(2030, 1, 1),
        ends=dt.date(2030, 12, 31),
        deleted=False,
    )
    reading = _reading(S26, whole_year, S27)

    surveys = (reading.survey_at(_utc(2030, 3, 1)), reading.survey_at(_utc(2030, 9, 1)))

    assert surveys == (S26.survey, whole_year.survey)


def test_a_day_that_no_period_holds_takes_the_first_survey() -> None:
    reading = _reading(S26, S27)

    survey = reading.survey_at(_utc(2029, 12, 31, 12))

    assert survey == S26.survey


def test_a_deployment_that_no_survey_groups_gives_no_survey() -> None:
    reading = _reading()

    survey = reading.survey_at(_utc(2030, 1, 7))

    assert survey is None


@pytest.mark.parametrize("day", [dt.date(2030, 1, 1), dt.date(2030, 6, 30)])
def test_a_period_holds_its_first_and_its_last_day(day: dt.date) -> None:
    holds = S26.holds(day)

    assert holds


@pytest.mark.parametrize("day", [dt.date(2029, 12, 31), dt.date(2030, 7, 1)])
def test_a_period_holds_no_day_just_outside_it(day: dt.date) -> None:
    holds = S26.holds(day)

    assert not holds


_DAYS: Final = st.dates(min_value=dt.date(2029, 1, 1), max_value=dt.date(2031, 12, 31))


@st.composite
def _groupings(draw: st.DrawFn) -> GroupingSurvey:
    starts = draw(_DAYS)
    length = draw(st.none() | st.integers(min_value=0, max_value=400))
    return GroupingSurvey(
        survey=SurveyId(draw(st.uuids())),
        starts=starts,
        ends=None if length is None else starts + dt.timedelta(days=length),
        deleted=draw(st.booleans()),
    )


@given(
    surveys=st.lists(_groupings(), min_size=1, max_size=4, unique_by=lambda g: g.survey),
    moment=st.datetimes(
        min_value=dt.datetime(2029, 1, 1),  # noqa: DTZ001  # Hypothesis wants naive bounds.
        max_value=dt.datetime(2031, 12, 31),  # noqa: DTZ001  # Hypothesis wants naive bounds.
        timezones=st.just(dt.UTC),
    ),
)
def test_a_moment_takes_a_survey_that_holds_its_day_whenever_one_does_and_no_earlier_one_does(
    surveys: list[GroupingSurvey], moment: dt.datetime
) -> None:
    reading = _reading(*surveys)

    survey = reading.survey_at(moment)

    assert survey is not None
    day = moment.date()
    position = [grouping.survey for grouping in surveys].index(survey)
    assert not any(grouping.holds(day) for grouping in surveys[:position])
    assert surveys[position].holds(day) or not any(grouping.holds(day) for grouping in surveys)
