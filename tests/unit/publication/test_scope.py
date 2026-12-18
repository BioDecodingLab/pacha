"""Unit and property tests of the rules that decide what a package holds of its scope.

The rules are the cut of a deployment at the edges of the export's period (D-764) and the grouping
of the scope's deployments by sampling design, each deployment once into the package of each
design that reaches it (D-761, D-766, UC-11 main.1).
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.scope import (
    Cut,
    cut_to_period,
    deployments_by_design,
    other_designs,
)
from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.identifiers import DeploymentId, SurveyId
from pacha.shared_kernel.periods import period_window
from pacha.shared_kernel.values import Interval

OFFSET = dt.timedelta(hours=-5)
# The camera runs from 08:00 on 1 March to 08:00 on 31 March, at the offset of mainland Ecuador.
DATES = Interval(
    dt.datetime(2025, 3, 1, 13, 0, tzinfo=dt.UTC), dt.datetime(2025, 3, 31, 13, 0, tzinfo=dt.UTC)
)
# One microsecond, the smallest step of an instant.
STEP = dt.timedelta(microseconds=1)


def _utc(day: int, hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(2025, 3, day, hour, minute, second, tzinfo=dt.UTC)


# The last microsecond of 20 March at the offset is 04:59:59.999999 UTC on the 21st.
LAST_OF_THE_20TH = _utc(21, 5) - STEP


def test_a_period_that_holds_the_deployment_cuts_nothing() -> None:
    period = Period(start=dt.date(2025, 3, 1), end=dt.date(2025, 3, 31))

    assert cut_to_period(DATES, OFFSET, period) == Cut(DATES, partial=False)


def test_no_period_cuts_nothing_and_keeps_an_open_end() -> None:
    running = Interval(DATES.start, None)

    assert cut_to_period(running, OFFSET, None) == Cut(running, partial=False)


def test_a_period_inside_the_deployment_cuts_both_edges_at_the_deployment_midnights() -> None:
    period = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 20))

    cut = cut_to_period(DATES, OFFSET, period)

    # Midnight of 10 March at the offset is 05:00 UTC.
    assert cut == Cut(Interval(_utc(10, 5), LAST_OF_THE_20TH), partial=True)


def test_a_period_that_ends_inside_the_deployment_cuts_the_end_alone() -> None:
    period = Period(start=dt.date(2025, 2, 1), end=dt.date(2025, 3, 20))

    cut = cut_to_period(DATES, OFFSET, period)

    assert cut == Cut(Interval(DATES.start, LAST_OF_THE_20TH), partial=True)


def test_a_period_that_starts_inside_the_deployment_cuts_the_start_alone() -> None:
    period = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 4, 30))

    cut = cut_to_period(DATES, OFFSET, period)

    assert cut == Cut(Interval(_utc(10, 5), DATES.end), partial=True)


def test_a_camera_that_still_runs_ends_at_the_period_and_the_deployment_is_partial() -> None:
    period = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 20))
    running = Interval(DATES.start, None)

    cut = cut_to_period(running, OFFSET, period)

    assert cut == Cut(Interval(_utc(10, 5), LAST_OF_THE_20TH), partial=True)


@pytest.mark.parametrize(
    ("dates", "kept"),
    [
        # It ends one microsecond before the midnight that opens the period.
        (Interval(_utc(1, 13), _utc(10, 5) - STEP), False),
        # It ends at that midnight, so it shares one instant with the period.
        (Interval(_utc(1, 13), _utc(10, 5)), True),
        # It starts at the last microsecond of the period's last day.
        (Interval(_utc(21, 5) - STEP, _utc(31, 13)), True),
        # It starts one microsecond after the period's last day.
        (Interval(_utc(21, 5), _utc(31, 13)), False),
    ],
    ids=[
        "ends-before-the-first-day",
        "ends-at-its-midnight",
        "starts-on-its-last-instant",
        "starts-after-it",
    ],
)
def test_a_deployment_that_shares_no_instant_with_the_period_is_left_out(
    dates: Interval[dt.datetime], *, kept: bool
) -> None:
    period = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 20))

    assert (cut_to_period(dates, OFFSET, period) is not None) is kept


def test_the_days_of_a_period_follow_the_offset_of_the_deployment() -> None:
    # 02:00 UTC on 21 March is 21:00 on the 20th at an offset of -5 hours, and the 21st at none.
    starting = Interval(_utc(21, 2), _utc(31, 13))
    period = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 20))

    inside = cut_to_period(starting, OFFSET, period)
    outside = cut_to_period(starting, dt.timedelta(0), period)

    assert (inside is not None, outside is None) == (True, True)


def test_the_window_of_a_day_runs_from_its_midnight_to_its_last_microsecond() -> None:
    day = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 10))

    first, last = period_window(day, OFFSET)

    assert (first, last - first) == (_utc(10, 5), dt.timedelta(days=1) - STEP)
    # Equal instants compare equal in any zone, so the zone of each edge is checked on its own.
    assert (first.utcoffset(), last.utcoffset()) == (dt.timedelta(0), dt.timedelta(0))


A, B, C = (SurveyId(uuid.UUID(int=number)) for number in (1, 2, 3))
D1, D2, D3 = (DeploymentId(uuid.UUID(int=number)) for number in (11, 12, 13))
SIMPLE, TARGETED = SamplingDesign.SIMPLE_RANDOM, SamplingDesign.TARGETED


def _scope(surveys: set[SurveyId], deployments: set[DeploymentId]) -> ExportScope:
    return ExportScope(surveys=frozenset(surveys), deployments=frozenset(deployments), period=None)


def test_a_deployment_of_two_chosen_surveys_of_one_design_goes_once_into_its_package() -> None:
    designs = {SIMPLE: frozenset({A, B})}
    holders = [(A, D1), (B, D1), (B, D2)]

    packages = deployments_by_design(designs, holders, _scope({A, B}, set()))

    assert packages == {SIMPLE: (D1, D2)}


def test_a_deployment_of_chosen_surveys_of_two_designs_goes_into_each_package() -> None:
    designs = {SIMPLE: frozenset({A}), TARGETED: frozenset({B})}
    holders = [(A, D1), (B, D1), (B, D2)]

    packages = deployments_by_design(designs, holders, _scope({A, B}, set()))

    assert packages == {SIMPLE: (D1,), TARGETED: (D1, D2)}


def test_a_deployment_chosen_by_itself_goes_into_the_package_of_each_survey_that_holds_it() -> None:
    # The scope names a deployment and no survey; the view reached both of its surveys.
    designs = {SIMPLE: frozenset({A}), TARGETED: frozenset({B})}
    holders = [(A, D1), (A, D2), (B, D1)]

    packages = deployments_by_design(designs, holders, _scope(set(), {D1}))

    assert packages == {SIMPLE: (D1,), TARGETED: (D1,)}


def test_a_survey_reached_only_through_a_deployment_does_not_take_its_other_deployments() -> None:
    # B holds D1 and D2. The scope chose survey A and deployment D2, so B's package holds D2 alone.
    designs = {SIMPLE: frozenset({A}), TARGETED: frozenset({B})}
    holders = [(A, D1), (B, D1), (B, D2)]

    packages = deployments_by_design(designs, holders, _scope({A}, {D2}))

    assert packages == {SIMPLE: (D1,), TARGETED: (D2,)}


def test_a_survey_of_no_design_and_a_design_that_no_deployment_reaches_give_no_deployment() -> None:
    designs = {SIMPLE: frozenset({A}), TARGETED: frozenset({B})}
    holders = [(A, D1), (C, D3)]

    packages = deployments_by_design(designs, holders, _scope({A, C}, set()))

    assert packages == {SIMPLE: (D1,), TARGETED: ()}


def test_the_deployments_of_a_package_follow_the_order_of_their_identifiers() -> None:
    # The two identifiers share a hash, so a set keeps them in the order they came in.
    late, early = (DeploymentId(uuid.UUID(int=number)) for number in (2**61, 1))
    designs = {SIMPLE: frozenset({A})}

    packages = deployments_by_design(designs, [(A, late), (A, early)], _scope({A}, set()))

    assert packages == {SIMPLE: (early, late)}


def test_each_deployment_names_every_design_whose_package_holds_it() -> None:
    packages = {SIMPLE: (D1, D2), TARGETED: (D1,)}

    assert other_designs(packages) == {D1: frozenset({SIMPLE, TARGETED}), D2: frozenset({SIMPLE})}


@st.composite
def _worlds(
    draw: st.DrawFn,
) -> tuple[dict[SurveyId, SamplingDesign], dict[SurveyId, frozenset[DeploymentId]], ExportScope]:
    """Draw surveys with a design each, the deployments they hold, and a scope over both."""
    surveys = [SurveyId(uuid.UUID(int=number)) for number in range(1, draw(st.integers(1, 5)) + 1)]
    deployments = [DeploymentId(uuid.UUID(int=100 + n)) for n in range(draw(st.integers(0, 8)))]
    design_of = {survey: draw(st.sampled_from(list(SamplingDesign))) for survey in surveys}
    members = {
        survey: frozenset(draw(st.sets(st.sampled_from(deployments))))
        if deployments
        else frozenset()
        for survey in surveys
    }
    chosen_surveys = draw(st.sets(st.sampled_from(surveys)))
    chosen_deployments = draw(st.sets(st.sampled_from(deployments))) if deployments else set()
    return design_of, members, _scope(chosen_surveys, chosen_deployments)


@given(_worlds())
def test_each_deployment_of_the_scope_appears_once_in_the_package_of_each_design_that_reaches_it(
    world: tuple[
        dict[SurveyId, SamplingDesign], dict[SurveyId, frozenset[DeploymentId]], ExportScope
    ],
) -> None:
    design_of, members, scope = world
    # The surveys that the scope reaches: those it chose, and those that hold a deployment it chose.
    reached = {
        survey
        for survey, held in members.items()
        if survey in scope.surveys or held & scope.deployments
    }
    designs = {
        design: frozenset(survey for survey in reached if design_of[survey] is design)
        for design in {design_of[survey] for survey in reached}
    }
    holders = [(survey, deployment) for survey, held in members.items() for deployment in held]

    packages = deployments_by_design(designs, holders, scope)

    for design, surveys in designs.items():
        expected = {
            deployment
            for survey in surveys
            for deployment in members[survey]
            if survey in scope.surveys or deployment in scope.deployments
        }
        assert sorted(packages[design], key=str) == sorted(expected, key=str)
