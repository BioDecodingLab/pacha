"""Tests of the disclosure scan's helpers: the inputs that it sends to every address.

The scan of threat LA-4 proves its point only when these helpers build inputs that reach the
operations, so each rule here has a test of its own (QA-0, D-949).
"""

import json
from typing import Any, Final
from uuid import UUID

from pydantic import create_model

from pacha.local_api.operations import Operation, OperationInput, catalog_operations
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, StationId
from tests.support.disclosure import (
    UNKNOWN_IDENTIFIER,
    local_api_document,
    minimal_instance,
    request_bodies,
)

PERSON: Final = str(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000001"))
ANOTHER_PERSON: Final = str(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000002"))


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
