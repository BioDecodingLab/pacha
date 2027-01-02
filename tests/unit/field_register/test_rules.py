"""Tests of the pure rules of the Field register: codes, coordinates, nights and periods."""

import datetime as dt
import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.rules import (
    FAR_FROM_OTHER_DEPLOYMENTS_KM,
    camera_worked_at,
    coordinate_problem,
    day_outside,
    deployment_code,
    distance_km,
    generalise,
    initials,
    local_date,
    nights_between,
    nights_in,
    origin_of,
    overlaps,
    owner_code,
    survey_code,
    unique_code,
)
from pacha.shared_kernel.dtos import Period, Position
from pacha.shared_kernel.enumerations import CoordinateProblemKind, PeriodOrigin, VisitAction
from pacha.shared_kernel.values import Interval

YEAR_2026 = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
latitudes = st.floats(min_value=-90, max_value=90)
longitudes = st.floats(min_value=-180, max_value=180)
positions = st.builds(Position, latitude=latitudes, longitude=longitudes)
# Hypothesis takes naive bounds and adds the zone itself, so the bounds carry no tzinfo.
instants = st.datetimes(
    min_value=dt.datetime(2020, 1, 1),  # noqa: DTZ001  # Hypothesis wants naive bounds.
    max_value=dt.datetime(2040, 1, 1),  # noqa: DTZ001  # Hypothesis wants naive bounds.
    timezones=st.just(dt.UTC),
)


@given(code=st.text(min_size=1, max_size=8), taken=st.frozensets(st.text(max_size=10)))
def test_a_unique_code_is_free_and_keeps_a_free_code(code: str, taken: frozenset[str]) -> None:
    result = unique_code(code, taken)

    held = {one.casefold() for one in taken}
    assert result.casefold() not in held
    assert (result == code) is (code.casefold() not in held)


def test_a_taken_code_takes_the_first_free_number() -> None:
    assert unique_code("AWT", {"AWT", "AWT-2"}) == "AWT-3"
    assert unique_code("Rio Claro", {"rio claro", "RIO CLARO-2"}) == "Rio Claro-3"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Monitoring 2026", "MON"),
        ("Andes Wildlife Trust", "AWT"),
        ("Ñuque Ávila", "NA"),
        ("one two three four five", "OTTF"),
        ("2026", ""),
    ],
)
def test_initials_read_the_words_that_start_with_a_letter(name: str, expected: str) -> None:
    assert initials(name) == expected


def test_a_survey_code_joins_initials_and_the_start_year() -> None:
    assert survey_code("Monitoring 2026", YEAR_2026, ()) == "MON26"
    assert survey_code("2026", YEAR_2026, {"S26"}) == "S26-2"


def test_an_owner_code_is_unique_among_owners() -> None:
    assert owner_code("Andes Wildlife Trust", {"AWT"}) == "AWT-2"
    assert owner_code("1234", ()) == "O"


def test_a_deployment_code_names_station_camera_and_day() -> None:
    code = deployment_code("ST22", "CAM 207", dt.date(2026, 10, 19), {"ST22 CAM 207 2026-10-19"})

    assert code == "ST22 CAM 207 2026-10-19-2"


@pytest.mark.parametrize(
    ("latitude", "longitude", "expected"),
    [
        (90.0, 180.0, None),
        (-90.0, -180.0, None),
        (90.000001, 0.0, CoordinateProblemKind.INVALID),
        (0.0, -180.000001, CoordinateProblemKind.INVALID),
        (math.nan, 0.0, CoordinateProblemKind.MISSING),
    ],
)
def test_coordinates_on_the_range_bounds_are_valid(
    latitude: float, longitude: float, expected: CoordinateProblemKind | None
) -> None:
    assert coordinate_problem(Position(latitude=latitude, longitude=longitude)) is expected


@given(origin=positions, target=positions)
def test_the_distance_is_symmetric_and_bounded(origin: Position, target: Position) -> None:
    there, back = distance_km(origin, target), distance_km(target, origin)

    assert there == pytest.approx(back, abs=1e-6)
    assert 0 <= there <= math.pi * 6371.0088 + 1e-6
    assert distance_km(origin, origin) == pytest.approx(0, abs=1e-6)


