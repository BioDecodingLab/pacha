"""Tests that every operation of the catalog exists exactly once, in its module's service.

The local API gives each operation of the catalog one address, named as the catalog names it
(S1 of D-1061), so each operation must be one public method of one service class, in the
module that the bounded contexts give it. tools/skeletons writes operations.json from the
catalog, which stays outside the repository, and these tests read that list. The generator's
reading of the catalog is tested on its own in tests/unit/tools/test_skeleton_catalog.py.
"""

import importlib
import inspect
import json
import types
import typing
from collections.abc import Callable
from pathlib import Path

import pytest

OPERATIONS = Path(__file__).resolve().parents[3] / "tools" / "skeletons" / "operations.json"
CATALOG: dict[str, dict[str, typing.Any]] = json.loads(OPERATIONS.read_text(encoding="utf-8"))
PACKAGES = sorted({row["module"] for row in CATALOG.values()})


def _service(package: str) -> type:
    services = {row["service"] for row in CATALOG.values() if row["module"] == package}
    (name,) = services
    found = getattr(importlib.import_module(f"pacha.{package}.service"), name)
    assert isinstance(found, type)
    return found


def _public_methods(service: type) -> dict[str, Callable[..., object]]:
    return {
        name: member
        for name, member in vars(service).items()
        if inspect.isfunction(member) and not name.startswith("_")
    }


def _written(annotation: object) -> str:
    """Write an annotation as operations.json does: each type with its module's path."""
    if annotation is None or annotation is types.NoneType:
        return "None"
    # A union of a NewType comes as typing.Union, and any other union as types.UnionType.
    if isinstance(annotation, types.UnionType) or typing.get_origin(annotation) is typing.Union:
        return " | ".join(_written(arg) for arg in typing.get_args(annotation))
    origin = typing.get_origin(annotation)
    if isinstance(origin, type):
        args = ", ".join(_written(arg) for arg in typing.get_args(annotation))
        return f"{origin.__name__}[{args}]"
    if isinstance(annotation, typing.NewType):
        return f"{annotation.__module__}.{annotation.__name__}"
    if isinstance(annotation, type):
        if annotation.__module__ == "builtins":
            return annotation.__qualname__
        return f"{annotation.__module__}.{annotation.__qualname__}"
    message = f"no written form for the annotation {annotation!r}"
    raise TypeError(message)


def test_the_catalog_lists_668_operations_in_seven_modules() -> None:
    assert len(CATALOG) == 668
    assert len(PACKAGES) == 7


def test_every_operation_is_one_public_method_of_its_module_service() -> None:
    found: dict[str, list[str]] = {}
    for package in PACKAGES:
        for name in _public_methods(_service(package)):
            found.setdefault(name, []).append(package)

    assert found == {name: [row["module"]] for name, row in CATALOG.items()}


@pytest.mark.parametrize("operation", sorted(CATALOG))
def test_each_operation_keeps_the_catalog_signature(operation: str) -> None:
    row = CATALOG[operation]
    method = getattr(_service(row["module"]), operation)

    hints = typing.get_type_hints(method)
    names = list(inspect.signature(method).parameters)[1:]

    assert names == [name for name, _ in row["params"]]
    assert [_written(hints[name]) for name in names] == [text for _, text in row["params"]]
    assert _written(hints["return"]) == row["returns"]
