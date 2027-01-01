"""Tells whether a medium was taken at night, by the sunrise equation in PACHA's own code.

A medium is a night medium when its time lies between sunset and sunrise at its station's
generalised position and at the middle of its height band of 500 m (D-874). The computation
needs no astronomy library, so no dependency joins PACHA (D-1114). The sun has set when its
centre stands 0.833 degrees below the horizon, which allows for the refraction of the air and
the sun's radius. A height of h metres lowers the horizon by a further 2.076 times √h arcminutes,
about 2 degrees at 3,000 m. The tests compare the times with those of
NOAA's equations on the equator and at 45 degrees north and south.

``sun_times`` gives the sunrise and the sunset of a day, and ``is_night_at`` tells whether an
instant lies at night.
"""

import datetime as dt
import math
from typing import Final, NamedTuple

from pacha.shared_kernel.views import NightPlace

_J2000: Final = dt.datetime(2000, 1, 1, 12, tzinfo=dt.UTC)
"""The instant from which the sunrise equation counts days."""

_DAY: Final = dt.timedelta(days=1)
_SUN_SET_DEGREES: Final = -0.833
"""The altitude of the sun's centre at sunset at sea level, for refraction and the sun's radius."""
_HORIZON_DIP_ARCMINUTES: Final = 2.076
"""The fall of the horizon, in arcminutes per square root of a metre of height."""
_OBLIQUITY_DEGREES: Final = 23.4397
"""The tilt of the Earth's axis."""


class SunTimes(NamedTuple):
    """The sunrise and the sunset of one solar day at one place, both in UTC."""

    sunrise: dt.datetime
    sunset: dt.datetime


class _SolarDay(NamedTuple):
    """One solar day at one place: its solar noon and what the sun does around it.

    Attributes:
        noon: The solar noon, in days from J2000.
        cos_half_day: The cosine of the hour angle of sunset. Above 1 the sun never rises that
            day, and below -1 it never sets.
    """

    noon: float
    cos_half_day: float


def sun_times(day: dt.date, place: NightPlace) -> SunTimes | None:
    """Give the sunrise and the sunset of the solar day whose noon falls near a date's noon.

    Args:
        day: The date, read at the place's solar noon.
        place: The station's generalised position and height band.

    Returns:
        Both instants in UTC, or None on a day when the sun never rises or never sets.
    """
    solar = _solar_day((day - _J2000.date()).days, place)
    if not -1.0 <= solar.cos_half_day <= 1.0:
        return None
    half_day = math.acos(solar.cos_half_day) / math.tau
    return SunTimes(
        _J2000 + (solar.noon - half_day) * _DAY, _J2000 + (solar.noon + half_day) * _DAY
    )


def is_night_at(moment: dt.datetime, place: NightPlace) -> bool:
    """Tell whether the sun has set at a place at an instant.

    A day without a sunset is never night, and a day without a sunrise is night throughout.

    Args:
        moment: The instant, with its UTC offset.
        place: The station's generalised position and height band.

    Returns:
        True when the instant lies between a sunset and the next sunrise.
    """
    days = (moment - _J2000) / _DAY
    # The solar noon nearest to the instant: a place east of Greenwich has its noon earlier.
    solar = _solar_day(round(days + place.position.longitude / 360), place)
    if solar.cos_half_day < -1.0:
        return False
    if solar.cos_half_day > 1.0:
        return True
    return abs(days - solar.noon) > math.acos(solar.cos_half_day) / math.tau


def _solar_day(number: int, place: NightPlace) -> _SolarDay:
    """Solve the sunrise equation for the solar day with a number counted from J2000."""
    # The numbers are those of the sunrise equation as published under that name, after the
    # Astronomical Almanac. ``anomaly`` is the sun's mean anomaly, ``centre`` the equation of the
    # centre, ``ecliptic`` the ecliptic longitude, with 102.9372 degrees for the perihelion, and
    # the second value of ``noon`` the solar transit.
    mean_noon = number - place.position.longitude / 360
    anomaly = math.radians((357.5291 + 0.98560028 * mean_noon) % 360)
    centre = (
        1.9148 * math.sin(anomaly) + 0.0200 * math.sin(2 * anomaly) + 0.0003 * math.sin(3 * anomaly)
    )
    ecliptic = math.radians((math.degrees(anomaly) + centre + 180 + 102.9372) % 360)
    noon = mean_noon + 0.0053 * math.sin(anomaly) - 0.0069 * math.sin(2 * ecliptic)
    declination = math.asin(math.sin(ecliptic) * math.sin(math.radians(_OBLIQUITY_DEGREES)))
    dip = _HORIZON_DIP_ARCMINUTES * math.sqrt(_height_of(place)) / 60
    latitude = math.radians(place.position.latitude)
    cos_half_day = (
        math.sin(math.radians(_SUN_SET_DEGREES - dip)) - math.sin(latitude) * math.sin(declination)
    ) / (math.cos(latitude) * math.cos(declination))
    return _SolarDay(noon, cos_half_day)


def _height_of(place: NightPlace) -> float:
    """Give the middle of the station's height band, or sea level while it has no altitude."""
    if place.band is None:
        return 0.0
    # A band below the sea keeps the horizon of sea level, and a square root takes no negative.
    return max(0.0, (place.band.from_metres + place.band.to_metres) / 2)
