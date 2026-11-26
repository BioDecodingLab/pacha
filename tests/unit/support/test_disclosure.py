"""Tests of the disclosure scan's helpers: the search for exposed positions and the inputs.

The scan of threat LA-4 proves its point only when these helpers find every leak and build
inputs that reach the operations, so each rule here has a test of its own (QA-0, D-949).
"""

import json
from typing import Any, Final
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st
from pydantic import create_model

from pacha.field_register.rules import distance_km
from pacha.local_api.operations import Operation, OperationInput, catalog_operations
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, StationId
from tests.support.disclosure import (
    UNKNOWN_IDENTIFIER,
    Axis,
    ExposedCoordinate,
    KnownStation,
    exposed_coordinates,
    exposed_positions,
    local_api_document,
    minimal_instance,
    request_bodies,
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
PERSON: Final = str(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000001"))
ANOTHER_PERSON: Final = str(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000002"))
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


def test_integers_identifiers_and_far_numbers_are_no_positions() -> None:
    text = f"refused act: actor {PERSON}, action get_survey, 0 of -78 at -12.614373 -78.285619"

    assert not exposed_positions(text, [STATION, PROTECTED])


@given(
    latitude_offset=st.floats(min_value=-0.05, max_value=0.05),
    longitude_offset=st.floats(min_value=-0.05, max_value=0.05),
)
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
def test_a_lone_coordinate_is_exposed_exactly_when_it_lies_closer_than_the_shown_one(
    axis: Axis, offset: float
) -> None:
    exact = axis.of(STATION.exact)
    found = exact + offset
    text = f"value {found!r}"

    exposed = exposed_coordinates(text, [STATION])

    closer = abs(found - exact) < abs(axis.of(STATION.shown) - exact) - MARGIN_DEGREES
    assert bool(exposed) == closer


def test_the_simplest_instance_keeps_required_values_and_their_simplest_forms() -> None:
    definitions: dict[str, Any] = {
        "Kind": {"type": "string", "enum": ["camera", "sensor"]},
        "Span": {
            "type": "object",
            "properties": {"start": {"type": "string", "format": "date"}},
            "required": ["start"],
        },
    }
    schema = {
        "type": "object",
        "properties": {
            "member": {"type": "string", "format": "uuid"},
            "kind": {"$ref": "#/components/schemas/Kind"},
            "span": {"$ref": "#/components/schemas/Span"},
            "period": {"anyOf": [{"$ref": "#/components/schemas/Span"}, {"type": "null"}]},
            "codes": {"type": "array", "items": {"type": "string", "minLength": 3}, "minItems": 2},
            "pair": {"type": "array", "prefixItems": [{"type": "integer"}, {"type": "boolean"}]},
            "nights": {"type": "integer", "exclusiveMinimum": 0},
            "share": {"type": "number", "minimum": 0.5},
            "version": {"const": 1},
            "anything": {},
            "left_out": {"type": "string"},
        },
        "required": [
            "member",
            "kind",
            "span",
            "period",
            "codes",
            "pair",
            "nights",
            "share",
            "version",
            "anything",
        ],
    }

    instance = minimal_instance(schema, definitions)

    assert instance == {
        "member": UNKNOWN_IDENTIFIER,
        "kind": "camera",
        "span": {"start": "2030-01-07"},
        "period": None,
        "codes": ["xxx", "xxx"],
        "pair": [0, False],
        "nights": 1,
        "share": 0.5,
        "version": 1,
        "anything": None,
    }


def _probe_operation() -> Operation:
    """Make an operation whose parameters are a person and an optional station."""
    inputs = create_model(
        "ProbeInput",
        __base__=OperationInput,
        member=(PersonId, ...),
        station=(StationId | None, None),
    )
    return Operation(
        name="probe",
        module=Module.FIELD_REGISTER,
        method=_probe_operation,
        parameters=("member", "station"),
        inputs=inputs,
        returns=None,
        raises=(),
        actor="member",
    )


def test_each_combination_of_seeded_identifiers_gives_one_body() -> None:
    operation = _probe_operation()
    stations = (str(UUID(int=31)), str(UUID(int=32)), str(UUID(int=33)))
    seeds = dict[object, tuple[str, ...]]({PersonId: (PERSON, ANOTHER_PERSON), StationId: stations})

    bodies = list(request_bodies(operation, operation.inputs.model_json_schema(), {}, seeds))

    assert len(bodies) == 6
    assert {(body["member"], body["station"]) for body in bodies} == {
        (person, station) for person in (PERSON, ANOTHER_PERSON) for station in stations
    }


def test_a_parameter_without_seeds_keeps_its_simplest_value() -> None:
    operation = _probe_operation()

    bodies = list(
        request_bodies(operation, operation.inputs.model_json_schema(), {}, {PersonId: (PERSON,)})
    )

    assert bodies == [{"member": PERSON}]


def test_every_address_of_the_document_accepts_the_body_that_the_scan_sends() -> None:
    document = local_api_document()
    definitions = document["components"]["schemas"]
    operations = {operation.path: operation for operation in catalog_operations()}
    refused = []

    for path, methods in document["paths"].items():
        schema = methods["post"]["requestBody"]["content"]["application/json"]["schema"]
        for body in request_bodies(operations[path], schema, definitions, {PersonId: (PERSON,)}):
            try:
                operations[path].inputs.model_validate_json(json.dumps(body))
            except ValueError:
                refused.append(path)

    # A body that its address refused would stop at the input's check and test no operation.
    assert not refused


def test_an_address_removed_from_one_copy_of_the_document_stays_in_the_next() -> None:
    changed = local_api_document()
    removed = min(changed["paths"])
    del changed["paths"][removed]

    fresh = local_api_document()

    # A shared document would let one test's change make a later scan skip that address.
    assert removed in fresh["paths"]