def test_swapped_latitude_and_longitude_lie_far_beyond_the_warning_distance() -> None:
    station = Position(latitude=-0.61, longitude=-78.29)
    swapped = Position(latitude=-78.29, longitude=-0.61)

    assert distance_km(station, swapped) > FAR_FROM_OTHER_DEPLOYMENTS_KM


@given(position=positions)
def test_a_generalised_position_lies_within_a_kilometre(position: Position) -> None:
    rounded = generalise(position)

    assert distance_km(position, rounded) < 1.0


@given(
    start=instants,
    length=st.timedeltas(min_value=dt.timedelta(0), max_value=dt.timedelta(days=400)),
)
def test_nights_count_the_local_midnights_of_a_closed_period(
    start: dt.datetime, length: dt.timedelta
) -> None:
    offset = dt.timedelta(hours=-5)

    nights = nights_in(Interval(start, start + length), offset)

    assert nights == (local_date(start + length, offset) - local_date(start, offset)).days
    assert nights_in(Interval(start, None), offset) == 0


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        (dt.date(2026, 1, 12), 4),
        (dt.date(2026, 1, 9), 1),
        (dt.date(2026, 1, 8), 1),
        (dt.date(2026, 1, 7), 1),
    ],
    ids=["four nights", "one night", "the same day", "a last day before the first"],
)
def test_a_stay_counts_its_nights_from_its_first_day(last: dt.date, expected: int) -> None:
    first = dt.date(2026, 1, 8)

    nights = nights_between(first, last)

    assert nights == [first + dt.timedelta(days=n) for n in range(expected)]


def test_a_local_date_follows_the_offset() -> None:
    late = dt.datetime(2026, 6, 17, 3, 0, tzinfo=dt.UTC)

    assert local_date(late, dt.timedelta(hours=-5)) == dt.date(2026, 6, 16)


@given(first=instants, second=instants, third=instants)
def test_overlap_is_symmetric(first: dt.datetime, second: dt.datetime, third: dt.datetime) -> None:
    left, right = Interval(min(first, second), max(first, second)), Interval(third, None)

    assert overlaps(left, right) is overlaps(right, left)


def test_a_period_that_ends_where_the_next_starts_does_not_overlap_it() -> None:
    start = dt.datetime(2026, 5, 15, tzinfo=dt.UTC)
    end = start + dt.timedelta(days=30)

    assert not overlaps(Interval(start, end), Interval(end, None))
    assert overlaps(Interval(start, end), Interval(end - dt.timedelta(microseconds=1), None))


@pytest.mark.parametrize(
    ("action", "origin"),
    [
        (None, PeriodOrigin.RECORDED_BY_HAND),
        (VisitAction.REVISION, PeriodOrigin.FOUND_OFF_AT_A_REVISION),
        (VisitAction.RETRIEVAL, PeriodOrigin.FAILED_RETRIEVAL),
        (VisitAction.SWAP, PeriodOrigin.FAILED_RETRIEVAL),
    ],
)
def test_the_origin_follows_the_visit_that_found_the_camera_off(
    action: VisitAction | None, origin: PeriodOrigin
) -> None:
    assert origin_of(action) is origin


def test_a_placement_never_finds_the_camera_off() -> None:
    with pytest.raises(ValueError, match="placement"):
        origin_of(VisitAction.PLACEMENT)


@pytest.mark.parametrize(
    ("action", "camera_on", "worked"),
    [
        (VisitAction.PLACEMENT, True, True),
        (VisitAction.REVISION, True, True),
        # D-648: the team restarts a camera found off at a revision and leaves it at the station.
        (VisitAction.REVISION, False, True),
        (VisitAction.REVISION, None, False),
        (VisitAction.RETRIEVAL, True, True),
        (VisitAction.RETRIEVAL, False, False),
        (VisitAction.RETRIEVAL, None, False),
        (VisitAction.SWAP, False, False),
        (VisitAction.RELOCATION, False, False),
    ],
)
def test_a_visit_shows_work_when_it_found_the_camera_on_or_restarted_it(
    *, action: VisitAction, camera_on: bool | None, worked: bool
) -> None:
    assert camera_worked_at(action, camera_on=camera_on) is worked


def test_a_day_on_a_survey_bound_lies_inside() -> None:
    spring = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 3, 31))

    assert not day_outside(dt.date(2026, 3, 31), [spring])
    assert day_outside(dt.date(2026, 4, 1), [spring])
    assert day_outside(dt.date(2026, 4, 1), [])
