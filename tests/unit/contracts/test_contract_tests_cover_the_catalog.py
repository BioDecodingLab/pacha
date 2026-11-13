"""Tests that each module's contract tests cover its operations of the catalog exactly once.

A coder's task is done only when the contract tests of its operations pass, so an operation
without its test would escape that gate (D-1114, D-1119). The test of a module runs once every
folder of the module's contracts files exists: Annotation's two halves, BC1a and BC1b, count
together. tools/skeletons/operations.json gives each operation's module and service.
"""

import importlib
from pathlib import Path
from typing import Final

import pytest

from tests.contracts.operations.contract import Contract
from tools.contract_tests.render import TESTS, read_placements
from tools.skeletons.design import MODULE_KEYS, ModuleKey
from tools.skeletons.output import OPERATIONS

ROOT: Final = Path(__file__).resolve().parents[3]
PLACEMENTS: Final = read_placements(OPERATIONS)


def _folders(key: ModuleKey) -> tuple[Path, ...]:
    return tuple(ROOT / TESTS / suffix.lower() for suffix in key.files)


# A module enters this list with the pull request that writes the last of its folders, so a
# module whose contract tests have not merged yet adds no failing test.
WRITTEN: Final = tuple(key for key in MODULE_KEYS if all(map(Path.is_dir, _folders(key))))


def _contracts_of(key: ModuleKey) -> dict[str, Contract]:
    """Import each test file of a module's folders and return its contract, by file name."""
    found: dict[str, Contract] = {}
    for folder in _folders(key):
        for path in sorted(folder.glob("test_*.py")):
            name = ".".join(path.relative_to(ROOT).with_suffix("").parts)
            contract = importlib.import_module(name).CONTRACT
            assert isinstance(contract, Contract), f"{path.name} holds no CONTRACT"
            found[path.stem.removeprefix("test_")] = contract
    return found


@pytest.mark.parametrize("key", WRITTEN, ids=[key.key for key in WRITTEN])
def test_a_written_module_has_one_contract_test_per_operation_and_no_other(
    key: ModuleKey,
) -> None:
    expected = {name for name, placed in PLACEMENTS.items() if placed.package == key.package}

    found = _contracts_of(key)

    assert sorted(found) == sorted(expected)


@pytest.mark.parametrize("key", WRITTEN, ids=[key.key for key in WRITTEN])
def test_each_contract_test_names_the_operation_and_service_of_its_file(key: ModuleKey) -> None:
    found = _contracts_of(key)

    wrong = [
        name
        for name, contract in found.items()
        if contract.operation != name
        or (placed := PLACEMENTS.get(name)) is None
        or contract.service.__name__ != placed.service
    ]

    assert not wrong, f"these files name another operation or service: {wrong}"
