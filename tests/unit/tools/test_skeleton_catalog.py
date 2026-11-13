"""Tests that the generator places each operation of the catalog once, in its module's service.

The service files and tools/skeletons/operations.json both come from the generator's reading
of the operations catalog and the context map, so a wrong reading would pass the tests that
compare the code with operations.json. These tests run that reading on an invented design
folder: three operations in two modules, typed with an optional, a set and a list.
"""

import json
from pathlib import Path

from tools.skeletons.design import MODULE_KEYS, check, load
from tools.skeletons.output import operations_list
from tools.skeletons.placement import Placement

_SERVICES = {
    "BC1": "Annotation",
    "BC2": "Synchronisation",
    "BC3": "Models",
    "BC4": "FieldRegister",
    "BC5": "MediaService",
    "BC6": "Publication",
    "BC7": "DesktopShell",
}
_OPERATIONS = [
    {
        "name": "count_owls",
        "cqs": "query",
        "params": [["member", "PersonId"], ["state", "Optional[NestState]"]],
        "returns": "int",
        "doc": "Counts the owls.",
    },
    {
        "name": "list_nests",
        "cqs": "query",
        "params": [["member", "PersonId"], ["nests", "set[NestId]"]],
        "returns": "list[NestView]",
        "doc": "Lists the nests.",
    },
    {
        "name": "mark_nests",
        "cqs": "command",
        "params": [["member", "PersonId"], ["nests", "list[NestId]"], ["state", "NestState"]],
        "returns": "None",
        "doc": "Marks the nests.",
    },
]
_TYPES = {
    "ids": [{"name": "PersonId", "concept": "Person"}, {"name": "NestId", "concept": "Nest"}],
    "dtos": [{"name": "NestView", "fields": [["nest", "NestId"]], "doc": "A nest."}],
    "enums": [{"name": "NestState", "values": ["Active", "Empty"]}],
}
_KERNEL = "pacha.shared_kernel"


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _design_folder(root: Path, owners: dict[str, list[str]]) -> Path:
    """Write the design files that the generator reads, with the operations each context owns."""
    _write(root / "ssd" / "ops_catalog.json", {"operations": _OPERATIONS, "types": _TYPES})
    contexts = [{"id": key.key, "operations": owners.get(key.key, [])} for key in MODULE_KEYS]
    _write(root / "bc" / "contexts.json", {"contexts": contexts})
    _write(root / "model" / "model.json", {"enumerations": [], "concepts": []})
    design = root / "p4" / "design"
    for key in MODULE_KEYS:
        contracts = [{"op": op, "goal": f"Runs {op}."} for op in owners.get(key.key, [])]
        for index, suffix in enumerate(key.files):
            _write(
                design / f"contracts_{suffix}.json",
                {
                    "module_name": key.package,
                    "service": _SERVICES[key.key],
                    "contracts": contracts if index == 0 else [],
                    "exceptions": [],
                },
            )
            _write(design / f"dcd_{suffix}.json", {"classes": []})
            _write(design / f"isd_{suffix}.json", {"diagrams": []})
    return root


def test_each_operation_lands_in_its_module_service_with_the_catalog_types(
    tmp_path: Path,
) -> None:
    folder = _design_folder(tmp_path, {"BC1": ["count_owls"], "BC4": ["list_nests", "mark_nests"]})

    design = load(folder, {})
    rows = json.loads(operations_list(Placement(design)))

    assert not check(design)
    assert rows == {
        "count_owls": {
            "module": "annotation",
            "service": "Annotation",
            "params": [
                ["member", f"{_KERNEL}.identifiers.PersonId"],
                ["state", f"{_KERNEL}.enumerations.NestState | None"],
            ],
            "returns": "int",
        },
        "list_nests": {
            "module": "field_register",
            "service": "FieldRegister",
            "params": [
                ["member", f"{_KERNEL}.identifiers.PersonId"],
                ["nests", f"set[{_KERNEL}.identifiers.NestId]"],
            ],
            "returns": f"list[{_KERNEL}.dtos.NestView]",
        },
        "mark_nests": {
            "module": "field_register",
            "service": "FieldRegister",
            "params": [
                ["member", f"{_KERNEL}.identifiers.PersonId"],
                ["nests", f"list[{_KERNEL}.identifiers.NestId]"],
                ["state", f"{_KERNEL}.enumerations.NestState"],
            ],
            "returns": "None",
        },
    }


def test_an_operation_that_two_contexts_or_none_own_stops_the_generator(tmp_path: Path) -> None:
    folder = _design_folder(tmp_path, {"BC1": ["count_owls", "list_nests"], "BC4": ["list_nests"]})

    problems = check(load(folder, {}))

    assert problems == [
        "list_nests belongs to 2 modules",
        "mark_nests belongs to no module",
        "mark_nests has no contract",
    ]
