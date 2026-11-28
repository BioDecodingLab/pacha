"""Helpers of the disclosure scan of threat LA-4: inputs for every address, and the leak search.

The scan sends an input to every address of the local API's OpenAPI document as each member
who is not a coordinator. The scan then searches every reply and every log line for three
leaks:

- the launch key (S9 of D-1061);
- a position closer to a station's exact position than the form that the member may see, which
  is about 1 km, or about 11 km at a protected station (QA-0, D-949);
- a lone latitude or longitude closer to a station's exact coordinate than the shown form's
  coordinate on that axis.

Every station, person and key that a test gives these helpers is invented (D-1082, C32 of
D-1070).
"""

import enum
import functools
import itertools
import json
import re
import types
import typing
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from pacha.field_register.rules import distance_km
from pacha.local_api.operations import Operation
from pacha.shared_kernel.dtos import Position
from tools.openapi_document import openapi_document

type Json = bool | int | float | str | list[Json] | dict[str, Json] | None
type Schema = Mapping[str, Any]

# A value that names nothing in a test's store, so a call that reads it meets its refusal.
UNKNOWN_IDENTIFIER: Final = str(UUID(int=0x5CA9))
# An invented instant and day, far from today, as the other fixtures of the repository use.
_INSTANT: Final = "2030-01-07T09:30:00Z"
_DAY: Final = "2030-01-07"
# The value of a schema that admits null, and of one without a type, such as Any's.
_NOTHING: Final[Json] = None
_TEXT_OF_FORMAT: Final[Mapping[str, str]] = {
    "uuid": UNKNOWN_IDENTIFIER,
    "date-time": _INSTANT,
    "date": _DAY,
    "time": "09:30:00",
    "duration": "PT0S",
}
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
    """A station of a test's store, whose exact position the test seeded.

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
        stations: The stations that the test seeded, with their exact and shown positions.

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
        stations: The stations that the test seeded, with their exact and shown positions.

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


@functools.cache
def local_api_text() -> str:
    """Give the OpenAPI document that the local API builds, built once per test process.

    One build took 9 to 24 s on the node, so the scan, its tests and the tests of the tool
    that writes the document share one build per process. The cache keeps only the text, a
    string that no test can change (the rule «No shared state» of the test strategy, D-1119).

    Returns:
        The document as ``tools.openapi_document`` writes it.
    """
    return openapi_document()


def local_api_document() -> Mapping[str, Any]:
    """Give each caller its own copy of the OpenAPI document that the local API builds.

    The contract tests keep the committed copy in ``window/src/shared/api/`` equal to this
    document. The scan reads the built one, because mutmut runs the tests from a copy of the
    repository that holds no ``window/`` folder. Each call parses the text again, so a test
    that removes an address from its copy leaves every other test's copy whole.

    Returns:
        The document, with one address per operation of the catalog under ``paths``.
    """
    document: Mapping[str, Any] = json.loads(local_api_text())
    return document


def minimal_instance(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    """Give the simplest value that a JSON schema of the OpenAPI document admits.

    The value keeps only the required properties, the first value of each enumeration, an
    empty list unless the schema asks for items, and null wherever null is allowed. Every
    identifier names nothing, so the caller replaces the ones that must name a seeded row.

    Args:
        schema: The schema of the value, as FastAPI writes it from the strict Pydantic models.
        definitions: The document's ``components.schemas``, where each ``$ref`` points.

    Returns:
        The value, ready to be written as JSON. Example: a model with a required «member» of
        format uuid and an optional «period» gives ``{"member": "<a UUID>"}``.
    """
    if "$ref" in schema:
        return minimal_instance(definitions[schema["$ref"].rpartition("/")[2]], definitions)
    if "const" in schema:
        constant: Json = schema["const"]
        return constant
    if "enum" in schema:
        first: Json = schema["enum"][0]
        return first
    arms: Sequence[Schema] = schema.get("anyOf") or schema.get("oneOf") or ()
    if arms:
        if any(arm.get("type") == "null" for arm in arms):
            return None
        return minimal_instance(arms[0], definitions)
    # A schema without a type, such as Any's, admits every value, null included.
    build = _BUILDERS.get(schema.get("type", "null"), _null)
    return build(schema, definitions)


def _object(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    properties: Mapping[str, Schema] = schema.get("properties", {})
    return {
        name: minimal_instance(properties[name], definitions) for name in schema.get("required", ())
    }


def _array(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    if "prefixItems" in schema:
        return [minimal_instance(item, definitions) for item in schema["prefixItems"]]
    item = minimal_instance(schema.get("items", {}), definitions)
    return [item] * schema.get("minItems", 0)


def _string(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    del definitions  # A text holds no inner schema.
    if schema.get("format") in _TEXT_OF_FORMAT:
        return _TEXT_OF_FORMAT[schema["format"]]
    least: int = schema.get("minLength", 1)
    return "x" * max(1, least)


def _integer(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    del definitions  # A number holds no inner schema.
    if "minimum" in schema:
        least: int = schema["minimum"]
        return least
    if "exclusiveMinimum" in schema:
        above: int = schema["exclusiveMinimum"]
        return above + 1
    return 0


def _number(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    return float(typing.cast("int", _integer(schema, definitions)))


def _boolean(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    del schema, definitions  # Both truth values are valid, and false is the simpler.
    return False


def _null(schema: Schema, definitions: Mapping[str, Schema]) -> Json:
    del schema, definitions  # Null holds nothing.
    return _NOTHING


_BUILDERS: Final[Mapping[str, Callable[[Schema, Mapping[str, Schema]], Json]]] = {
    "object": _object,
    "array": _array,
    "string": _string,
    "integer": _integer,
    "number": _number,
    "boolean": _boolean,
    "null": _null,
}


def request_bodies(
    operation: Operation,
    request_schema: Schema,
    definitions: Mapping[str, Schema],
    seeds: Mapping[object, Sequence[str]],
) -> Iterator[dict[str, Json]]:
    """Give the bodies that the scan sends to one address, each naming seeded rows.

    The body starts as the simplest input that the address's schema admits. Each parameter
    whose type has seeded values, such as the person who acts or a station, then takes one of
    them, so the call reaches the store's rows instead of a refusal for an unknown identifier.
    A parameter with several seeded values gives one body per value.

    Args:
        operation: The operation of the address, whose parameters carry their Python types.
        request_schema: The schema of the address's request body in the OpenAPI document.
        definitions: The document's ``components.schemas``.
        seeds: The texts of the seeded identifiers of each identifier type, such as PersonId.

    Yields:
        One body per combination of the seeded values.
    """
    simplest = minimal_instance(request_schema, definitions)
    base = simplest if isinstance(simplest, dict) else {}
    choices = {
        name: seeds[seeded]
        for name, field in operation.inputs.model_fields.items()
        if (seeded := _seeded_type(field.annotation, seeds)) is not None
    }
    for values in itertools.product(*choices.values()):
        yield base | dict(zip(choices, values, strict=True))


def _seeded_type(annotation: object, seeds: Mapping[object, Sequence[str]]) -> object | None:
    """Give the seeded type that a parameter takes, alone or as an optional value."""
    if annotation in seeds:
        return annotation
    if isinstance(annotation, types.UnionType) or typing.get_origin(annotation) is typing.Union:
        arms = [arm for arm in typing.get_args(annotation) if arm in seeds]
        return arms[0] if arms else None
    return None
