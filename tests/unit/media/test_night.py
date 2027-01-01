"""The sunrise equation that tells a night medium (D-874, D-1114).

The reference times come from the equations of NOAA's solar calculator, computed apart from
PACHA's, for a place at sea level on the meridian of Greenwich or 78 degrees west of it.
"""

import datetime as dt

import pytest

from pacha.media.night import is_night_at, sun_times
from pacha.shared_kernel.dtos import HeightBand, Position
from pacha.shared_kernel.views import NightPlace

_TWO_MINUTES = dt.timedelta(minutes=2)
_EQUINOX = dt.date(2025, 3, 20)
_JUNE = dt.date(2025, 6, 21)
_DECEMBER = dt.date(2025, 12, 21)


def _place(latitude: float, longitude: float = 0.0, band: HeightBand | None = None) -> NightPlace:
    return NightPlace(position=Position(latitude=latitude, longitude=longitude), band=band)


def _utc(day: dt.date, hour: int, minute: int) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("day", "latitude", "longitude", "sunrise", "sunset"),
    [
        (_EQUINOX, 0.0, 0.0, (6, 4), (18, 10)),
        (_JUNE, 0.0, -78.0, (11, 10), (23, 17)),
        (_JUNE, 45.0, 0.0, (4, 13), (19, 50)),
        (_DECEMBER, 45.0, 0.0, (7, 35), (16, 21)),
        (_JUNE, -45.0, 0.0, (7, 38), (16, 24)),
        (_DECEMBER, -45.0, 0.0, (4, 9), (19, 46)),
    ],
)
def test_sunrise_and_sunset_agree_with_reference_times_within_two_minutes(
    day: dt.date,
    latitude: float,
    longitude: float,
    sunrise: tuple[int, int],
    sunset: tuple[int, int],
) -> None:
    times = sun_times(day, _place(latitude, longitude))

    assert times is not None
    assert abs(times.sunrise - _utc(day, *sunrise)) <= _TWO_MINUTES
    assert abs(times.sunset - _utc(day, *sunset)) <= _TWO_MINUTES


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [(11, 0, True), (11, 20, False), (17, 0, False), (23, 7, False), (23, 27, True), (4, 0, True)],
)
def test_night_runs_from_a_sunset_to_the_next_sunrise_west_of_greenwich(
    hour: int, minute: int, *, expected: bool
) -> None:
    # The sun rises at 11:10 and sets at 23:17 UTC at 78 degrees west on this day.
    assert is_night_at(_utc(_JUNE, hour, minute), _place(0.0, -78.0)) is expected


def test_a_camera_s_own_offset_names_the_same_instant() -> None:
    local = dt.timezone(dt.timedelta(hours=-5))

    night = is_night_at(dt.datetime(2025, 6, 21, 19, 0, tzinfo=local), _place(0.0, -78.0))

    assert night


def test_a_place_without_a_sunset_has_no_night() -> None:
    place = _place(75.0)

    assert sun_times(_JUNE, place) is None
    assert not any(is_night_at(_utc(_JUNE, hour, 0), place) for hour in range(24))


def test_a_place_without_a_sunrise_is_night_at_every_hour() -> None:
    place = _place(75.0)

    assert sun_times(_DECEMBER, place) is None
    assert all(is_night_at(_utc(_DECEMBER, hour, 0), place) for hour in range(24))


def test_a_station_high_up_sees_the_sun_set_later() -> None:
    # At the middle of the band from 3,000 to 3,500 m the horizon falls 1.97 degrees, about
    # eight minutes of the sun's path on the equator.
    high = _place(0.0, band=HeightBand(from_metres=3000, to_metres=3500))
    moment = _utc(_EQUINOX, 18, 15)

    assert is_night_at(moment, _place(0.0))
    assert not is_night_at(moment, high)


def test_the_horizon_falls_with_the_middle_of_the_height_band() -> None:
    # At 3,250 m the horizon falls 1.97 degrees, which the sun crosses in 7 minutes 53 seconds.
    # The band's lower edge of 3,000 m would give 7 minutes 35 seconds.
    high = sun_times(_EQUINOX, _place(0.0, band=HeightBand(from_metres=3000, to_metres=3500)))
    sea = sun_times(_EQUINOX, _place(0.0))

    assert high is not None
    assert sea is not None
    later = high.sunset - sea.sunset
    assert dt.timedelta(minutes=7, seconds=48) < later < dt.timedelta(minutes=7, seconds=58)


@pytest.mark.parametrize(
    ("day", "hour", "minute", "expected"), [(20, 20, 30, False), (21, 8, 30, True)]
)
def test_an_instant_east_of_greenwich_is_read_against_its_own_solar_day(
    day: int, hour: int, minute: int, *, expected: bool
) -> None:
    # At 150 degrees east the sun of 21 June rises at 20:00 UTC on 20 June and sets at 08:05.
    moment = dt.datetime(2025, 6, day, hour, minute, tzinfo=dt.UTC)

    assert is_night_at(moment, _place(0.0, 150.0)) is expected


def test_a_station_below_the_sea_is_read_at_sea_level() -> None:
    low = _place(0.0, band=HeightBand(from_metres=-500, to_metres=0))

    assert sun_times(_EQUINOX, low) == sun_times(_EQUINOX, _place(0.0))
