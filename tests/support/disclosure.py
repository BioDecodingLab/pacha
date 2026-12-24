"""Helpers of the disclosure scan of threat LA-4: an input for every address of the local API.

The scan sends an input to every address of the local API's OpenAPI document as each member
who is not a coordinator. The scan then searches every reply and every log line for three
leaks:

- the launch key (S9 of D-1061);
- a position closer to a station's exact position than the form that the member may see, which
  is about 1 km, or about 11 km at a protected station (QA-0, D-949);
- a lone latitude or longitude closer to a station's exact coordinate than the shown form's
  coordinate on that axis.

``tools.coordinate_search`` finds the last two leaks, and this module builds the inputs. Every
person and key that a test gives these helpers is invented (D-1082, C32 of D-1070).
"""

import functools
import itertools
import json
import types
import typing
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any, Final
from uuid import UUID

from pacha.local_api.operations import Operation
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
SMALLEST_BY_RULE: Final[Mapping[str, Mapping[str, Json]]] = {
    # A selection of media names exactly one of its three parts (UC-10 V7.1, D-1114).
    "MediaSelection": {"media": [], "card": None, "deployment": None},
}
"""The smallest value of each object whose own rule refuses the value that its schema gives.

A JSON schema gives the parts of an object and not a rule that joins them. The input's check would
refuse the schema's value, and the call would test nothing beyond that check.
"""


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
    empty list unless the schema asks for items, and null wherever null is allowed. An object
    whose own rule refuses that value takes its smallest value from ``SMALLEST_BY_RULE``. Every
    identifier names nothing, so the caller replaces the ones that must name a seeded row.

    Args:
        schema: The schema of the value, as FastAPI writes it from the strict Pydantic models.
        definitions: The document's ``components.schemas``, where each ``$ref`` points.

    Returns:
        The value, ready to be written as JSON. Example: a model with a required «member» of
        format uuid and an optional «period» gives ``{"member": "<a UUID>"}``.
    """
    if "$ref" in schema:
        return _named(schema["$ref"].rpartition("/")[2], definitions)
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


def _named(name: str, definitions: Mapping[str, Schema]) -> Json:
    if name in SMALLEST_BY_RULE:
        return dict(SMALLEST_BY_RULE[name])
    return minimal_instance(definitions[name], definitions)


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
