"""The search of a text for a station's exact position, which two security scans share.

The scan of threat LA-4 searches every reply and log line of the local API, and the scan of threat
RF-4 searches the files of a folder (docs/security/threat-model.md). Both ask one question: does a
text place a station closer than the generalised form that its reader may see? That form is the
exact position rounded to about 1 km, or to about 11 km at a protected station (QA-0, D-949).
"""

import enum
import itertools
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import Position

# A coordinate keeps its decimals in a reply and in a log line, so a decimal number is the only
# form in which an exact coordinate can appear; integers, such as counts, are never one.
_DECIMAL: Final = re.compile(r"-?\d+\.\d+(?:[eE][-+]?\d+)?")
# A number further than a degree from a station's coordinate is no candidate for that station,
# which keeps the pairs of numbers that the search compares few.
_NEAR_DEGREES: Final = 1.0
# The shown form of a position may come back exactly, so a candidate counts as a leak only when
# it lies more than a metre closer to the exact position than the shown form.
_MARGIN_KM: Final = 0.001
# The same margin for one coordinate: a hundred-thousandth of a degree spans about a metre.
_MARGIN_DEGREES: Final = 0.00001


class Axis(enum.Enum):
    """The axis of one coordinate of a position."""

    LATITUDE = "latitude"
    LONGITUDE = "longitude"

    def of(self, position: Position) -> float:
        """Give the position's coordinate on this axis."""
        return position.latitude if self is Axis.LATITUDE else position.longitude


@dataclass(frozen=True, slots=True)
class KnownStation:
    """A station whose exact position the scan was given.

    Attributes:
        code: The station's code, which names it in a finding.
        exact: The position that only coordinators may read (QA-0).
        shown: The generalised position that every other member may see: the exact position
            rounded to about 1 km, or to about 11 km at a protected station (D-874, D-949).
    """

    code: str
    exact: Position
    shown: Position

    @property
    def leak_radius_km(self) -> float:
        """The distance from the exact position to the shown one; anything closer is a leak."""
        return distance_km(self.exact, self.shown)


@dataclass(frozen=True, slots=True)
class Exposure:
    """A position in a text that lies closer to a station's exact position than its shown form.

    Attributes:
        station: The code of the station whose exact position the text exposes.
        found: The position that the text holds.
        distance_km: How far the found position lies from the exact one.
    """

    station: str
    found: Position
    distance_km: float


@dataclass(frozen=True, slots=True)
class ExposedCoordinate:
    """A number in a text that lies closer to one exact coordinate than the shown form's does.

    Attributes:
        station: The code of the station whose exact coordinate the text exposes.
        axis: The axis of that coordinate.
        found: The number that the text holds.
        gap_degrees: How far the number lies from the exact coordinate, in degrees.
    """

    station: str
    axis: Axis
    found: float
    gap_degrees: float


def exposed_positions(text: str, stations: Iterable[KnownStation]) -> list[Exposure]:
    """Find every position in a text that lies closer to a station than the station's shown form.

    The text may be a reply's JSON, a header or a log line, so the search reads its decimal
    numbers whatever their keys. It pairs each number near a station's latitude with each
    number near its longitude, which also catches an exact latitude beside a rounded longitude.

    Args:
        text: The text to search.
        stations: The stations to look for, with their exact and shown positions.

    Returns:
        One exposure per pair of numbers that lies too close; an empty list when none does.
        Example: «-0.614373, -78.285619» exposes a station at that exact position whose shown
        form is «-0.61, -78.29».
    """
    numbers = sorted({float(number) for number in _DECIMAL.findall(text)})
    exposures: list[Exposure] = []
    for station in stations:
        latitudes = _near(numbers, station.exact.latitude)
        longitudes = _near(numbers, station.exact.longitude)
        for latitude, longitude in itertools.product(latitudes, longitudes):
            found = Position(latitude=latitude, longitude=longitude)
            distance = distance_km(found, station.exact)
            if distance < station.leak_radius_km - _MARGIN_KM:
                exposures.append(Exposure(station.code, found, distance))
    return exposures


def _near(numbers: Sequence[float], coordinate: float) -> list[float]:
    return [number for number in numbers if abs(number - coordinate) < _NEAR_DEGREES]


def exposed_coordinates(text: str, stations: Iterable[KnownStation]) -> list[ExposedCoordinate]:
    """Find every number in a text that lies closer to an exact coordinate than the shown one.

    One coordinate leaks on its own: an exact latitude places a station on a line, and a log
    line may name it without its longitude. The search therefore compares each decimal number
    of the text with each axis of each station. The shown form rounds a coordinate to two
    decimals, and no number with two decimals lies closer to a coordinate than its own
    rounding, so a correct shown form passes. A protected station's shown form keeps one
    decimal, so a number with two decimals near it counts as a leak.

    Args:
        text: The text to search.
        stations: The stations to look for, with their exact and shown positions.

    Returns:
        One exposure per number and axis that lies too close; an empty list when none does.
        Example: «from latitude -0.614373» exposes a station at latitude -0.614373 whose shown
        latitude is -0.61.
    """
    numbers = sorted({float(number) for number in _DECIMAL.findall(text)})
    exposures: list[ExposedCoordinate] = []
    for station, axis in itertools.product(stations, Axis):
        exact = axis.of(station.exact)
        limit = abs(axis.of(station.shown) - exact) - _MARGIN_DEGREES
        exposures.extend(
            ExposedCoordinate(station.code, axis, number, abs(number - exact))
            for number in numbers
            if abs(number - exact) < limit
        )
    return exposures
