"""Tests of the search of a text for a station's exact position (threats LA-4 and RF-4).

Two security scans prove their point only when the search finds every position that lies closer
to a station than its shown form, so each rule here has a test of its own (QA-0, D-949).
"""

import json
from typing import Final

from hypothesis import example, given
from hypothesis import strategies as st

from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import Position
from tools.coordinate_search import (
    Axis,
    ExposedCoordinate,
    KnownStation,
    exposed_coordinates,
    exposed_positions,
)

# An invented station shown at about 1 km, and an invented protected one shown at about 11 km.
STATION: Final = KnownStation(
    code="ST01",
    exact=Position(latitude=-0.614373, longitude=-78.285619),
    shown=Position(latitude=-0.61, longitude=-78.29),
)
PROTECTED: Final = KnownStation(
    code="ST03",
    exact=Position(latitude=-2.317182, longitude=-77.883846),
    shown=Position(latitude=-2.3, longitude=-77.9),
)
# The margin of the search: a candidate counts only when it lies a metre closer than the shown form.
MARGIN_KM: Final = 0.001
MARGIN_DEGREES: Final = 0.00001


def test_an_exact_position_in_a_reply_is_exposed() -> None:
    reply = json.dumps({"area": {"latitude": -0.614373, "longitude": -78.285619}})

    exposures = exposed_positions(reply, [STATION])

    found = [(exposure.station, exposure.found, exposure.distance_km) for exposure in exposures]
    assert found == [("ST01", STATION.exact, 0.0)]


def test_the_shown_form_of_a_position_exposes_nothing() -> None:
    reply = json.dumps({"area": {"latitude": -0.61, "longitude": -78.29}})

    assert not exposed_positions(reply, [STATION])


def test_an_exact_latitude_beside_a_rounded_longitude_is_exposed() -> None:
    line = "station ST01 at latitude=-0.614373 longitude=-78.29"

    assert [exposure.found for exposure in exposed_positions(line, [STATION])] == [
        Position(latitude=-0.614373, longitude=-78.29)
    ]


def test_a_protected_station_shown_at_about_one_kilometre_is_exposed() -> None:
    at_one_kilometre = json.dumps({"positions": [{"latitude": -2.32, "longitude": -77.88}]})
    at_eleven_kilometres = json.dumps({"positions": [{"latitude": -2.3, "longitude": -77.9}]})

    exposures = exposed_positions(at_one_kilometre, [PROTECTED])

    assert [exposure.station for exposure in exposures] == ["ST03"]
    assert not exposed_positions(at_eleven_kilometres, [PROTECTED])


def test_a_position_almost_as_far_as_the_form_of_a_protected_station_is_exposed() -> None:
    # The rounding to one decimal moves each coordinate by up to 0.05 degrees, so the form lies up
    # to 0.07 degrees away. A latitude 0.0699 degrees off is therefore still closer than the form.
    station = KnownStation(
        code="ST06",
        exact=Position(latitude=-2.3499, longitude=-77.8501),
        shown=Position(latitude=-2.3, longitude=-77.9),
    )

    exposures = exposed_positions("-2.28, -77.85", [station])

    assert [exposure.found for exposure in exposures] == [
        Position(latitude=-2.28, longitude=-77.85)
    ]


def test_integers_identifiers_and_far_numbers_are_no_positions() -> None:
    text = (
        "refused act: actor 6a4c1f00-1a4e-4c6b-9d2e-000000000001, action get_survey,"
        " 0 of -78 at -12.614373 -78.285619"
    )

    assert not exposed_positions(text, [STATION, PROTECTED])


@given(
    latitude_offset=st.floats(min_value=-0.05, max_value=0.05),
    longitude_offset=st.floats(min_value=-0.05, max_value=0.05),
)
# About three metres closer than the shown form, where the margin of a metre still counts it.
@example(latitude_offset=0.004351, longitude_offset=-0.004359)
# About half a metre closer, which the margin still takes for the shown form.
@example(latitude_offset=0.00437, longitude_offset=-0.004378)
def test_a_position_is_exposed_exactly_when_it_lies_closer_than_the_shown_form(
    latitude_offset: float, longitude_offset: float
) -> None:
    found = Position(
        latitude=STATION.exact.latitude + latitude_offset,
        longitude=STATION.exact.longitude + longitude_offset,
    )
    text = f"[{found.latitude!r}, {found.longitude!r}]"

    exposed = exposed_positions(text, [STATION])

    closer = distance_km(found, STATION.exact) < STATION.leak_radius_km - MARGIN_KM
    assert bool(exposed) == closer


def test_a_lone_exact_latitude_in_a_log_line_is_exposed() -> None:
    line = "generalised station ST01 from latitude -0.614373"

    exposures = exposed_coordinates(line, [STATION, PROTECTED])

    assert exposures == [ExposedCoordinate("ST01", Axis.LATITUDE, -0.614373, 0.0)]


def test_a_coordinate_near_zero_is_exposed_in_the_form_with_an_exponent() -> None:
    # Python writes 0.000061 as «6.1e-05», which reads as 6.1 without its exponent.
    equator = KnownStation(
        code="ST05",
        exact=Position(latitude=0.000061, longitude=-78.285619),
        shown=Position(latitude=0.0, longitude=-78.29),
    )

    exposures = exposed_coordinates(f"from latitude {equator.exact.latitude}", [equator])

    assert exposures == [ExposedCoordinate("ST05", Axis.LATITUDE, 0.000061, 0.0)]


def test_a_lone_shown_coordinate_exposes_nothing() -> None:
    line = "station ST01 at latitude -0.61, station ST03 at longitude -77.9"

    assert not exposed_coordinates(line, [STATION, PROTECTED])


def test_a_lone_coordinate_rounded_to_about_one_kilometre_exposes_a_protected_station() -> None:
    line = "station ST03 at longitude -77.88"

    exposures = exposed_coordinates(line, [STATION, PROTECTED])

    assert [(exposure.station, exposure.axis) for exposure in exposures] == [
        ("ST03", Axis.LONGITUDE)
    ]


@given(hundredths=st.integers(min_value=-18_000, max_value=18_000))
def test_no_number_with_two_decimals_exposes_a_station_shown_at_about_one_kilometre(
    hundredths: int,
) -> None:
    text = f"{hundredths / 100:.2f}"

    assert not exposed_coordinates(text, [STATION])


@given(axis=st.sampled_from(Axis), offset=st.floats(min_value=-0.05, max_value=0.05))
# About half a metre closer than the shown latitude, which the margin still takes for it.
@example(axis=Axis.LATITUDE, offset=0.004368)
def test_a_lone_coordinate_is_exposed_exactly_when_it_lies_closer_than_the_shown_one(
    axis: Axis, offset: float
) -> None:
    exact = axis.of(STATION.exact)
    found = exact + offset
    text = f"value {found!r}"

    exposed = exposed_coordinates(text, [STATION])

    closer = abs(found - exact) < abs(axis.of(STATION.shown) - exact) - MARGIN_DEGREES
    assert bool(exposed) == closer
