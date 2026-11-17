"""Tests that the local API gives each operation of the catalog one address, named as the catalog.

The window calls the core only through the local API, which has one address per operation of
the catalog, named as the catalog names it (S1 of D-1061). FastAPI builds the OpenAPI document
from the Pydantic models, the repository keeps that document, and the window compiles against
the TypeScript types generated from it (D-1050). The address tests report pending until the
local API serves its first operation; from then on, every operation must have its address.
"""

import functools
import json
import secrets
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from pacha.local_api.app import create_app
from pacha.local_api.launch_key import MINIMUM_LENGTH, LaunchKey
from tests.contracts.operations.contract import PENDING
from tools.openapi_document import openapi_document

ROOT: Final = Path(__file__).resolve().parents[3]
CATALOG: Final[dict[str, Any]] = json.loads(
    (ROOT / "tools" / "skeletons" / "operations.json").read_text(encoding="utf-8"),
)
DOCUMENT: Final = ROOT / "window" / "src" / "shared" / "api" / "openapi.json"
WINDOW_TYPES: Final = ROOT / "window" / "src" / "shared" / "api" / "schema.ts"
PENDING_ADDRESSES: Final = f"{PENDING} the local API serves no operation of the catalog yet"
# openapi-typescript writes this line when the document lists no address.
NO_PATHS: Final = "export type paths = Record<string, never>;"


@functools.cache
def _application() -> FastAPI:
    # The addresses do not depend on the launch key, so a fresh random key only builds the app.
    return create_app(LaunchKey(secrets.token_urlsafe(MINIMUM_LENGTH)))


def _routes() -> list[APIRoute]:
    return [route for route in _application().routes if isinstance(route, APIRoute)]


def _name_of(route: APIRoute) -> str:
    """Give the last segment of an address, where the catalog's name of the operation sits."""
    return route.path.rstrip("/").rpartition("/")[2]


def _committed_document() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(DOCUMENT.read_text(encoding="utf-8"))
    return document


def test_the_committed_openapi_document_is_the_one_the_local_api_builds() -> None:
    assert DOCUMENT.read_text(encoding="utf-8") == openapi_document()


def test_the_window_types_list_every_address_of_the_document() -> None:
    paths = sorted(_committed_document()["paths"])
    types = WINDOW_TYPES.read_text(encoding="utf-8")

    if not paths:
        assert NO_PATHS in types
    assert [path for path in paths if f'"{path}": {{' not in types] == []


def test_every_http_address_is_named_after_an_operation_of_the_catalog() -> None:
    assert [route.path for route in _routes() if _name_of(route) not in CATALOG] == []


@pytest.mark.parametrize("operation", sorted(CATALOG))
def test_each_operation_has_exactly_one_address_named_as_the_catalog(operation: str) -> None:
    routes = _routes()
    if not routes:
        pytest.skip(PENDING_ADDRESSES)

    addresses = [route for route in routes if _name_of(route) == operation]
    assert len(addresses) == 1, [route.path for route in addresses]
    methods = addresses[0].methods or set()
    assert len(methods) == 1, methods

    (method,) = methods
    entry = _application().openapi()["paths"][addresses[0].path][method.lower()]
    assert entry["operationId"] == operation
